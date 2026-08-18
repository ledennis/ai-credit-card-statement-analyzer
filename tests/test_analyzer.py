import io
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import fitz
import pytest
from httpx import ASGITransport, AsyncClient

from statement_analyzer.main import app
from statement_analyzer.models.overview import StatementOverview, Transaction
from statement_analyzer.services.analyzer import ParseError, analyze_statement
from statement_analyzer.services.llm_client import parse_and_validate
from statement_analyzer.services.pdf_processor import (
    PDFValidationError,
    pdf_to_page_images,
    validate_pdf,
)


def _make_minimal_pdf(num_pages: int = 1) -> bytes:
    doc = fitz.open()
    for _ in range(num_pages):
        doc.new_page()
    buf = io.BytesIO()
    doc.save(buf)
    doc.close()
    return buf.getvalue()


SAMPLE_OVERVIEW = {
    "issuer": "Chase",
    "account_last_four": "1234",
    "statement_period": {"start": "2025-01-01", "end": "2025-01-31"},
    "payment_due_date": "2025-02-15",
    "previous_balance": "1500.00",
    "payments_and_credits": "-500.00",
    "new_charges": "800.00",
    "new_balance": "1800.00",
    "minimum_payment": "35.00",
    "transactions": [
        {"date": "2025-01-05", "description": "AMAZON", "amount": "45.99"},
        {"date": "2025-01-10", "description": "Payment Thank You", "amount": "-500.00"},
    ],
    "raw_confidence": "High confidence",
}


class TestModels:
    def test_transaction_valid(self):
        txn = Transaction(date=date(2025, 1, 5), description="AMAZON", amount=Decimal("45.99"))
        assert txn.amount == Decimal("45.99")

    def test_statement_overview_valid(self):
        overview = StatementOverview.model_validate(SAMPLE_OVERVIEW)
        assert overview.issuer == "Chase"
        assert len(overview.transactions) == 2
        assert overview.statement_period.start == date(2025, 1, 1)

    def test_statement_overview_minimal(self):
        overview = StatementOverview()
        assert overview.transactions == []
        assert overview.issuer is None


class TestPDFProcessor:
    def test_validate_pdf_valid(self):
        pdf = _make_minimal_pdf()
        validate_pdf(pdf, "application/pdf")

    def test_validate_pdf_not_pdf(self):
        with pytest.raises(PDFValidationError, match="not a valid PDF"):
            validate_pdf(b"not a pdf")

    def test_validate_pdf_too_large(self, monkeypatch):
        monkeypatch.setattr(
            "statement_analyzer.services.pdf_processor.settings.max_upload_size_mb", 0
        )
        pdf = _make_minimal_pdf()
        with pytest.raises(PDFValidationError, match="exceeds maximum size"):
            validate_pdf(pdf)

    def test_pdf_to_page_images(self):
        pdf = _make_minimal_pdf(2)
        images = pdf_to_page_images(pdf)
        assert len(images) == 2
        assert images[0][:4] == b"\x89PNG"

    def test_pdf_too_many_pages(self, monkeypatch):
        monkeypatch.setattr(
            "statement_analyzer.services.pdf_processor.settings.max_pdf_pages", 1
        )
        pdf = _make_minimal_pdf(2)
        with pytest.raises(PDFValidationError, match="maximum allowed"):
            pdf_to_page_images(pdf)


class TestLLMClient:
    def test_parse_and_validate_success(self):
        mock_client = MagicMock()
        mock_client.parse_statement.return_value = SAMPLE_OVERVIEW

        result = parse_and_validate(mock_client, [b"fake-image"])
        assert isinstance(result, StatementOverview)
        assert result.issuer == "Chase"
        mock_client.parse_statement.assert_called_once()

    def test_parse_and_validate_retries_on_validation_error(self):
        mock_client = MagicMock()
        mock_client.parse_statement.side_effect = [
            {"issuer": "Chase", "transactions": [{"date": "bad", "description": "x", "amount": 1}]},
            SAMPLE_OVERVIEW,
        ]

        result = parse_and_validate(mock_client, [b"fake-image"], max_retries=1)
        assert result.issuer == "Chase"
        assert mock_client.parse_statement.call_count == 2


class TestAnalyzer:
    def test_analyze_statement_success(self):
        mock_client = MagicMock()
        mock_client.parse_statement.return_value = SAMPLE_OVERVIEW

        pdf = _make_minimal_pdf()
        result = analyze_statement(pdf, mock_client)
        assert result.issuer == "Chase"

    def test_analyze_statement_invalid_pdf(self):
        mock_client = MagicMock()
        with pytest.raises(ParseError, match="not a valid PDF"):
            analyze_statement(b"not pdf", mock_client)


class TestAPI:
    async def test_health(self):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    async def test_analyze_invalid_file(self):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/analyze",
                files={"file": ("test.txt", b"not a pdf", "text/plain")},
            )
        assert resp.status_code == 400

    async def test_analyze_success(self, monkeypatch):
        mock_client = MagicMock()
        mock_client.parse_statement.return_value = SAMPLE_OVERVIEW

        monkeypatch.setattr(
            "statement_analyzer.api.routes.OpenAILLMClient",
            lambda: mock_client,
        )

        pdf = _make_minimal_pdf()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/analyze",
                files={"file": ("statement.pdf", pdf, "application/pdf")},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["issuer"] == "Chase"
        assert len(data["transactions"]) == 2
