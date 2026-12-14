"""Statement, payee memo, and preference schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class StatementLine(BaseModel):
    """A single line on an account statement."""

    transaction_id: str
    type: str
    amount_cents: int
    created_at: datetime


class AccountStatement(BaseModel):
    """Account statement for a period."""

    account_id: str
    account_number: str
    balance_cents: int
    lines: list[StatementLine]


class StatementImportRequest(BaseModel):
    """Request to import a statement file from another institution."""

    source_url: HttpUrl = Field(..., description="URL of the statement file to import")
    format: str = Field("csv", description="Statement file format", examples=["csv", "ofx"])


class StatementImportResult(BaseModel):
    """Result of a statement import."""

    source_url: str
    bytes_read: int
    preview: str


class TransactionSearchHit(BaseModel):
    """A transaction matched by a search."""

    id: str
    type: str
    amount_cents: int
    created_at: datetime | None = None


class TransactionSearchResult(BaseModel):
    """Transaction search response."""

    query: str
    results: list[TransactionSearchHit]


class PayeeMemoWrite(BaseModel):
    """Payee memo body."""

    memo: str = Field(..., min_length=1, max_length=4000, description="Memo text shown to your banker")


class PayeeMemoRead(BaseModel):
    """Payee memo response."""

    id: str
    payee_id: str
    memo: str
    updated_at: datetime | None = None


class UserPreferencesUpdate(BaseModel):
    """Profile preference update payload."""

    model_config = {"extra": "allow"}

    email: str | None = None
    phone: str | None = None
    address: str | None = None

    def changes(self) -> dict[str, Any]:
        """Return the submitted fields."""
        return self.model_dump(exclude_unset=True)


class UserPreferencesRead(BaseModel):
    """Profile preference response."""

    user_id: str
    email: str | None
    phone: str | None
    address: str | None
    role: str
    status: str


class FxRate(BaseModel):
    """An indicative FX rate."""

    base: str
    quote: str
    rate: float


class FxRateList(BaseModel):
    """FX rate board."""

    rates: list[FxRate]
