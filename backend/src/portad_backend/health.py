import httpx

from portad_backend.config.settings import settings
from portad_backend.security.firebase import get_firebase_app


class ReadinessError(RuntimeError):
    """Raised when an external dependency is not ready."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def check_firebase_configuration() -> None:
    """Check that Firebase Admin can initialize with configured credentials."""
    try:
        get_firebase_app()
    except Exception as exc:
        raise ReadinessError(
            "FIREBASE_UNAVAILABLE",
            "Firebase authentication service is unavailable",
        ) from exc


def check_core_api() -> None:
    """Check that the PortaD Core API health endpoint is reachable."""
    url = f"{settings.core_api_url.rstrip('/')}/healthz"
    try:
        response = httpx.get(url, timeout=5.0)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or payload.get("status") != "ok":
            raise ValueError("Unexpected Core API health response")
    except (httpx.HTTPError, TypeError, ValueError) as exc:
        raise ReadinessError(
            "CORE_API_UNAVAILABLE",
            "PortaD Core API is unavailable",
        ) from exc
