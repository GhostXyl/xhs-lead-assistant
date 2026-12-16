import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime

from ..config import get_settings
from ..time import utcnow
from .schemas import NormalizedEvent, SendMessageCommand, SendResult


class MockChannelAdapter:
    def __init__(self):
        self.settings = get_settings()
        self.sent_messages: list[dict] = []
        self._results_by_idempotency_key: dict[str, SendResult] = {}

    def verify_webhook(self, headers: dict[str, str], body: bytes) -> bool:
        timestamp = headers.get("x-mock-timestamp")
        signature = headers.get("x-mock-signature")
        if not timestamp or not signature:
            return False
        try:
            timestamp_seconds = int(timestamp)
        except ValueError:
            return False
        now = int(utcnow().timestamp())
        if abs(now - timestamp_seconds) > self.settings.webhook_tolerance_seconds:
            return False
        signed_payload = timestamp.encode() + b"." + body
        expected = "sha256=" + hmac.new(
            self.settings.mock_webhook_secret.encode(), signed_payload, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def parse_event(self, body: bytes) -> NormalizedEvent:
        return NormalizedEvent.model_validate(json.loads(body))

    def send_message(self, account_external_ref: str, command: SendMessageCommand, idempotency_key: str) -> SendResult:
        if idempotency_key in self._results_by_idempotency_key:
            return self._results_by_idempotency_key[idempotency_key]
        result = SendResult(provider_message_id="mock-msg-" + uuid.uuid4().hex[:12])
        self.sent_messages.append({
            "account_ref": account_external_ref,
            "command": command.model_dump(),
            "idempotency_key": idempotency_key,
            "provider_message_id": result.provider_message_id,
        })
        self._results_by_idempotency_key[idempotency_key] = result
        return result


def sign_mock_payload(body: bytes, timestamp: int | None = None, secret: str = "local-mock-secret") -> dict[str, str]:
    timestamp = timestamp or int(datetime.now(UTC).timestamp())
    signature = hmac.new(secret.encode(), str(timestamp).encode() + b"." + body, hashlib.sha256).hexdigest()
    return {"X-Mock-Timestamp": str(timestamp), "X-Mock-Signature": f"sha256={signature}"}
