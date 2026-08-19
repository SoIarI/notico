import hmac
import hashlib
import time

MAX_TIMESTAMP_SKEW_SECONDS = 5 * 60


class InvalidSignature(Exception):
    pass


def verify_signature(secret: str, body: bytes, signature_header: str) -> None:
    """Constant-time HMAC-SHA256 check. Raises InvalidSignature on any mismatch.

    Assumes signature_header is 'sha256=<hex>' per Ewity's convention
    (Section 9.4) — adjust the parsing here once the real header format
    is confirmed against Ewity's developer docs.
    """
    if not signature_header:
        raise InvalidSignature("missing signature header")

    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    provided = signature_header.removeprefix("sha256=")

    if not hmac.compare_digest(expected, provided):
        raise InvalidSignature("signature mismatch")


def verify_timestamp_fresh(timestamp: int) -> None:
    if abs(time.time() - timestamp) > MAX_TIMESTAMP_SKEW_SECONDS:
        raise InvalidSignature("timestamp outside allowed skew")
