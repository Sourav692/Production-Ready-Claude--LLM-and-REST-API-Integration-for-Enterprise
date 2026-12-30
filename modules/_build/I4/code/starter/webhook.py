"""Sign a webhook, and check the signature of one. Both sides use the same rules: https://www.standardwebhooks.com

The signature covers the event ID, the time of this delivery and the raw body."""
import base64
import hashlib
import hmac
import re
import secrets
import time
from collections.abc import Mapping

TOLERANCE = 300  # seconds between the clock of the sender and ours


def new_secret() -> str:
    return "whsec_" + base64.b64encode(secrets.token_bytes(32)).decode()


# [sign]
def signature(secret: str, event_id: str, timestamp: str, body: bytes) -> str:
    key = base64.b64decode(secret.removeprefix("whsec_"))
    signed = f"{event_id}.{timestamp}.".encode() + body
    return "v1," + base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()


def signed_headers(secret: str, event_id: str, body: bytes, now: float | None = None) -> dict[str, str]:
    """Make them again for every delivery, because the time is part of them. The event ID stays the same."""
    timestamp = str(int(time.time() if now is None else now))
    return {"webhook-id": event_id, "webhook-timestamp": timestamp,
            "webhook-signature": signature(secret, event_id, timestamp, body), "content-type": "application/json"}
# [/sign]


# [verify]
def verify(secret: str, headers: Mapping[str, str], body: bytes, now: float | None = None) -> bool:
    """body is what came over the network, before anybody has parsed it."""
    # TODO step 2: read webhook-id, webhook-timestamp and webhook-signature. A missing header means False.
    # The ID may hold letters, digits, _ and -, at most 100. The timestamp is 1 to 12 digits, 0 to 9.
    # Refuse a time that is more than TOLERANCE seconds away, before or after. Then compare the expected signature
    # with every one in the header (they are separated by spaces), using hmac.compare_digest on bytes.
    return True
# [/verify]
