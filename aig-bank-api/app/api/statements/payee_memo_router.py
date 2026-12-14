"""Payee memo endpoints and the banker memo review page."""

from html import escape

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.enums import UserRole
from ...core.errors import InsufficientPermissionsError, ResourceNotFoundError
from ...models.payee_memo_model import PayeeMemo
from ...models.user_model import User
from ...schemas.statement_schemas import PayeeMemoRead, PayeeMemoWrite
from ..deps import get_current_user

router = APIRouter(prefix="/users/payees", tags=["Payees"])
banker_router = APIRouter(prefix="/banker", tags=["Banker"])


@router.put(
    "/{payee_id}/memo",
    response_model=PayeeMemoRead,
    summary="Save Payee Memo",
    description="Save a memo about a payee. Bankers see these memos when reviewing payments to the payee.",
)
async def save_payee_memo(
    payee_id: str,
    body: PayeeMemoWrite,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PayeeMemoRead:
    """Create or replace the caller's memo for a payee.

    Args:
        payee_id: Payee account number
        body: Memo body
        current_user: Authenticated user context
        db: Database session

    Returns:
        PayeeMemoRead: Saved memo
    """
    memo = (
        await db.execute(select(PayeeMemo).where(PayeeMemo.user_id == current_user["user_id"], PayeeMemo.payee_id == payee_id))
    ).scalar_one_or_none()

    if memo:
        memo.memo_html = body.memo
    else:
        memo = PayeeMemo(user_id=current_user["user_id"], payee_id=payee_id, memo_html=body.memo)
        db.add(memo)

    await db.flush()
    await db.refresh(memo)

    return PayeeMemoRead(id=memo.id, payee_id=memo.payee_id, memo=memo.memo_html, updated_at=memo.updated_at)


@router.get(
    "/{payee_id}/memo",
    response_model=PayeeMemoRead,
    summary="Get Payee Memo",
    description="Return the caller's memo for a payee.",
)
async def get_payee_memo(
    payee_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PayeeMemoRead:
    """Get the caller's memo for a payee.

    Args:
        payee_id: Payee account number
        current_user: Authenticated user context
        db: Database session

    Returns:
        PayeeMemoRead: The memo
    """
    memo = (
        await db.execute(select(PayeeMemo).where(PayeeMemo.user_id == current_user["user_id"], PayeeMemo.payee_id == payee_id))
    ).scalar_one_or_none()
    if not memo:
        raise ResourceNotFoundError("PayeeMemo", f"No memo for payee {payee_id}")

    return PayeeMemoRead(id=memo.id, payee_id=memo.payee_id, memo=memo.memo_html, updated_at=memo.updated_at)


@banker_router.get(
    "/payees/{payee_id}/memos",
    response_class=HTMLResponse,
    summary="Review Payee Memos",
    description="HTML review page listing every customer memo about a payee.",
)
async def review_payee_memos(
    payee_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Render all customer memos about a payee for a banker.

    Args:
        payee_id: Payee account number
        current_user: Authenticated user context
        db: Database session

    Returns:
        HTMLResponse: Review page
    """
    if current_user.get("role") not in (UserRole.BANKER.value, UserRole.ADMIN.value):
        raise InsufficientPermissionsError(required_role=UserRole.BANKER.value)

    rows = (
        await db.execute(
            select(PayeeMemo, User)
            .join(User, User.id == PayeeMemo.user_id)
            .where(PayeeMemo.payee_id == payee_id)
            .order_by(PayeeMemo.updated_at.desc())
        )
    ).all()

    items = "".join(
        f"<li><strong>{escape(user.first_name)} {escape(user.last_name)}</strong>"
        f"<div class='memo'>{memo.memo_html}</div></li>"
        for memo, user in rows
    )
    page = (
        "<!doctype html><html><head><title>Payee memos</title></head><body>"
        f"<h1>Memos for payee {escape(payee_id)}</h1><ul>{items}</ul></body></html>"
    )
    return HTMLResponse(page)
