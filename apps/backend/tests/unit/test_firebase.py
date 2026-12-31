import json

import firebase_admin
import pytest
from firebase_admin import credentials

from portad_backend.config.settings import settings
from portad_backend.security import firebase


def raise_missing_app():
    raise ValueError("default app does not exist")


def test_get_firebase_app_uses_credentials_json(monkeypatch):
    seen = {}

    def fake_certificate(cert):
        seen["certificate"] = cert
        return "fake-credential"

    def fake_initialize_app(credential, options=None):
        seen["credential"] = credential
        seen["options"] = options
        return "fake-app"

    monkeypatch.setattr(firebase_admin, "get_app", raise_missing_app)
    monkeypatch.setattr(credentials, "Certificate", fake_certificate)
    monkeypatch.setattr(firebase_admin, "initialize_app", fake_initialize_app)
    monkeypatch.setattr(settings, "firebase_project_id", "porta-d-37593")
    monkeypatch.setattr(settings, "firebase_credentials_path", None)
    monkeypatch.setattr(
        settings,
        "firebase_credentials_json",
        json.dumps({"type": "service_account", "project_id": "porta-d-37593"}),
    )

    app = firebase.get_firebase_app()

    assert app == "fake-app"
    assert seen["certificate"]["type"] == "service_account"
    assert seen["credential"] == "fake-credential"
    assert seen["options"] == {"projectId": "porta-d-37593"}


def test_get_firebase_app_rejects_invalid_credentials_json(monkeypatch):
    monkeypatch.setattr(firebase_admin, "get_app", raise_missing_app)
    monkeypatch.setattr(settings, "firebase_credentials_path", None)
    monkeypatch.setattr(settings, "firebase_credentials_json", "{invalid")

    with pytest.raises(ValueError, match="credentials JSON is invalid"):
        firebase.get_firebase_app()
