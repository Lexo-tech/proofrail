import base64
import os
from datetime import datetime, timedelta, timezone

import pytest
from algosdk import account, encoding, transaction

from app.services.x402 import RealX402Service, X402PaymentError


NETWORK = "algorand:SGO1GKSzyE7IEPItTxCByw9x8FmnrCDexi9/cOUJOiI="


def _native_payload(sender_key, sender, receiver, amount=10_000):
    genesis_hash = base64.b64encode(os.urandom(32)).decode()
    params = transaction.SuggestedParams(1000, 10, 100, genesis_hash, flat_fee=True)
    signed = transaction.PaymentTxn(sender, params, receiver, amount).sign(sender_key)
    raw = base64.b64decode(encoding.msgpack_encode(signed))
    return (
        {"payload": {"paymentGroup": [base64.b64encode(raw).decode()], "paymentIndex": 0}},
        params,
    )


def test_native_algo_verifier_accepts_pay_transaction():
    sender_key, sender = account.generate_account()
    _, receiver = account.generate_account()
    payload, params = _native_payload(sender_key, sender, receiver)

    class FakeAlgod:
        def suggested_params(self):
            return params

    result = RealX402Service._validate_native_transaction(
        payload,
        {"token": "ALGO", "network": NETWORK, "asset": "0", "amount": "10000", "payTo": receiver},
        FakeAlgod(),
    )

    assert result["isValid"] is True
    assert result["transactionType"] == "pay"
    assert result["payer"] == sender
    assert result["receiver"] == receiver
    assert result["asset"] is None


def test_native_algo_verifier_accepts_requirement_without_asset():
    sender_key, sender = account.generate_account()
    _, receiver = account.generate_account()
    payload, params = _native_payload(sender_key, sender, receiver)
    payload["accepted"] = {
        "scheme": "exact",
        "network": NETWORK,
        "token": "ALGO",
        "amount": "10000",
        "payTo": receiver,
        "transactionType": "pay",
    }

    class FakeAlgod:
        def suggested_params(self):
            return params

    result = RealX402Service._validate_native_transaction(
        payload,
        {"scheme": "exact", "token": "ALGO", "network": NETWORK, "asset": None, "amount": "10000", "payTo": receiver},
        FakeAlgod(),
    )

    assert result["isValid"] is True
    assert result["transactionType"] == "pay"
    assert result["payer"] == sender


def test_native_algo_verifier_rejects_accepted_requirement_mismatch():
    sender_key, sender = account.generate_account()
    _, receiver = account.generate_account()
    payload, params = _native_payload(sender_key, sender, receiver)
    payload["accepted"] = {
        "scheme": "exact",
        "network": NETWORK,
        "token": "ALGO",
        "amount": "9999",
        "payTo": receiver,
    }

    class FakeAlgod:
        def suggested_params(self):
            return params

    with pytest.raises(X402PaymentError, match="amount mismatch"):
        RealX402Service._validate_native_transaction(
            payload,
            {"scheme": "exact", "token": "ALGO", "network": NETWORK, "asset": None, "amount": "10000", "payTo": receiver},
            FakeAlgod(),
        )


def test_native_algo_verifier_does_not_accept_asa_requirement_as_native():
    sender_key, sender = account.generate_account()
    _, receiver = account.generate_account()
    payload, params = _native_payload(sender_key, sender, receiver)

    class FakeAlgod:
        def suggested_params(self):
            return params

    with pytest.raises(X402PaymentError, match="token=ALGO"):
        RealX402Service._validate_native_transaction(
            payload,
            {"token": "USDC", "network": NETWORK, "asset": "10458941", "amount": "10000", "payTo": receiver},
            FakeAlgod(),
        )


def test_x402_rejects_expired_authorization():
    with pytest.raises(X402PaymentError, match="expired"):
        RealX402Service._assert_accepted_requirement_matches(
            {"accepted": {"validUntil": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()}},
            {},
        )
