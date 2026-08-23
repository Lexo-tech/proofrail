from decimal import Decimal, ROUND_HALF_UP

from app.config import get_settings
from app.models.payment import Payment, PaymentAuthorizationRequest, PaymentStatus
from app.models.task import Task
from app.models.verification import FinalVerificationStatus, Verification


def amount_to_atomic_units(amount: float, decimals: int = 6) -> str:
    scale = Decimal(10) ** decimals
    atomic = (Decimal(str(amount)) * scale).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return str(int(atomic))


def create_payment_requirement(task: Task, amount: float, currency: str, escrow_address: str) -> dict:
    settings = get_settings()
    normalized_currency = (currency or settings.x402_payment_token).upper()
    if normalized_currency not in {"ALGO", "USDC"}:
        raise ValueError("Algorand x402 settlement supports ALGO or USDC")
    native_algo = normalized_currency == "ALGO"
    expected_asset = "0" if native_algo else "10458941"
    asset = settings.x402_asset
    if asset != expected_asset:
        raise ValueError(f"X402_ASSET must be {expected_asset} when PAYMENT_TOKEN={normalized_currency}")
    amount_atomic = amount_to_atomic_units(amount, 6)
    asset_value = None if native_algo else asset
    return {
        "scheme": "exact",
        "token": normalized_currency,
        "network": settings.x402_network,
        "asset": asset_value,
        "asset_id": None if native_algo else int(asset),
        "paymentType": "native" if native_algo else "asa",
        "transactionType": "pay" if native_algo else "axfer",
        "amount": amount_atomic,
        "payTo": escrow_address,
        "resource": f"proofrail://tasks/{task.task_id}/payment",
        "description": f"Proofrail protected payment for task {task.task_id}",
        "mimeType": "application/json",
        "maxTimeoutSeconds": settings.x402_timeout_seconds,
        "extra": {"name": normalized_currency, "decimals": 6},
    }


def create_held_payment(
    task: Task,
    request: PaymentAuthorizationRequest,
    requirement: dict,
    verification_result: dict,
    settlement_tx_id: str,
    payer_address: str,
    escrow_address: str,
    developer_address: str,
) -> Payment:
    return Payment(
        task_id=task.task_id,
        verification_id=request.verification_id or "pending-verification",
        client_id=task.client_id,
        agent_id=task.assigned_agent_id or "",
        amount=request.amount,
        currency=request.currency.upper(),
        status=PaymentStatus.held,
        x402_requirement=requirement,
        x402_verification=verification_result,
        payer_address=payer_address,
        escrow_address=escrow_address,
        developer_address=developer_address,
        x402_settlement_tx_id=settlement_tx_id,
    )


def authorize_payment(
    task: Task,
    verification: Verification,
    request: PaymentAuthorizationRequest,
    x402_service=None,
) -> Payment:
    if request.task_id != task.task_id or verification.task_id != task.task_id:
        raise ValueError("Task and verification do not match")
    if verification.verification_id != request.verification_id:
        raise ValueError("Verification does not match request")
    if verification.final_status != FinalVerificationStatus.verified:
        raise ValueError("Payment requires VERIFIED verification")

    payment = Payment(
        task_id=task.task_id,
        verification_id=verification.verification_id,
        client_id=task.client_id,
        agent_id=verification.agent_id,
        amount=request.amount,
        currency=request.currency.upper(),
        status=PaymentStatus.authorized,
    )
    if x402_service is not None:
        payment.x402_requirement = x402_service.create_payment_requirement(payment.payment_id, payment.amount, payment.currency)
    else:
        payment.x402_requirement = {
            "protocol": "x402",
            "status": "legacy-compatibility-only",
            "payment_id": payment.payment_id,
            "amount": payment.amount,
            "currency": payment.currency,
            "available": False,
        }
    return payment
