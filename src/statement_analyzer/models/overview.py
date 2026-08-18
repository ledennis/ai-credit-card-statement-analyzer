from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class DateRange(BaseModel):
    start: date
    end: date


class Transaction(BaseModel):
    date: date
    description: str
    amount: Decimal = Field(description="Positive = charge, negative = credit/payment")


class StatementOverview(BaseModel):
    issuer: str | None = None
    account_last_four: str | None = None
    statement_period: DateRange | None = None
    payment_due_date: date | None = None
    previous_balance: Decimal | None = None
    payments_and_credits: Decimal | None = None
    new_charges: Decimal | None = None
    new_balance: Decimal | None = None
    minimum_payment: Decimal | None = None
    transactions: list[Transaction] = Field(default_factory=list)
    raw_confidence: str | None = None
