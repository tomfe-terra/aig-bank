"""Profile preference endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.errors import ResourceNotFoundError
from ...models.user_model import User
from ...schemas.statement_schemas import UserPreferencesRead, UserPreferencesUpdate
from ..deps import get_current_user

router = APIRouter(tags=["Users"])


@router.patch(
    "/users/me/preferences",
    response_model=UserPreferencesRead,
    summary="Update My Preferences",
    description="Update contact preferences on your profile.",
)
async def update_my_preferences(
    update: UserPreferencesUpdate,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserPreferencesRead:
    """Update the caller's profile preferences.

    Args:
        update: Preference fields to change
        current_user: Authenticated user context
        db: Database session

    Returns:
        UserPreferencesRead: Updated preferences
    """
    user = await db.get(User, current_user["user_id"])
    if not user:
        raise ResourceNotFoundError("User", "Current user not found")

    for field, value in update.changes().items():
        if hasattr(user, field):
            setattr(user, field, value)

    await db.flush()

    return UserPreferencesRead(
        user_id=user.id,
        email=user.email,
        phone=user.phone,
        address=user.address,
        role=user.role,
        status=user.status,
    )
