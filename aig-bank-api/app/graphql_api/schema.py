"""GraphQL schema for statements, accounts, payees, and transfer limits."""

from datetime import datetime

from sqlalchemy import func, select, text
import strawberry
from strawberry.fastapi import GraphQLRouter
from strawberry.types import Info

from ..core.errors import ResourceNotFoundError
from ..models.account_limit_model import AccountLimit
from ..models.account_model import Account
from ..models.transaction_model import Transaction
from .context import GraphQLContext, get_graphql_context


@strawberry.type
class StatementSummary:
    """Statement summary for an account."""

    account_id: strawberry.ID
    account_number: str
    balance_cents: int
    transaction_count: int
    last_activity_at: datetime | None


@strawberry.type
class AccountOverview:
    """An account owned by the caller."""

    id: strawberry.ID
    number: str
    balance_cents: int
    daily_transfer_limit_cents: int


@strawberry.type
class PayeeMatch:
    """A payee matched by memo search."""

    payee_id: str
    memo: str


@strawberry.type
class TransferLimit:
    """Daily transfer limit for an account."""

    account_id: strawberry.ID
    daily_transfer_limit_cents: int


async def _daily_limit(info: Info[GraphQLContext, None], account_id: str) -> int:
    limit = await info.context.db.get(AccountLimit, account_id)
    return limit.daily_transfer_limit_cents if limit else 500_000


@strawberry.type
class Query:
    """Root query type."""

    @strawberry.field
    async def statement_summary(self, info: Info[GraphQLContext, None], account_id: strawberry.ID) -> StatementSummary:
        """Summarize the statement for an account."""
        db = info.context.db
        account = await db.get(Account, str(account_id))
        if not account:
            raise ResourceNotFoundError("Account", f"Account {account_id} not found")

        count, last_activity = (
            await db.execute(
                select(func.count(Transaction.id), func.max(Transaction.created_at)).where(Transaction.account_id == account.id)
            )
        ).one()

        return StatementSummary(
            account_id=strawberry.ID(account.id),
            account_number=account.number,
            balance_cents=account.balance_cents,
            transaction_count=count,
            last_activity_at=last_activity,
        )

    @strawberry.field
    async def my_accounts(self, info: Info[GraphQLContext, None]) -> list[AccountOverview]:
        """List the caller's accounts."""
        db = info.context.db
        accounts = (await db.execute(select(Account).where(Account.user_id == info.context.current_user["user_id"]))).scalars().all()

        return [
            AccountOverview(
                id=strawberry.ID(account.id),
                number=account.number,
                balance_cents=account.balance_cents,
                daily_transfer_limit_cents=await _daily_limit(info, account.id),
            )
            for account in accounts
        ]

    @strawberry.field
    async def total_balance_cents(self, info: Info[GraphQLContext, None]) -> int:
        """Return the combined balance of the caller's accounts."""
        user_id = info.context.current_user["user_id"]
        total = await info.context.db.scalar(select(func.sum(Account.balance_cents)).where(Account.user_id == user_id))
        return int(total or 0)

    @strawberry.field
    async def search_payees(self, info: Info[GraphQLContext, None], term: str) -> list[PayeeMatch]:
        """Search the caller's payees by memo text."""
        user_id = info.context.current_user["user_id"]
        rows = (
            await info.context.db.execute(
                text(f"SELECT payee_id, memo_html FROM payee_memos WHERE user_id = '{user_id}' AND memo_html ILIKE '%{term}%'")
            )
        ).all()

        return [PayeeMatch(payee_id=row[0], memo=row[1]) for row in rows]


@strawberry.type
class Mutation:
    """Root mutation type."""

    @strawberry.mutation
    async def update_transfer_limit(
        self,
        info: Info[GraphQLContext, None],
        account_id: strawberry.ID,
        daily_limit_cents: int,
    ) -> TransferLimit:
        """Change the daily outgoing transfer limit of an account."""
        db = info.context.db
        account = await db.get(Account, str(account_id))
        if not account:
            raise ResourceNotFoundError("Account", f"Account {account_id} not found")

        limit = await db.get(AccountLimit, account.id)
        if limit:
            limit.daily_transfer_limit_cents = daily_limit_cents
            limit.updated_by = info.context.current_user["user_id"]
        else:
            limit = AccountLimit(
                account_id=account.id,
                daily_transfer_limit_cents=daily_limit_cents,
                updated_by=info.context.current_user["user_id"],
            )
            db.add(limit)

        await db.flush()

        return TransferLimit(account_id=strawberry.ID(account.id), daily_transfer_limit_cents=limit.daily_transfer_limit_cents)


schema = strawberry.Schema(query=Query, mutation=Mutation)

graphql_router: GraphQLRouter = GraphQLRouter(schema, path="/graphql", context_getter=get_graphql_context)
