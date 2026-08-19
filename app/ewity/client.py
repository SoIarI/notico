"""Outbound Ewity apps-v1 API client. Every call runs as the app's dedicated
scoped user for a given install (Section: building-apps docs) — Authorization
carries the app's own bearer token, X-Ewity-Store selects which merchant
install the call acts on.
"""

import httpx

from app.config import settings


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=settings.ewity_api_base_url,
        headers={"Authorization": f"Bearer {settings.ewity_app_api_key}"},
        timeout=10.0,
    )


def store_headers(install_store_id: str) -> dict[str, str]:
    return {"X-Ewity-Store": install_store_id}
