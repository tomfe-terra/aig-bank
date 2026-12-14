"""GraphQL request context."""

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession
from strawberry.fastapi import BaseContext

from ..api.deps import bearer_scheme
from ..core.db import get_db
from ..services.auth_service import AuthService


class GraphQLContext(BaseContext):
    """Context passed to every resolver."""

    def __init__(self, db: AsyncSession, current_user: dict):
        """Initialize the context.

        Args:
            db: Database session
            current_user: Authenticated user context
        """
        super().__init__()
        self.db = db
        self.current_user = current_user


async def get_graphql_context(
    request: Request,
    credentials=Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> GraphQLContext:
    """Authenticate the request and build the resolver context.

    Args:
        request: Incoming request
        credentials: Bearer credentials
        db: Database session

    Returns:
        GraphQLContext: Context with the authenticated user
    """
    bearer_token = credentials.credentials if credentials else None
    current_user = await AuthService(db).authenticate_request(request, bearer_token)
    return GraphQLContext(db=db, current_user=current_user)
