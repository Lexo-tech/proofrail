from app.models.payment import Payment
from app.services.algorand import (
    prepare_algo_transaction,
    prepare_algo_transaction_from_escrow,
    send_algo_transaction,
    send_algo_transaction_from_escrow,
    send_asset_transaction_from_escrow,
)


def prepare_payment_settlement(payment: Payment, receiver: str) -> dict:
    if payment.currency.upper() != "ALGO":
        raise ValueError("Only ALGO settlement preparation is supported")
    amount_microalgos = int(round(payment.amount * 1_000_000))
    return prepare_algo_transaction(
        receiver=receiver,
        amount_microalgos=amount_microalgos,
        note=f"Payment {payment.payment_id}",
    )


def submit_payment_settlement(payment: Payment, receiver: str) -> str:
    if payment.currency.upper() != "ALGO":
        raise ValueError("Only ALGO settlement is supported")
    amount_microalgos = int(round(payment.amount * 1_000_000))
    return send_algo_transaction(
        receiver=receiver,
        amount_microalgos=amount_microalgos,
        note=f"Payment {payment.payment_id}",
    )


def release_escrow_payment(payment: Payment, receiver: str, asset_id: int) -> str:
    if payment.status != "HELD":
        raise ValueError("Only HELD payments can be released")
    if payment.currency.upper() == "ALGO":
        return send_algo_transaction_from_escrow(
            receiver=receiver,
            amount_microalgos=int(round(payment.amount * 1_000_000)),
            note=f"Proofrail release {payment.payment_id}",
        )
    return send_asset_transaction_from_escrow(
        receiver=receiver,
        asset_id=asset_id,
        amount=int(round(payment.amount * 1_000_000)),
        note=f"Proofrail release {payment.payment_id}",
    )


def refund_escrow_payment(payment: Payment, receiver: str, asset_id: int) -> str:
    if payment.status not in {"HELD", "REFUND_PENDING"}:
        raise ValueError("Only held or pending-refund payments can be refunded")
    return send_asset_transaction_from_escrow(
        receiver=receiver,
        asset_id=asset_id,
        amount=int(round(payment.amount * 1_000_000)),
        note=f"Proofrail refund {payment.payment_id}",
    )
