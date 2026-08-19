import hmac
import hashlib
import re
import time

MAX_TIMESTAMP_SKEW_SECONDS = 5 * 60

_HEADER_RE = re.compile(r"^t=(\d+),v1=([0-9a-f]{64})$")


class InvalidSignature(Exception):
    pass


def verify_signature(secret: str, body: bytes, signature_header: str) -> None:
    """Verifies X-Ewity-Signature: 't=<unix ts>,v1=<hex hmac_sha256(secret, "{t}.{raw_body}")>'
    (confirmed against Ewity's Webhooks-for-Apps docs). Raises InvalidSignature
    on any mismatch or stale timestamp (>5 min skew, replay protection).
    """
    match = _HEADER_RE.match(signature_header or "")
    if not match:
        raise InvalidSignature("malformed signature header")

    timestamp_str, provided_sig = match.groups()

    if abs(time.time() - int(timestamp_str)) > MAX_TIMESTAMP_SKEW_SECONDS:
        raise InvalidSignature("timestamp outside allowed skew")

    signed_payload = timestamp_str.encode() + b"." + body
    expected_sig = hmac.new(secret.encode(), signed_payload, hashlib.sha256).hexdigest()

    if not hmac.compare_digest(expected_sig, provided_sig):
        raise InvalidSignature("signature mismatch")
