import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Enum, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base

PaymentStatusEnum = Enum(
    "INITIATED",
    "SUCCESS",
    "FAILED",
    name="payment_status_enum",
    create_type=False,  # Đã được tạo sẵn trong 03_payment_init.sql
)


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    amount = Column(Numeric(15, 2), nullable=False)
    provider = Column(String(30), nullable=False, default="VNPAY")
    vnp_txn_ref = Column(String(100), unique=True, nullable=False, index=True)
    vnp_transaction_no = Column(String(100), nullable=True)
    status = Column(PaymentStatusEnum, nullable=False, default="INITIATED")
    raw_callback_payload = Column(JSONB, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )