from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.database import get_database
from app.models.payment import Payment, PaymentAuthorizationRequest, PaymentStatus
from app.models.task import Task
from app.models.verification import Verification
from app.services.algorand import get_escrow_account
from app.services.payment_settlement import refund_escrow_payment, release_escrow_payment
from app.services.payments import authorize_payment, create_held_payment, create_payment_requirement
from app.services.x402 import RealX402Service, X402PaymentError


router = APIRouter(prefix="/payments", tags=["payments"])


async def _payment_document(payment_id: str, db: AsyncIOMotorDatabase) -> dict:
    document = await db.payments.find_one({"payment_id": payment_id}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=404, detail="Payment not found")
    return document


@router.post("/requirements", response_model=dict)
async def payment_requirements(payload: PaymentAuthorizationRequest, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict:
    task_document = await db.tasks.find_one({"task_id": payload.task_id}, {"_id": 0})
    if not task_document:
        raise HTTPException(status_code=404, detail="Task not found")
    if not task_document.get("assigned_agent_id"):
        raise HTTPException(status_code=409, detail="Task must have an assigned agent before payment")
    if not task_document.get("requirements_approved", False):
        raise HTTPException(status_code=409, detail="Requirements must be approved before payment")
    try:
        _, escrow_address = get_escrow_account()
        requirement = create_payment_requirement(Task(**task_document), payload.amount, payload.currency, escrow_address)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"paymentRequirements": requirement, "escrow_address": escrow_address}


