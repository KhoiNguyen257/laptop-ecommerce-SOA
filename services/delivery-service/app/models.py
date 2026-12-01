import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Enum, Integer, JSON, Numeric, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base

ShipmentStatusEnum = Enum(
    "READY_TO_PICK",
    "DELIVERING",
    "DELIVERED",
    "RETURNED",
    name="shipment_status_enum",
    create_type=False,  # Đã được tạo sẵn trong 04_delivery_init.sql
)


class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(Uuid(as_uuid=True), unique=True, nullable=False, index=True)
    provider = Column(String(30), nullable=False, default="GHN")
    tracking_code = Column(String(50), unique=True, nullable=False, index=True)
    shipping_fee = Column(Numeric(15, 2), nullable=False)
    weight_gram = Column(Integer, nullable=False)
    receiver_info = Column(JSON().with_variant(JSONB, "postgresql"), nullable=False)
    status = Column(ShipmentStatusEnum, nullable=False, default="READY_TO_PICK")
    raw_webhook_logs = Column(JSON().with_variant(JSONB, "postgresql"), nullable=True, default=list)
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