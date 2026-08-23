import asyncio
import base64
from datetime import datetime, timezone
from typing import Any, Protocol

import httpx

from app.config import get_settings


class X402PaymentInterface(Protocol):
    def create_payment_requirement(self, payment_id: str, amount: float, currency: str) -> dict: ...

    def authorize_payment(self, payment_requirement: dict, proof: dict) -> str: ...


class X402ServiceUnavailable(RuntimeError):
    pass


class X402PaymentError(RuntimeError):
    pass


class RealX402Service:
    """HTTP client for the official Algorand-compatible x402 facilitator."""

    def __init__(self, facilitator_url: str | None = None):
        self.facilitator_url = (facilitator_url or get_settings().x402_facilitator_url).rstrip("/")

    @staticmethod
    def _native_payment_transaction(payment_payload: dict) -> tuple[bytes, Any]:
        """Decode the signed native-ALGO transaction from an x402 V2 payload."""
        try:
            from algosdk import encoding

            group = (payment_payload.get("payload") or {}).get("paymentGroup") or []
            index = (payment_payload.get("payload") or {}).get("paymentIndex", 0)
            if len(group) != 1 or int(index) != 0:
                raise ValueError("native ALGO payment must contain one payment transaction")
            raw = base64.b64decode(group[0], validate=True)
            signed = encoding.msgpack_decode(base64.b64encode(raw).decode("ascii"))
            if not hasattr(signed, "transaction") or not signed.signature:
                raise ValueError("native ALGO payment must be signed")
            return raw, signed
        except Exception as exc:
            if isinstance(exc, X402PaymentError):
                raise
            raise X402PaymentError(f"invalid native ALGO payment payload: {exc}") from exc

    @staticmethod
    def _address(value: Any) -> str:
        from algosdk import encoding

        return encoding.encode_address(value) if isinstance(value, bytes) else str(value)

    @staticmethod
    def is_native_algo_requirement(payment_requirements: dict) -> bool:
        token = str(payment_requirements.get("token") or (payment_requirements.get("extra") or {}).get("name") or "").upper()
        asset = payment_requirements.get("asset_id", payment_requirements.get("asset"))
        return token == "ALGO" and asset in (None, "", "0", 0)

    @staticmethod
    def _assert_accepted_requirement_matches(payment_payload: dict, payment_requirements: dict) -> None:
        accepted = payment_payload.get("accepted") or {}
        if not accepted:
            return
        fields = ("scheme", "network", "token", "amount", "payTo")
        for field in fields:
            if accepted.get(field) != payment_requirements.get(field):
                raise X402PaymentError(f"x402 accepted requirement {field} mismatch")
        expected_asset = payment_requirements.get("asset_id", payment_requirements.get("asset"))
        accepted_asset = accepted.get("asset_id", accepted.get("asset"))
        if expected_asset in (None, "", "0", 0):
            if accepted_asset not in (None, "", "0", 0):
                raise X402PaymentError("x402 accepted requirement asset mismatch")
        elif str(accepted_asset) != str(expected_asset):
            raise X402PaymentError("x402 accepted requirement asset mismatch")
        expiry = accepted.get("validUntil") or accepted.get("expiresAt") or payment_payload.get("expiresAt")
        if expiry is not None:
            try:
                expiry_timestamp = float(expiry) if isinstance(expiry, (int, float)) else datetime.fromisoformat(str(expiry).replace("Z", "+00:00")).timestamp()
            except (TypeError, ValueError) as exc:
                raise X402PaymentError("x402 payment expiry is invalid") from exc
            if expiry_timestamp <= datetime.now(timezone.utc).timestamp():
                raise X402PaymentError("x402 payment authorization has expired")

    @classmethod
    def _validate_native_transaction(cls, payment_payload: dict, payment_requirements: dict, algod_client: Any) -> dict:
        """Validate a native ALGO payment without treating asset 0 as an ASA."""
        from algosdk import constants, encoding
        from nacl.signing import VerifyKey

        cls._assert_accepted_requirement_matches(payment_payload, payment_requirements)
        token = str(payment_requirements.get("token") or (payment_requirements.get("extra") or {}).get("name") or "").upper()
        if token != "ALGO":
            raise X402PaymentError("native verifier requires token=ALGO")
        asset = payment_requirements.get("asset_id", payment_requirements.get("asset"))
        if asset not in (None, "", "0", 0):
            raise X402PaymentError("native ALGO payment requirement must not specify an ASA asset")
        if payment_requirements.get("network") != get_settings().x402_network:
            raise X402PaymentError("native ALGO payment network mismatch")

        raw, signed = cls._native_payment_transaction(payment_payload)
        txn = signed.transaction
        sender = cls._address(txn.sender)
        receiver = cls._address(txn.receiver)
        expected_receiver = str(payment_requirements.get("payTo") or payment_requirements.get("receiver") or "")
        expected_amount = int(payment_requirements.get("amount") or 0)

        if txn.type != "pay":
            raise X402PaymentError(f"native ALGO payment transaction type is {txn.type}, expected pay")
        if receiver != expected_receiver:
            raise X402PaymentError("native ALGO payment receiver mismatch")
        if int(txn.amt) != expected_amount:
            raise X402PaymentError("native ALGO payment amount mismatch")
        if getattr(txn, "close_remainder_to", None) or getattr(txn, "rekey_to", None) or getattr(txn, "lease", None):
            raise X402PaymentError("native ALGO payment contains a disallowed close, rekey, or lease field")

        params = algod_client.suggested_params()
        txn_genesis_hash = txn.genesis_hash if isinstance(txn.genesis_hash, str) else base64.b64encode(txn.genesis_hash).decode("ascii")
        expected_genesis_hash = params.gh if isinstance(params.gh, str) else base64.b64encode(params.gh).decode("ascii")
        if txn_genesis_hash != expected_genesis_hash:
            raise X402PaymentError("native ALGO payment genesis hash mismatch")
        try:
            VerifyKey(encoding.decode_address(sender)).verify(
                constants.txid_prefix + base64.b64decode(encoding.msgpack_encode(txn)),
                base64.b64decode(signed.signature),
            )
        except Exception as exc:
            raise X402PaymentError("native ALGO payment signature is invalid") from exc

        return {
            "isValid": True,
            "payer": sender,
            "transaction": signed.get_txid(),
            "transactionType": txn.type,
            "token": "ALGO",
            "asset": None,
            "amount": int(txn.amt),
            "receiver": receiver,
            "network": payment_requirements.get("network"),
            "rawTransaction": raw,
        }

    async def verify_algorand_payment(self, payment_payload: dict, payment_requirements: dict) -> dict:
        if self.is_native_algo_requirement(payment_requirements):
            return await self.verify_native(payment_payload, payment_requirements)
        return await self.verify(payment_payload, payment_requirements)

    async def settle_algorand_payment(self, payment_payload: dict, payment_requirements: dict) -> dict:
        if self.is_native_algo_requirement(payment_requirements):
            return await self.settle_native(payment_payload, payment_requirements)
        return await self.settle(payment_payload, payment_requirements)

    async def verify_native(self, payment_payload: dict, payment_requirements: dict) -> dict:
        """Verify a native ALGO x402 payment against Algorand TestNet."""
        from algosdk.v2client.algod import AlgodClient

        settings = get_settings()
        client = AlgodClient(settings.algod_token, settings.algod_server)
        result = await asyncio.to_thread(self._validate_native_transaction, payment_payload, payment_requirements, client)
        result.pop("rawTransaction", None)
        print(
            f"[PROOFRAIL] Payment token=ALGO transaction type={result['transactionType']} "
            f"sender={result['payer']} receiver={result['receiver']} "
            f"required_amount={payment_requirements.get('amount')} microALGO "
            f"actual_amount={result['amount']} network={result['network']} verification=PASS"
        )
        return result

    async def settle_native(self, payment_payload: dict, payment_requirements: dict) -> dict:
        """Submit a verified native ALGO payment and wait for TestNet confirmation."""
        from algosdk.v2client.algod import AlgodClient

        settings = get_settings()
        client = AlgodClient(settings.algod_token, settings.algod_server)
        result = await asyncio.to_thread(self._validate_native_transaction, payment_payload, payment_requirements, client)
        raw = result.pop("rawTransaction")
        txid = result["transaction"]

        def submit_and_confirm() -> dict:
            try:
                client.send_raw_transaction(base64.b64encode(raw).decode("ascii"))
            except Exception as exc:
                try:
                    pending = client.pending_transaction_info(txid)
                except Exception:
                    raise X402PaymentError(f"native ALGO transaction submission failed: {exc}") from exc
                if not pending.get("confirmed-round"):
                    raise X402PaymentError(f"native ALGO transaction submission failed: {exc}") from exc
                return pending
            from algosdk.transaction import wait_for_confirmation

            confirmed = wait_for_confirmation(client, txid, 10)
            if not confirmed.get("confirmed-round"):
                raise X402PaymentError("native ALGO transaction was not confirmed")
            return confirmed

        confirmed = await asyncio.to_thread(submit_and_confirm)
        print(f"[X402] Native ALGO payment confirmed: tx_id={txid} confirmed_round={confirmed.get('confirmed-round')}")
        return {
            "success": True,
            "transaction": txid,
            "payer": result["payer"],
            "network": result["network"],
            "transactionType": result["transactionType"],
            "token": "ALGO",
            "asset": None,
            "amount": result["amount"],
            "receiver": result["receiver"],
            "confirmedRound": confirmed.get("confirmed-round"),
        }

    async def verify(self, payment_payload: dict, payment_requirements: dict) -> dict:
        try:
            from x402.http import FacilitatorConfig, HTTPFacilitatorClient
            from x402.schemas import PaymentPayload, PaymentRequirements

            payload = PaymentPayload.model_validate(payment_payload)
            requirements = PaymentRequirements.model_validate(payment_requirements)
            async with HTTPFacilitatorClient(FacilitatorConfig(url=self.facilitator_url)) as client:
                result = await client.verify(payload, requirements)
            return result.model_dump(by_alias=True, exclude_none=True)
        except ImportError:
            raise X402PaymentError("x402-avm is not installed")
        except Exception as exc:
            if isinstance(exc, X402PaymentError):
                raise
            raise X402PaymentError(f"x402 facilitator verification failed: {exc}") from exc

    async def settle(self, payment_payload: dict, payment_requirements: dict) -> dict:
        try:
            from x402.http import FacilitatorConfig, HTTPFacilitatorClient
            from x402.schemas import PaymentPayload, PaymentRequirements

            payload = PaymentPayload.model_validate(payment_payload)
            requirements = PaymentRequirements.model_validate(payment_requirements)
            async with HTTPFacilitatorClient(FacilitatorConfig(url=self.facilitator_url)) as client:
                result = await client.settle(payload, requirements)
            return result.model_dump(by_alias=True, exclude_none=True)
        except ImportError:
            raise X402PaymentError("x402-avm is not installed")
        except Exception as exc:
            if isinstance(exc, X402PaymentError):
                raise
            raise X402PaymentError(f"x402 facilitator settlement failed: {exc}") from exc

    async def _post(self, path: str, body: dict, operation: str) -> dict:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(f"{self.facilitator_url}{path}", json=body)
        except httpx.HTTPError as exc:
            raise X402PaymentError(f"x402 facilitator {operation} request failed: {exc}") from exc
        data = response.json() if response.content else {}
        if response.status_code >= 400:
            raise X402PaymentError(f"x402 facilitator {operation} rejected payment: {data}")
        return data

    @staticmethod
    def assert_valid_verification(result: dict) -> None:
        if result.get("isValid") is not True:
            raise X402PaymentError(result.get("invalidReason") or "x402 payment verification failed")

    @staticmethod
    def settlement_transaction_id(result: dict) -> str:
        if result.get("success") is not True:
            raise X402PaymentError(result.get("errorReason") or "x402 payment settlement failed")
        transaction_id = result.get("transaction") or result.get("txId") or result.get("transactionId")
        if not transaction_id:
            raise X402PaymentError("x402 settlement returned no transaction ID")
        return transaction_id


class UnconfiguredX402Service:
    """Protocol boundary for a future real x402 provider; it never reports settlement."""

    def create_payment_requirement(self, payment_id: str, amount: float, currency: str) -> dict:
        return {
            "protocol": "x402",
            "status": "required",
            "payment_id": payment_id,
            "amount": amount,
            "currency": currency,
            "available": False,
        }

    def authorize_payment(self, payment_requirement: dict, proof: dict) -> str:
        del payment_requirement, proof
        raise X402ServiceUnavailable("No x402 provider is configured")
