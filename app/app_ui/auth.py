import jwt
from fastapi import HTTPException

from app.config import settings


def decode_context(token: str) -> dict:
    """Decodes + verifies X-Ewity-Context (Section 9.3). Signed HS256 with
    the same EWITY_SIGNING_SECRET used for webhook signatures. Carries
    `company`, `install` (store_id/external_account_id), and the acting
    POS user — this is Notico's only identity/auth source, no separate
    merchant login system.
    """
    if not token:
        raise HTTPException(status_code=401, detail="missing X-Ewity-Context")

    try:
        return jwt.decode(token, settings.ewity_signing_secret, algorithms=["HS256"])
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f"invalid X-Ewity-Context: {e}")
