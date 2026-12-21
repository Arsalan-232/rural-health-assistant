import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(str(tmp_path / "test.sqlite3"))
    app.config.update(TESTING=True)
    with app.test_client() as client:
        yield client


def test_home_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"facility-map" in response.data


def test_config_has_supported_languages(client):
    response = client.get("/api/config")
    assert response.status_code == 200
    assert set(response.json["langs"]) == {"en", "hi", "ta", "te"}


def test_triage_rejects_empty_symptoms(client):
    response = client.post("/api/triage", json={"symptoms": [], "lang": "en"})
    assert response.status_code == 400


def test_triage_escalates_red_flag(client):
    response = client.post("/api/triage", json={"symptoms": ["breathless"], "lang": "en"})
    assert response.status_code == 200
    assert response.json["level"] == "emergency"


def test_gemini_endpoint_never_calls_model_for_emergency(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    response = client.post("/api/gemini-suggestion", json={
        "symptoms": ["breathless"], "age": "adult", "days": 1, "lang": "en"
    })
    assert response.status_code == 409


def test_gemini_endpoint_requires_server_api_key_for_non_emergency(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    response = client.post("/api/gemini-suggestion", json={
        "symptoms": ["fever"], "age": "adult", "days": 1, "lang": "en"
    })
    assert response.status_code == 503


@pytest.mark.parametrize("query", ["", "ab", "x" * 161])
def test_geocode_rejects_invalid_query_without_network(client, query):
    response = client.get("/api/geocode", query_string={"q": query})
    assert response.status_code == 400


@pytest.mark.parametrize("coords", ["nan,0", "0,inf", "91,0", "0,181"])
def test_facilities_rejects_invalid_coordinates_without_network(client, coords):
    lat, lon = coords.split(",")
    response = client.get("/api/facilities", query_string={"lat": lat, "lon": lon})
    assert response.status_code == 400


def test_appointments_requires_valid_patient_details(client):
    response = client.post("/api/appointments", json={"name": "A", "phone": "123", "village": "X", "reason": "ok"})
    assert response.status_code == 400


def test_admin_appointments_requires_token(client, monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    response = client.get("/api/appointments")
    assert response.status_code == 403
