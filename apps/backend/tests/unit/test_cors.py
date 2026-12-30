from fastapi.testclient import TestClient

from portad_backend.main import app

client = TestClient(app)


def preflight(origin: str, path: str = "/api/v1/capabilities", method: str = "GET"):
    return client.options(
        path,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization",
        },
    )


def test_cors_allows_local_dashboard_origin():
    response = client.options(
        "/api/v1/capabilities",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ("http://localhost:3000")
    assert "authorization" in response.headers["access-control-allow-headers"].lower()


def test_cors_allows_production_dashboard_origin():
    response = client.options(
        "/api/v1/capabilities",
        headers={
            "Origin": "https://portad.vishmuka.in",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == (
        "https://portad.vishmuka.in"
    )


def test_cors_allows_post_for_job_creation():
    response = client.options(
        "/api/v1/jobs",
        headers={
            "Origin": "https://portad.vishmuka.in",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization",
        },
    )

    assert response.status_code == 200
    assert "POST" in response.headers["access-control-allow-methods"]


def test_cors_rejects_unapproved_origin():
    response = client.options(
        "/api/v1/capabilities",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )

    assert "access-control-allow-origin" not in response.headers


def test_cors_allows_local_dev_server_ports():
    for origin in ("http://localhost:3001", "http://127.0.0.1:3000"):
        response = preflight(origin)

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin


def test_cors_allows_vercel_preview_origins():
    allowed = (
        "https://porta-d.vercel.app",
        "https://porta-d-abc123-indianjobstechs-projects.vercel.app",
        "https://porta-d-git-fix-login-indianjobstechs-projects.vercel.app",
    )
    for origin in allowed:
        response = preflight(origin)

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin


def test_cors_rejects_lookalike_origins():
    rejected = (
        "https://porta-d.vercel.app.evil.example",
        "https://porta-d.evil.example",
        "https://evil-porta-d.indianjobstechs-projects.vercel.app",
        "http://localhost:3000.evil.example",
    )
    for origin in rejected:
        response = preflight(origin)

        assert "access-control-allow-origin" not in response.headers, origin
