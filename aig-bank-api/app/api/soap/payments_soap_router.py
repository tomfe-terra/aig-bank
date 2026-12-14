"""SOAP 1.1 payments service: GetBalance, TransferFunds, GetPaymentHistory."""

from pathlib import Path
from xml.sax.saxutils import escape

from defusedxml import ElementTree
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.errors import BaseAppError, InvalidAmountError, ResourceNotFoundError
from ...models.account_model import Account
from ...schemas.transaction_schemas import TransferCreate
from ...services.transaction_service import TransactionService
from ..deps import get_current_user

router = APIRouter(prefix="/soap", tags=["SOAP"])

SOAP_ENV_NS = "http://schemas.xmlsoap.org/soap/envelope/"
PAYMENTS_NS = "urn:aigbank:payments:v1"
WSDL_PATH = Path(__file__).with_name("payments.wsdl")
SOAP_CONTENT_TYPE = "text/xml; charset=utf-8"


def _envelope(body: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<soap:Envelope xmlns:soap="{SOAP_ENV_NS}" xmlns:p="{PAYMENTS_NS}">'
        f"<soap:Body>{body}</soap:Body></soap:Envelope>"
    )


def _fault(code: str, message: str, status_code: int = 500) -> Response:
    body = f"<soap:Fault><faultcode>soap:{code}</faultcode><faultstring>{escape(message)}</faultstring></soap:Fault>"
    return Response(_envelope(body), status_code=status_code, media_type=SOAP_CONTENT_TYPE)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(element, name: str) -> str | None:
    for child in element:
        if _local_name(child.tag) == name:
            return (child.text or "").strip()
    return None


async def _own_account(db: AsyncSession, current_user: dict) -> Account:
    account = (await db.execute(select(Account).where(Account.user_id == current_user["user_id"]))).scalar_one_or_none()
    if not account:
        raise ResourceNotFoundError("Account", "No account found for the current user")
    return account


async def get_balance(operation, current_user: dict, db: AsyncSession) -> str:
    """Handle GetBalance."""
    account_number = _child_text(operation, "AccountNumber")
    account = (await db.execute(select(Account).where(Account.number == account_number))).scalar_one_or_none()
    if not account:
        raise ResourceNotFoundError("Account", f"Account {account_number} not found")

    return (
        f"<p:GetBalanceResponse><p:AccountNumber>{escape(account.number)}</p:AccountNumber>"
        f"<p:BalanceCents>{account.balance_cents}</p:BalanceCents></p:GetBalanceResponse>"
    )


async def transfer_funds(operation, current_user: dict, db: AsyncSession) -> str:
    """Handle TransferFunds from the caller's own account."""
    amount_cents = int(_child_text(operation, "AmountCents") or "0")
    if amount_cents <= 0:
        raise InvalidAmountError(amount_cents)

    transfer = TransferCreate(
        to_account_number=_child_text(operation, "ToAccountNumber") or "",
        amount_cents=amount_cents,
        meta={"reference": _child_text(operation, "Reference"), "channel": "soap"},
    )
    result = await TransactionService(db).transfer_funds_for_user(transfer, current_user["user_id"])

    return (
        f"<p:TransferFundsResponse><p:TransactionId>{escape(str(result.transaction.id))}</p:TransactionId>"
        f"<p:BalanceCents>{result.from_account.balance_cents}</p:BalanceCents></p:TransferFundsResponse>"
    )


async def get_payment_history(operation, current_user: dict, db: AsyncSession) -> str:
    """Handle GetPaymentHistory for the caller's account."""
    account = await _own_account(db, current_user)
    reference = _child_text(operation, "Reference") or ""

    rows = (
        await db.execute(
            text(
                "SELECT id, type, amount_cents FROM transactions "
                f"WHERE account_id = :account_id AND CAST(meta AS TEXT) LIKE '%{reference}%' "
                "ORDER BY created_at DESC LIMIT 100"
            ),
            {"account_id": account.id},
        )
    ).all()

    payments = "".join(
        f"<p:Payment><p:TransactionId>{escape(str(row[0]))}</p:TransactionId><p:Type>{escape(str(row[1]))}</p:Type>"
        f"<p:AmountCents>{row[2]}</p:AmountCents></p:Payment>"
        for row in rows
    )
    return f"<p:GetPaymentHistoryResponse>{payments}</p:GetPaymentHistoryResponse>"


OPERATIONS = {
    "GetBalance": get_balance,
    "TransferFunds": transfer_funds,
    "GetPaymentHistory": get_payment_history,
}


@router.get("/payments", summary="Payments WSDL", include_in_schema=False)
async def payments_wsdl() -> Response:
    """Serve the payments service WSDL."""
    return Response(WSDL_PATH.read_text(encoding="utf-8"), media_type="text/xml")


@router.post("/payments", summary="Payments SOAP Endpoint", include_in_schema=False)
async def payments_soap(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Dispatch a SOAP 1.1 envelope to the matching payments operation."""
    try:
        envelope = ElementTree.fromstring(await request.body())
    except ElementTree.ParseError as e:
        return _fault("Client", f"Malformed envelope: {e}", 400)

    body = next((child for child in envelope if _local_name(child.tag) == "Body"), None)
    operation = next(iter(body), None) if body is not None else None
    if operation is None:
        return _fault("Client", "Missing SOAP body operation", 400)

    handler = OPERATIONS.get(_local_name(operation.tag))
    if handler is None:
        return _fault("Client", f"Unknown operation {_local_name(operation.tag)}", 400)

    try:
        result = await handler(operation, current_user, db)
    except ResourceNotFoundError as e:
        return _fault("Client", str(e), 404)
    except (BaseAppError, ValueError) as e:
        return _fault("Client", str(e), 400)

    return Response(_envelope(result), media_type=SOAP_CONTENT_TYPE)
