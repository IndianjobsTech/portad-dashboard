import httpx
import pytest
from fastapi.testclient import TestClient

from portad_backend.api.v1 import capabilities
from portad_backend.main import app

client = TestClient(app)

PROVIDERS = [
    {
        "name": "asana",
        "direction": "source",
        "status": "planned",
        "milestone": "v0.4",
    },
    {
        "name": "huly",
        "direction": "target",
        "status": "implemented",
        "milestone": "M6",
    },
    {
        "name": "notion",
        "direction": "source",
        "status": "implemented",
        "milestone": "M3",
    },
]


class FakeResponse:
    def __init__(self, payload, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("GET", "https://core.example/api/v1/capabilities")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError(
                "Core request failed",
                request=request,
                response=response,
            )

    def json(self):
        return self._payload


def test_capabilities_returns_sorted_core_providers(monkeypatch):
    monkeypatch.setattr(
        capabilities.httpx,
        "get",
        lambda *args, **kwargs: FakeResponse({"providers": list(reversed(PROVIDERS))}),
    )

    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    assert response.json() == {"providers": PROVIDERS}


def test_capabilities_includes_builtin_providers(monkeypatch):
    monkeypatch.setattr(
        capabilities.httpx,
        "get",
        lambda *args, **kwargs: FakeResponse({"providers": PROVIDERS}),
    )

    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    providers = {
        provider["name"]: provider for provider in response.json()["providers"]
    }
    assert providers["notion"]["direction"] == "source"
    assert providers["huly"]["direction"] == "target"


def test_capabilities_includes_planned_providers(monkeypatch):
    monkeypatch.setattr(
        capabilities.httpx,
        "get",
        lambda *args, **kwargs: FakeResponse({"providers": PROVIDERS}),
    )

    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    providers = {
        provider["name"]: provider for provider in response.json()["providers"]
    }
    assert providers["asana"]["status"] == "planned"


@pytest.mark.parametrize(
    "payload",
    [None, {}, {"providers": "bad"}, {"providers": [{"name": 123}]}],
)
def test_capabilities_rejects_malformed_payload(monkeypatch, payload):
    monkeypatch.setattr(
        capabilities.httpx,
        "get",
        lambda *args, **kwargs: FakeResponse(payload),
    )

    response = client.get("/api/v1/capabilities")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_capabilities_returns_503_when_core_is_unavailable(monkeypatch):
    def fail(*args, **kwargs):
        request = httpx.Request("GET", "https://core.example/api/v1/capabilities")
        raise httpx.ConnectError("Core is down", request=request)

    monkeypatch.setattr(capabilities.httpx, "get", fail)

    response = client.get("/api/v1/capabilities")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
