from fastapi.testclient import TestClient
from app.main import app


def _enable_simple_auth(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("AUTH_DISABLED", "false")
    monkeypatch.setenv("SIMPLE_AUTH", "true")
    monkeypatch.setenv("SIMPLE_AUTH_USERNAME", "test")
    monkeypatch.setenv("SIMPLE_AUTH_PASSWORD", "test")
    monkeypatch.setenv("SESSION_SECRET", "unit-test-secret")


def test_anonymous_visitor_is_redirected_to_login(monkeypatch):
    _enable_simple_auth(monkeypatch)
    with TestClient(app, follow_redirects=False) as client:
        response = client.get("/")
        assert response.status_code == 303
        assert response.headers["location"] == "/login?next=/"
        health = client.get("/health")
        assert health.status_code == 200


def test_wrong_credentials_return_401(monkeypatch):
    _enable_simple_auth(monkeypatch)
    with TestClient(app, follow_redirects=False) as client:
        response = client.post("/login", data={"username": "test", "password": "wrong", "next": "/"})
        assert response.status_code == 401
        assert "Invalid username or password" in response.text
        assert "showcase_session" not in response.headers.get("set-cookie", "")


def test_test_test_login_returns_to_main_page(monkeypatch):
    _enable_simple_auth(monkeypatch)
    with TestClient(app, follow_redirects=False) as client:
        response = client.post("/login", data={"username": "test", "password": "test", "next": "/"})
        assert response.status_code == 303
        assert response.headers["location"] == "/"
        assert "showcase_session=" in response.headers.get("set-cookie", "")
        landing = client.get("/")
        assert landing.status_code == 200
        assert "Forecast" in landing.text
        assert "Maya" in landing.text
        assert "Sign out" in landing.text
        simulator = client.get("/healthcare-simulator")
        assert simulator.status_code == 200
        assert "Digital twin" in simulator.text
        assert 'href="/healthcare-simulator#digital-twin"' in simulator.text
        assert 'id="digital-twin"' in simulator.text
        assert "Simulation laboratory" in simulator.text
        assert "Decision intelligence" in simulator.text
        dashboard = client.get("/healthcare-demo")
        assert dashboard.status_code == 200
        assert dashboard.text.index("Capacity planning</a>") < dashboard.text.index("Command centre")
        assert "Demand forecast" in dashboard.text
        assert "Operational signals" in dashboard.text


def test_open_redirect_is_ignored_after_login(monkeypatch):
    _enable_simple_auth(monkeypatch)
    with TestClient(app, follow_redirects=False) as client:
        response = client.post("/login", data={"username": "test", "password": "test", "next": "//evil.example"})
        assert response.status_code == 303
        assert response.headers["location"] == "/"


def test_logout_clears_session(monkeypatch):
    _enable_simple_auth(monkeypatch)
    with TestClient(app, follow_redirects=False) as client:
        client.post("/login", data={"username": "test", "password": "test", "next": "/"})
        response = client.get("/logout")
        assert response.status_code == 303
        assert response.headers["location"] == "/login"
        after = client.get("/")
        assert after.status_code == 303
        assert after.headers["location"] == "/login?next=/"
