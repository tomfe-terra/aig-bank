"""Bearer token authentication for gRPC calls."""

import grpc
from grpc import aio

from ..core.db import async_session
from ..core.errors import InvalidCredentialsError, InvalidTokenError
from ..services.auth_service import AuthService


async def authenticate(context: aio.ServicerContext) -> dict:
    """Resolve the caller from the `authorization: Bearer <token>` metadata entry.

    Aborts the call with UNAUTHENTICATED when the token is missing or invalid.
    """
    metadata = dict(context.invocation_metadata() or ())
    header = metadata.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        await context.abort(grpc.StatusCode.UNAUTHENTICATED, "Missing bearer token")

    try:
        async with async_session() as db:
            return await AuthService(db).verify_jwt_token_and_get_user(token)
    except (InvalidTokenError, InvalidCredentialsError):
        await context.abort(grpc.StatusCode.UNAUTHENTICATED, "Invalid bearer token")
        raise
