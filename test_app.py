import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
import data
from app import create_app
from triage import triage, nearest, haversine_km


@pytest.fixture
def client(tmp_path):
    app = create_app(str(tmp_path / "t.db"))
    return app.test_client()


def test_red_flag_is_emergency():
    for s in data.SYMPTOMS:
        if s["red"]:
            assert triage([s["id"], "cough"])["level"] == "emergency"


def test_cold_is_self_care_then_clinic_after_3_days():
    syms = ["runny_nose", "sore_throat"]
    assert triage(syms, days=1)["level"] == "self_care"
    assert triage(syms, days=5)["level"] == "clinic"


def test_malaria_pattern_urgent():
    r = triage(["fever", "chills", "headache", "body_ache"])
    assert r["condition"] == "mosquito_borne" and r["level"] == "urgent"


def test_infant_with_fever_urgent_and_pregnancy_bumps():
    assert triage(["fever"], age="infant")["level"] == "urgent"
    assert triage(["runny_nose", "sore_throat"], pregnant=True)["level"] == "clinic"


def test_low_score_is_generic():
    r = triage(["stomach_pain"])
    assert r["condition"] is None and r["level"] == "clinic"


@pytest.mark.parametrize("bad", [[], None, ["nope"], "fever"])
def test_bad_symptoms(bad):
    with pytest.raises(ValueError):
        triage(bad)


def test_every_string_translated_in_all_languages():
    langs = set(data.LANGS)
    for k, v in data.UI.items(): assert set(v) == langs, k
    for s in data.SYMPTOMS: assert set(s["t"]) == langs, s["id"]
    for c in data.CONDITIONS + [data.GENERIC]:
        assert set(c["name"]) == langs and set(c["advice"]) == langs, c.get("id")
    for p in data.PHRASES: assert set(p) == langs
    for g in data.FIRST_AID:
        assert set(g["title"]) == langs and set(g["steps"]) == langs
        assert len({len(g["steps"][l]) for l in langs}) == 1
    for n in data.EMERGENCY_NUMBERS: assert set(n["label"]) == langs
    for k in data.KIND_LABEL.values(): assert set(k) == langs
    assert set(data.EMERGENCY_ADVICE) == langs


def test_triage_api_each_language(client):
    for lang in data.LANGS:
        r = client.post("/api/triage", json={"symptoms": ["chest_pain"], "lang": lang})
        assert r.status_code == 200
        assert r.json["level"] == "emergency" and r.json["advice"] == data.EMERGENCY_ADVICE[lang]


def test_triage_api_validation(client):
    assert client.post("/api/triage", json={"symptoms": ["x"]}).status_code == 400
    assert client.post("/api/triage", json={"symptoms": ["fever"], "lang": "xx"}).status_code == 400
    assert client.post("/api/triage", json={"symptoms": ["fever"], "days": "abc"}).status_code == 400


def test_nearest_sorted_and_haversine():
    rows = nearest(11.020, 78.010)
    assert rows[0]["id"] == "f1"
    assert [r["km"] for r in rows] == sorted(r["km"] for r in rows)
    assert haversine_km(0, 0, 0, 0) == 0


def test_facilities_api(client):
    assert client.get("/api/facilities?lat=11&lon=78&lang=ta").json["facilities"]
    assert client.get("/api/facilities?lat=abc&lon=78").status_code == 400
    assert client.get("/api/facilities?lat=99&lon=78").status_code == 400


GOOD = {"name": "Ravi Kumar", "phone": "98765 43210", "village": "v1", "reason": "Fever for two days", "slot": "morning", "lang": "te"}


def test_booking_flow_and_admin_protection(client, monkeypatch):
    r = client.post("/api/appointments", json=GOOD)
    assert r.status_code == 201 and r.json["ref"].startswith("GS-")
    assert client.get("/api/appointments").status_code == 403
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret")
    assert client.get("/api/appointments", headers={"X-Admin-Token": "bad"}).status_code == 403
    rows = client.get("/api/appointments", headers={"X-Admin-Token": "s3cret"}).json
    assert rows[0]["phone"] == "9876543210"


@pytest.mark.parametrize("field,value", [("phone", "12345"), ("name", ""), ("village", "zz"), ("reason", ""), ("slot", "night"), ("lang", "fr")])
def test_booking_validation(client, field, value):
    r = client.post("/api/appointments", json={**GOOD, field: value})
    assert r.status_code == 400 and field in r.json["errors"]


def test_index_and_config(client):
    assert client.get("/").status_code == 200
    cfg = client.get("/api/config").json
    assert set(cfg["langs"]) == {"en", "hi", "ta", "te"}
