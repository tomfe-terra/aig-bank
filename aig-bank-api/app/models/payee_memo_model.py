"""Payee memo model for notes attached to saved payees."""

from sqlalchemy import Column, DateTime, ForeignKey, String, Text, func

from ..core.db import Base
from ..utils.id_generator import generate_uuid_str


class PayeeMemo(Base):
    """A memo a customer keeps about a payee account."""

    __tablename__ = "payee_memos"

    id = Column(String(36), primary_key=True, default=generate_uuid_str, index=True)

    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)

    payee_id = Column(String(64), nullable=False, index=True)

    memo_html = Column(Text, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        """String representation of PayeeMemo."""
        return f"<PayeeMemo(id={self.id}, user_id={self.user_id}, payee_id={self.payee_id})>"
