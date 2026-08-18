from fastapi import APIRouter, File, HTTPException, UploadFile

from statement_analyzer.models.overview import StatementOverview
from statement_analyzer.services.analyzer import ParseError, analyze_statement
from statement_analyzer.services.llm_client import OpenAILLMClient
from statement_analyzer.services.pdf_processor import PDFValidationError, validate_pdf

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/analyze", response_model=StatementOverview)
async def analyze(file: UploadFile = File(...)) -> StatementOverview:
    content = await file.read()

    try:
        validate_pdf(content, file.content_type)
    except PDFValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    llm_client = OpenAILLMClient()

    try:
        return analyze_statement(content, llm_client)
    except ParseError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {e}") from e
