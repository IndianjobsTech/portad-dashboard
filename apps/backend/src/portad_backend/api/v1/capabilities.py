from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, status

from portad_backend.config.settings import settings

router = APIRouter()


def _validate_providers(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        raise TypeError("Capabilities response must be an object")

    providers = payload.get("providers")
    if not isinstance(providers, list):
        raise TypeError("Capabilities response must include a providers list")

    if not all(
        isinstance(provider, dict) and isinstance(provider.get("name"), str)
        for provider in providers
    ):
        raise ValueError("Capabilities response contains invalid providers")

    return sorted(providers, key=lambda provider: provider["name"])


@router.get("/capabilities")
def get_capabilities() -> dict[str, list[dict[str, Any]]]:
    """Return provider metadata from the authoritative Core API."""

    url = f"{settings.core_api_url.rstrip('/')}/api/v1/capabilities"

    try:
        response = httpx.get(url, timeout=5.0)
        response.raise_for_status()
        providers = _validate_providers(response.json())
    except httpx.HTTPError, TypeError, ValueError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Core capabilities service is unavailable",
        ) from None

    return {"providers": providers}
