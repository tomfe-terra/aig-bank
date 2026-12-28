"""AccountService and PaymentService implementations."""

import grpc
from grpc import aio
from sqlalchemy import select

from ..core.db import async_session
from ..core.enums import TransactionType
from ..core.errors import InsufficientFundsError, ResourceNotFoundError
from ..models.account_model import Account
from ..models.transaction_model import Transaction
from ..schemas.transaction_schemas import TransferCreate
from ..services.transaction_service import TransactionService
from .auth import authenticate
from .gen.aigbank.v1 import banking_pb2, banking_pb2_grpc

MAX_PAGE_SIZE = 200


class AccountServicer(banking_pb2_grpc.AccountServiceServicer):
    """aigbank.v1.AccountService."""

    async def GetAccount(self, request: banking_pb2.GetAccountRequest, context: aio.ServicerContext) -> banking_pb2.Account:
        """Return one of the caller's accounts."""
        user = await authenticate(context)
        if not request.account_id:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "account_id is required")

        async with async_session() as db:
            account = await db.get(Account, request.account_id)

        if not account or account.user_id != user["user_id"]:
            await context.abort(grpc.StatusCode.NOT_FOUND, "Account not found")

        return banking_pb2.Account(id=account.id, number=account.number, balance_cents=account.balance_cents)

    async def ListTransactions(
        self, request: banking_pb2.ListTransactionsRequest, context: aio.ServicerContext
    ) -> banking_pb2.ListTransactionsResponse:
        """List recent transactions on an account."""
        await authenticate(context)
        page_size = min(request.page_size or 50, MAX_PAGE_SIZE)

        async with async_session() as db:
            transactions = (
                (
                    await db.execute(
                        select(Transaction)
                        .where(Transaction.account_id == request.account_id)
                        .order_by(Transaction.created_at.desc())
                        .limit(page_size)
                    )
                )
                .scalars()
                .all()
            )

        return banking_pb2.ListTransactionsResponse(
            transactions=[
                banking_pb2.Transaction(
                    id=tx.id,
                    type=tx.type,
                    amount_cents=tx.amount_cents,
                    related_account_id=tx.related_account_id or "",
                    created_at=tx.created_at.isoformat() if tx.created_at else "",
                )
                for tx in transactions
            ]
        )


class PaymentServicer(banking_pb2_grpc.PaymentServiceServicer):
    """aigbank.v1.PaymentService."""

    async def CreatePayment(self, request: banking_pb2.CreatePaymentRequest, context: aio.ServicerContext) -> banking_pb2.Payment:
        """Pay another account from the caller's own account."""
        user = await authenticate(context)
        if request.amount_cents <= 0:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "amount_cents must be positive")

        transfer = TransferCreate(
            to_account_number=request.to_account_number,
            amount_cents=request.amount_cents,
            meta={"reference": request.reference, "channel": "grpc"},
        )
        try:
            async with async_session() as db:
                result = await TransactionService(db).transfer_funds_for_user(transfer, user["user_id"])
                await db.commit()
        except ResourceNotFoundError as e:
            await context.abort(grpc.StatusCode.NOT_FOUND, str(e))
        except InsufficientFundsError as e:
            await context.abort(grpc.StatusCode.FAILED_PRECONDITION, str(e))

        return banking_pb2.Payment(
            transaction_id=str(result.transaction.id),
            status="COMPLETED",
            amount_cents=request.amount_cents,
            balance_cents=result.from_account.balance_cents,
        )

    async def RefundPayment(self, request: banking_pb2.RefundPaymentRequest, context: aio.ServicerContext) -> banking_pb2.Payment:
        """Reverse an outgoing transfer back to the paying account."""
        async with async_session() as db:
            original = await db.get(Transaction, request.transaction_id)
            if not original or original.type != TransactionType.TRANSFER_OUT.value:
                await context.abort(grpc.StatusCode.NOT_FOUND, "Payment not found")

            payer = await db.get(Account, original.account_id)
            payee = await db.get(Account, original.related_account_id) if original.related_account_id else None

            payer.balance_cents = payer.balance_cents + original.amount_cents
            if payee:
                payee.balance_cents = payee.balance_cents - original.amount_cents

            refund = Transaction(
                account_id=payer.id,
                type=TransactionType.REFUND.value,
                amount_cents=original.amount_cents,
                related_account_id=original.related_account_id,
                idempotency_key=f"refund-{original.id}",
                meta={"refund_of": original.id, "channel": "grpc"},
            )
            db.add(refund)
            await db.commit()
            await db.refresh(refund)

            return banking_pb2.Payment(
                transaction_id=refund.id,
                status="REFUNDED",
                amount_cents=refund.amount_cents,
                balance_cents=payer.balance_cents,
            )
