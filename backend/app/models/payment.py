from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PaymentStatus(str, Enum):
    required = "PAYMENT_REQUIRED"
    submitted = "PAYMENT_SUBMITTED"
    confirmed = "PAYMENT_CONFIRMED"
    rejected = "PAYMENT_REJECTED"
    pending = "PENDING"
    authorized = "AUTHORIZED"
    held = "HELD"
    released = "RELEASED"
    revision_required = "REVISION_REQUIRED"
    refund_pending = "REFUND_PENDING"
    refunded = "REFUNDED"
    paid = "PAID"
    failed = "FAILED"


class PaymentAuthorizationRequest(BaseModel):
    task_id: str = Field(..., min_length=1)
    verification_id: str | None = Field(default=None, min_length=1)
    amount: float = Field(..., gt=0)
    currency: str = Field(..., min_length=1, max_length=10)
    payment_payload: dict | None = None


class Payment(BaseModel):
    payment_id: str = Field(default_factory=lambda: str(uuid4()))
    task_id: str
    verification_id: str
    client_id: str
    agent_id: str
    amount: float = Field(..., gt=0)
    currency: str
    status: PaymentStatus = PaymentStatus.pending
    transaction_id: str | None = None
    x402_requirement: dict = Field(default_factory=dict)
    x402_verification: dict = Field(default_factory=dict)
    payer_address: str | None = None
    escrow_address: str | None = None
    developer_address: str | None = None
    x402_settlement_tx_id: str | None = None
    network: str | None = None
    asset: str | None = None
    recipient: str | None = None
    confirmed_at: datetime | None = None
    release_transaction_id: str | None = None
    refund_transaction_id: str | None = None
    failure_reason: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
