from datetime import datetime, timedelta, timezone

import pytest

from app.config import Settings, get_settings
from app.models.payment import PaymentStatus
from app.models.task import Task
from app.services.payments import create_payment_requirement


def test_real_requirement_uses_x402_v2_shape(monkeypatch):
    monkeypatch.setenv("PAYMENT_MODE", "real")
    monkeypatch.setenv("PAYMENT_TOKEN", "USDC")
    monkeypatch.setenv("X402_ASSET", "10458941")
    monkeypatch.setenv("PAYMENT_RECIPIENT", "A" * 58)
    get_settings.cache_clear()
    settings = Settings()
    task = Task(
        title="demo",
        description="demo",
        requirements=[],
        acceptance_criteria=[],
        budget=25,
        deadline=datetime.now(timezone.utc) + timedelta(days=1),
        client_id="client",
    )
    requirement = create_payment_requirement(task, 0.01, "USDC", settings.x402_payment_recipient)

    assert requirement["scheme"] == "exact"
    assert requirement["network"] == settings.x402_network
    assert requirement["asset"] == "10458941"
    assert requirement["asset_id"] == 10458941
    assert requirement["transactionType"] == "axfer"
    assert requirement["amount"] == "10000"
    assert requirement["payTo"] == "A" * 58


def test_algo_requirement_uses_microalgos(monkeypatch):
    monkeypatch.setenv("PAYMENT_TOKEN", "ALGO")
    monkeypatch.setenv("X402_ASSET", "0")
    get_settings.cache_clear()
    task = Task(
        title="demo", description="demo", requirements=[], acceptance_criteria=[], budget=25,
        deadline=datetime.now(timezone.utc) + timedelta(days=1), client_id="client",
    )
    requirement = create_payment_requirement(task, 0.01, "ALGO", "A" * 58)
    assert requirement["asset"] is None
    assert requirement["asset_id"] is None
    assert requirement["paymentType"] == "native"
    assert requirement["transactionType"] == "pay"
    assert requirement["amount"] == "10000"
    assert requirement["extra"]["name"] == "ALGO"
    get_settings.cache_clear()


def test_real_settings_reject_missing_recipient(monkeypatch):
    monkeypatch.setenv("PAYMENT_MODE", "real")
    monkeypatch.setenv("PAYMENT_TOKEN", "USDC")
    monkeypatch.setenv("X402_NETWORK", "algorand:SGO1GKSzyE7IEPItTxCByw9x8FmnrCDexi9/cOUJOiI=")
    monkeypatch.setenv("X402_ASSET", "10458941")
    monkeypatch.setenv("X402_FACILITATOR_URL", "https://facilitator.goplausible.xyz")
    monkeypatch.delenv("PAYMENT_RECIPIENT", raising=False)
    with pytest.raises(ValueError, match="PAYMENT_RECIPIENT"):
        Settings(_env_file=None).validate_real_payment()


def test_payment_states_include_settlement_boundary():
    assert PaymentStatus.required.value == "PAYMENT_REQUIRED"
    assert PaymentStatus.submitted.value == "PAYMENT_SUBMITTED"
    assert PaymentStatus.confirmed.value == "PAYMENT_CONFIRMED"