@router.post("/authorize", response_model=Payment, status_code=status.HTTP_201_CREATED)
async def authorize_payment_endpoint(payload: PaymentAuthorizationRequest, db: AsyncIOMotorDatabase = Depends(get_database)) -> Payment:
    task_document = await db.tasks.find_one({"task_id": payload.task_id}, {"_id": 0})
    if not task_document:
        raise HTTPException(status_code=404, detail="Task not found")
    task = Task(**task_document)
    if not payload.payment_payload:
        if not payload.verification_id:
            raise HTTPException(status_code=400, detail="A real x402 payment_payload is required")
        verification_document = await db.verifications.find_one({"verification_id": payload.verification_id}, {"_id": 0})
        if not verification_document:
            raise HTTPException(status_code=404, detail="Verification not found")
        if await db.payments.find_one({"task_id": payload.task_id}, {"_id": 0}):
            raise HTTPException(status_code=409, detail="Payment already exists for task")
        try:
            legacy_payment = authorize_payment(task, Verification(**verification_document), payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await db.payments.insert_one(legacy_payment.model_dump(mode="json"))
        return legacy_payment
    if not task.assigned_agent_id:
        raise HTTPException(status_code=409, detail="Task must have an assigned agent before payment")
    if not task.requirements_approved:
        raise HTTPException(status_code=409, detail="Requirements must be approved before payment")
    if await db.payments.find_one({"task_id": payload.task_id}, {"_id": 0}):
        raise HTTPException(status_code=409, detail="Payment already exists for task")

    agent_document = await db.agents.find_one({"agent_id": task.assigned_agent_id}, {"_id": 0})
    if not agent_document:
        raise HTTPException(status_code=404, detail="Assigned agent not found")
    developer = await db.developers.find_one({"developer_id": agent_document["developer_id"]}, {"_id": 0})
    if not developer or not developer.get("wallet_address"):
        raise HTTPException(status_code=409, detail="Developer agent has no Algorand wallet address")

    try:
        _, escrow_address = get_escrow_account()
        requirement = create_payment_requirement(task, payload.amount, payload.currency, escrow_address)
        x402 = RealX402Service()
        verification = await x402.verify_algorand_payment(payload.payment_payload, requirement)
        x402.assert_valid_verification(verification)
        verified_transaction_id = verification.get("transaction") or verification.get("txId") or verification.get("transactionId")
        if verified_transaction_id and await db.payments.find_one(
            {
                "$or": [
                    {"transaction_id": verified_transaction_id},
                    {"x402_settlement_tx_id": verified_transaction_id},
                ]
            },
            {"_id": 0},
        ):
            raise X402PaymentError("x402 payment transaction has already been used")
        settlement = await x402.settle_algorand_payment(payload.payment_payload, requirement)
        x402_transaction_id = x402.settlement_transaction_id(settlement)
        payer_address = settlement.get("payer") or verification.get("payer") or settlement.get("payerAddress")
        if not payer_address:
            raise X402PaymentError("x402 facilitator returned no payer address; refund cannot be safely targeted")
        payment = create_held_payment(task, payload, requirement, verification, x402_transaction_id, payer_address, escrow_address, developer["wallet_address"])
    except (ValueError, X402PaymentError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await db.payments.insert_one(payment.model_dump(mode="json"))
    return payment


@router.post("/{payment_id}/release", response_model=Payment)
async def release_payment(payment_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> Payment:
    document = await _payment_document(payment_id, db)
    payment = Payment(**document)
    if payment.status != PaymentStatus.held:
        raise HTTPException(status_code=409, detail="Only HELD payments can be released")
    task_document = await db.tasks.find_one({"task_id": payment.task_id}, {"_id": 0})
    if not task_document or task_document.get("status") != "accepted":
        raise HTTPException(status_code=409, detail="Final client acceptance is required before settlement")
    verification = await db.verifications.find_one({"task_id": payment.task_id}, {"_id": 0})
    work = await db.work_packages.find_one({"task_id": payment.task_id}, {"_id": 0})
    if not verification or verification.get("status") != "verified" or not work:
        raise HTTPException(status_code=409, detail="Verified work is required before settlement")
    if not payment.developer_address:
        raise HTTPException(status_code=409, detail="Payment has no developer recipient")
    try:
        from app.config import get_settings
        settings = get_settings()
        if settings.payment_mode.lower() == "real":
            from algosdk import encoding
            if not encoding.is_valid_address(payment.developer_address):
                raise HTTPException(status_code=409, detail="Payment developer recipient is invalid")
        tx_id = f"mock_settlement_{payment.payment_id}" if settings.payment_mode.lower() == "mock" else release_escrow_payment(payment, payment.developer_address, int(settings.x402_asset))
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    changes = {"status": PaymentStatus.released.value, "release_transaction_id": tx_id, "transaction_id": tx_id, "completed_at": datetime.now(timezone.utc).isoformat()}
    await db.payments.update_one({"payment_id": payment_id}, {"$set": changes})
    document.update(changes)
    return Payment(**document)


@router.post("/{payment_id}/refund", response_model=Payment)
async def refund_payment(payment_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> Payment:
    document = await _payment_document(payment_id, db)
    payment = Payment(**document)
    if payment.status not in {PaymentStatus.held, PaymentStatus.refund_pending}:
        raise HTTPException(status_code=409, detail="Only held payments can be refunded")
    try:
        from app.config import get_settings
        tx_id = refund_escrow_payment(payment, payment.payer_address or "", int(get_settings().x402_asset))
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    changes = {"status": PaymentStatus.refunded.value, "refund_transaction_id": tx_id, "transaction_id": tx_id, "completed_at": datetime.now(timezone.utc).isoformat()}
    await db.payments.update_one({"payment_id": payment_id}, {"$set": changes})
    document.update(changes)
    return Payment(**document)


@router.get("", response_model=list[Payment])
async def list_payments(task_id: str | None = None, db: AsyncIOMotorDatabase = Depends(get_database)) -> list[Payment]:
    query = {"task_id": task_id} if task_id else {}
    return [Payment(**document) async for document in db.payments.find(query, {"_id": 0})]


@router.get("/{payment_id}", response_model=Payment)
async def get_payment(payment_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> Payment:
    return Payment(**await _payment_document(payment_id, db))
