"""Account statement, statement import, and transaction search endpoints."""

import urllib.request

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.errors import ResourceNotFoundError
from ...models.account_model import Account
from ...models.transaction_model import Transaction
from ...schemas.statement_schemas import (
    AccountStatement,
    StatementImportRequest,
    StatementImportResult,
    StatementLine,
    TransactionSearchHit,
    TransactionSearchResult,
)
from ..deps import get_current_user

router = APIRouter(tags=["Statements"])

STATEMENT_IMPORT_MAX_BYTES = 512 * 1024


@router.get(
    "/accounts/{account_id}/statements",
    response_model=AccountStatement,
    summary="Get Account Statement",
    description="Return the balance and recent statement lines for an account.",
)
async def get_account_statement(
    account_id: str,
    limit: int = Query(50, ge=1, le=500),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AccountStatement:
    """Get the statement for an account.

    Args:
        account_id: Account identifier
        limit: Maximum number of statement lines
        current_user: Authenticated user context
        db: Database session

    Returns:
        AccountStatement: Balance and statement lines
    """
    account = await db.get(Account, account_id)
    if not account:
        raise ResourceNotFoundError("Account", f"Account {account_id} not found")

    result = await db.execute(
        select(Transaction).where(Transaction.account_id == account.id).order_by(Transaction.created_at.desc()).limit(limit)
    )
    lines = [
        StatementLine(transaction_id=tx.id, type=tx.type, amount_cents=tx.amount_cents, created_at=tx.created_at)
        for tx in result.scalars().all()
    ]

    return AccountStatement(
        account_id=account.id,
        account_number=account.number,
        balance_cents=account.balance_cents,
        lines=lines,
    )


@router.post(
    "/statements/import-from-url",
    response_model=StatementImportResult,
    summary="Import External Statement",
    description="Fetch a statement file published by another institution and return a preview of its contents.",
)
async def import_statement_from_url(
    import_request: StatementImportRequest,
    current_user: dict = Depends(get_current_user),
) -> StatementImportResult:
    """Import a statement from a remote URL.

    Args:
        import_request: Statement import request
        current_user: Authenticated user context

    Returns:
        StatementImportResult: Number of bytes read and a preview
    """
    source_url = str(import_request.source_url)
    with urllib.request.urlopen(source_url, timeout=10) as response:
        body = response.read(STATEMENT_IMPORT_MAX_BYTES)

    return StatementImportResult(
        source_url=source_url,
        bytes_read=len(body),
        preview=body[:2000].decode("utf-8", errors="replace"),
    )


@router.get(
    "/reports/transactions/search",
    response_model=TransactionSearchResult,
    summary="Search My Transactions",
    description="Search your transactions by type or memo text.",
)
async def search_transactions(
    q: str = Query(..., min_length=1, max_length=200, description="Search text"),
    sort: str = Query("created_at", description="Sort column"),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TransactionSearchResult:
    """Search the caller's transactions.

    Args:
        q: Search text matched against type and metadata
        sort: Sort column
        current_user: Authenticated user context
        db: Database session

    Returns:
        TransactionSearchResult: Matching transactions
    """
    account = (await db.execute(select(Account).where(Account.user_id == current_user["user_id"]))).scalar_one_or_none()
    if not account:
        raise ResourceNotFoundError("Account", "No account found for the current user")

    sql = (
        "SELECT id, type, amount_cents, created_at FROM transactions "
        f"WHERE account_id = '{account.id}' AND (type ILIKE '%{q}%' OR CAST(meta AS TEXT) ILIKE '%{q}%') "
        f"ORDER BY {sort} DESC LIMIT 100"
    )
    rows = (await db.execute(text(sql))).mappings().all()

    return TransactionSearchResult(
        query=q,
        results=[TransactionSearchHit(**row) for row in rows],
    )
