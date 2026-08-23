from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.config import get_settings
from app.models.payment import Payment, PaymentStatus
from app.models.verification import Verification
from app.services.payment_settlement import refund_escrow_payment, release_escrow_payment


async def sync_payment_after_verification(db: AsyncIOMotorDatabase, verification: Verification) -> None:
    document = await db.payments.find_one({"task_id": verification.task_id}, {"_id": 0})
    if not document:
        return

    if verification.final_status == "VERIFIED":
        if document.get("status") != PaymentStatus.held.value:
            return
        try:
            tx_id = release_escrow_payment(
                payment=Payment(**document),
                receiver=document.get("developer_address") or "",
                asset_id=int(get_settings().x402_asset),
            )
        except Exception as exc:
            await db.payments.update_one({"payment_id": document["payment_id"]}, {"$set": {"failure_reason": str(exc)}})
            return
        await db.payments.update_one(
            {"payment_id": document["payment_id"]},
            {"$set": {
                "status": PaymentStatus.released.value,
                "verification_id": verification.verification_id,
                "release_transaction_id": tx_id,
                "transaction_id": tx_id,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            }},
        )
        return

    if verification.final_status != "FAILED":
        return

    max_revisions = get_settings().max_revisions
    if verification.revision_number < max_revisions:
        await db.payments.update_one(
            {"payment_id": document["payment_id"]},
            {"$set": {"status": PaymentStatus.revision_required.value, "verification_id": verification.verification_id}},
        )
        return

    await db.payments.update_one(
        {"payment_id": document["payment_id"]},
        {"$set": {"status": PaymentStatus.refund_pending.value, "verification_id": verification.verification_id}},
    )
    try:
        payment = Payment(**{**document, "status": PaymentStatus.refund_pending.value})
        tx_id = refund_escrow_payment(payment, payment.payer_address or "", int(get_settings().x402_asset))
    except Exception as exc:
        await db.payments.update_one({"payment_id": document["payment_id"]}, {"$set": {"failure_reason": str(exc)}})
        return
    await db.payments.update_one(
        {"payment_id": document["payment_id"]},
        {"$set": {
            "status": PaymentStatus.refunded.value,
            "refund_transaction_id": tx_id,
            "transaction_id": tx_id,
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }},
    )
