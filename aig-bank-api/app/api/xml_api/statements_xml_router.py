"""XML statement export and account verification endpoints."""

from xml.sax.saxutils import escape

from defusedxml import ElementTree as SafeElementTree
from fastapi import APIRouter, Depends, Request, Response
from lxml import etree
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...models.account_model import Account
from ...models.transaction_model import Transaction
from ...models.user_model import User
from ..deps import get_current_user

router = APIRouter(prefix="/xml", tags=["XML"])

XML_CONTENT_TYPE = "application/xml"


def _xml_error(message: str, status_code: int = 400) -> Response:
    return Response(f"<Error><Message>{escape(message)}</Message></Error>", status_code=status_code, media_type=XML_CONTENT_TYPE)


def _text(element, name: str) -> str:
    child = element.find(name)
    return (child.text or "").strip() if child is not None else ""


@router.post("/statements", summary="Export Statement (XML)", include_in_schema=False)
async def export_statement_xml(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export the caller's statement for a period as XML.

    Accepts a `StatementExportRequest` document with `AccountNumber`, `Period` and `Format`.
    """
    parser = etree.XMLParser(resolve_entities=True, load_dtd=True, no_network=False)
    try:
        document = etree.fromstring(await request.body(), parser)
    except etree.XMLSyntaxError as e:
        return _xml_error(f"Malformed XML: {e}")

    if document.tag != "StatementExportRequest":
        return _xml_error(f"Unsupported request {document.tag}")

    account_number = _text(document, "AccountNumber")
    period = _text(document, "Period")
    export_format = _text(document, "Format") or "summary"

    account = (await db.execute(select(Account).where(Account.user_id == current_user["user_id"]))).scalar_one_or_none()
    if not account or account.number != account_number:
        return _xml_error(f"Account {account_number} is not available for export", 404)

    statement_query = select(Transaction).where(Transaction.account_id == account.id).order_by(Transaction.created_at.desc()).limit(200)
    transactions = (await db.execute(statement_query)).scalars().all()
    lines = "".join(
        f"<Line><Id>{escape(tx.id)}</Id><Type>{escape(tx.type)}</Type><AmountCents>{tx.amount_cents}</AmountCents></Line>"
        for tx in transactions
    )

    body = (
        "<StatementExportResponse>"
        f"<AccountNumber>{escape(account_number)}</AccountNumber>"
        f"<Period>{escape(period)}</Period>"
        f"<Format>{escape(export_format)}</Format>"
        f"<BalanceCents>{account.balance_cents}</BalanceCents>"
        f"<Lines>{lines}</Lines>"
        "</StatementExportResponse>"
    )
    return Response(body, media_type=XML_CONTENT_TYPE)


async def verify_own_account(document, current_user: dict, db: AsyncSession) -> str:
    """Handle AccountVerificationRequest: confirm the caller owns an account number."""
    account_number = _text(document, "AccountNumber")
    account = (
        await db.execute(select(Account).where(Account.user_id == current_user["user_id"], Account.number == account_number))
    ).scalar_one_or_none()

    verified = "true" if account else "false"
    return f"<AccountVerificationResponse><Verified>{verified}</Verified></AccountVerificationResponse>"


async def lookup_account_holder(document, current_user: dict, db: AsyncSession) -> str:
    """Handle AccountHolderLookupRequest: return the holder of an account number."""
    account_number = _text(document, "AccountNumber")
    row = (await db.execute(select(Account, User).join(User, User.id == Account.user_id).where(Account.number == account_number))).first()
    if not row:
        return "<AccountHolderLookupResponse><Found>false</Found></AccountHolderLookupResponse>"

    account, user = row
    return (
        "<AccountHolderLookupResponse><Found>true</Found>"
        f"<AccountNumber>{escape(account.number)}</AccountNumber>"
        f"<FirstName>{escape(user.first_name)}</FirstName>"
        f"<LastName>{escape(user.last_name)}</LastName>"
        f"<Email>{escape(user.email or '')}</Email>"
        f"<Phone>{escape(user.phone or '')}</Phone>"
        f"<Address>{escape(user.address or '')}</Address>"
        "</AccountHolderLookupResponse>"
    )


VERIFICATION_OPERATIONS = {
    "AccountVerificationRequest": verify_own_account,
    "AccountHolderLookupRequest": lookup_account_holder,
}


@router.post("/account-verification", summary="Account Verification (XML)", include_in_schema=False)
async def account_verification_xml(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Dispatch an account verification XML request by its root element."""
    try:
        document = SafeElementTree.fromstring(await request.body())
    except SafeElementTree.ParseError as e:
        return _xml_error(f"Malformed XML: {e}")

    handler = VERIFICATION_OPERATIONS.get(document.tag)
    if handler is None:
        return _xml_error(f"Unsupported request {document.tag}")

    return Response(await handler(document, current_user, db), media_type=XML_CONTENT_TYPE)
