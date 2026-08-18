import base64
import json
from abc import ABC, abstractmethod

from openai import OpenAI
from pydantic import ValidationError

from statement_analyzer.config import settings
from statement_analyzer.models.overview import StatementOverview

SYSTEM_PROMPT = """You are a credit card statement parser. Extract all information from the provided statement images.

Return JSON matching this schema:
- issuer: bank/card issuer name (string or null)
- account_last_four: last 4 digits of account (string or null)
- statement_period: { start: "YYYY-MM-DD", end: "YYYY-MM-DD" } or null
- payment_due_date: "YYYY-MM-DD" or null
- previous_balance: number or null
- payments_and_credits: number or null (total payments/credits, typically negative or shown as credit)
- new_charges: number or null
- new_balance: number or null
- minimum_payment: number or null
- transactions: array of { date: "YYYY-MM-DD", description: string, amount: number }
  - amount: positive for charges/debits, negative for credits/payments
- raw_confidence: brief note on extraction confidence (string or null)

Extract ALL transactions visible. Use null for fields not found on the statement."""

USER_PROMPT = "Extract all transactions and summary fields from this credit card statement."


class LLMClient(ABC):
    @abstractmethod
    def parse_statement(self, images: list[bytes], validation_errors: str | None = None) -> dict:
        ...


class OpenAILLMClient(LLMClient):
    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.client = OpenAI(api_key=api_key or settings.openai_api_key)
        self.model = model or settings.llm_model

    def parse_statement(self, images: list[bytes], validation_errors: str | None = None) -> dict:
        content: list[dict] = [{"type": "text", "text": USER_PROMPT}]

        if validation_errors:
            content.append(
                {
                    "type": "text",
                    "text": f"Previous attempt had validation errors. Fix them:\n{validation_errors}",
                }
            )

        for img in images:
            b64 = base64.b64encode(img).decode("utf-8")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                }
            )

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
            response_format={"type": "json_object"},
        )

        raw = response.choices[0].message.content
        if not raw:
            raise ValueError("LLM returned empty response")

        return json.loads(raw)


def parse_and_validate(
    client: LLMClient,
    images: list[bytes],
    max_retries: int = 1,
) -> StatementOverview:
    validation_errors: str | None = None

    for attempt in range(max_retries + 1):
        raw = client.parse_statement(images, validation_errors=validation_errors)
        try:
            return StatementOverview.model_validate(raw)
        except ValidationError as e:
            if attempt >= max_retries:
                raise
            validation_errors = str(e)

    raise ValueError("Failed to parse statement after retries")
