"""Per-account transfer limit model."""

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func

from ..core.db import Base


class AccountLimit(Base):
    """Daily outgoing transfer limit for an account."""

    __tablename__ = "account_limits"

    account_id = Column(String(36), ForeignKey("accounts.id"), primary_key=True)

    daily_transfer_limit_cents = Column(Integer, nullable=False, default=500_000)

    updated_by = Column(String(36), ForeignKey("users.id"), nullable=True)

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        """String representation of AccountLimit."""
        return f"<AccountLimit(account_id={self.account_id}, daily={self.daily_transfer_limit_cents})>"
