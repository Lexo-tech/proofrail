from algosdk import account, mnemonic
from algosdk.transaction import AssetTransferTxn, PaymentTxn
from algosdk.v2client.algod import AlgodClient

from app.config import get_settings


def get_algod_client() -> AlgodClient:
    settings = get_settings()
    return AlgodClient(settings.algod_token, settings.algod_server)


def get_creator_account() -> tuple[str, str]:
    return get_account_from_mnemonic(get_settings().algorand_creator_mnemonic, "ALGORAND_CREATOR_MNEMONIC")


def get_escrow_account() -> tuple[str, str]:
    return get_account_from_mnemonic(get_settings().algorand_escrow_mnemonic, "ALGORAND_ESCROW_MNEMONIC")


def get_account_from_mnemonic(account_mnemonic: str, setting_name: str) -> tuple[str, str]:
    if not account_mnemonic:
        raise ValueError(f"{setting_name} is not configured")

    private_key = mnemonic.to_private_key(account_mnemonic)
    address = account.address_from_private_key(private_key)
    return private_key, address


def get_creator_balance_microalgos() -> int:
    client = get_algod_client()
    _, address = get_creator_account()
    account_info = client.account_info(address)
    return int(account_info.get("amount", 0))


def send_algo_transaction(receiver: str, amount_microalgos: int, note: str | None = None) -> str:
    if amount_microalgos <= 0:
        raise ValueError("amount_microalgos must be greater than zero")

    prepared = prepare_algo_transaction(receiver, amount_microalgos, note)
    client = get_algod_client()
    private_key, _ = get_creator_account()
    signed_transaction = prepared["transaction"].sign(private_key)
    return client.send_transaction(signed_transaction)


def send_algo_transaction_from_escrow(receiver: str, amount_microalgos: int, note: str | None = None) -> str:
    if amount_microalgos <= 0:
        raise ValueError("amount_microalgos must be greater than zero")
    prepared = prepare_algo_transaction_from_escrow(receiver, amount_microalgos, note)
    client = get_algod_client()
    private_key, _ = get_escrow_account()
    return client.send_transaction(prepared["transaction"].sign(private_key))


def prepare_algo_transaction(receiver: str, amount_microalgos: int, note: str | None = None) -> dict:
    if amount_microalgos <= 0:
        raise ValueError("amount_microalgos must be greater than zero")

    client = get_algod_client()
    _, sender = get_creator_account()
    suggested_params = client.suggested_params()
    transaction = PaymentTxn(
        sender=sender,
        sp=suggested_params,
        receiver=receiver,
        amt=amount_microalgos,
        note=note.encode("utf-8") if note else None,
    )
    return {
        "transaction": transaction,
        "sender": sender,
        "receiver": receiver,
        "amount_microalgos": amount_microalgos,
        "note": note,
    }


def prepare_algo_transaction_from_escrow(receiver: str, amount_microalgos: int, note: str | None = None) -> dict:
    if amount_microalgos <= 0:
        raise ValueError("amount_microalgos must be greater than zero")
    client = get_algod_client()
    _, sender = get_escrow_account()
    transaction = PaymentTxn(
        sender=sender,
        sp=client.suggested_params(),
        receiver=receiver,
        amt=amount_microalgos,
        note=note.encode("utf-8") if note else None,
    )
    return {
        "transaction": transaction,
        "sender": sender,
        "receiver": receiver,
        "amount_microalgos": amount_microalgos,
        "note": note,
    }


def send_asset_transaction_from_escrow(receiver: str, asset_id: int, amount: int, note: str | None = None) -> str:
    if asset_id <= 0 or amount <= 0:
        raise ValueError("asset_id and amount must be greater than zero")
    client = get_algod_client()
    private_key, sender = get_escrow_account()
    transaction = AssetTransferTxn(
        sender=sender,
        sp=client.suggested_params(),
        receiver=receiver,
        amt=amount,
        index=asset_id,
        note=note.encode("utf-8") if note else None,
    )
    txid = client.send_transaction(transaction.sign(private_key))
    return txid
