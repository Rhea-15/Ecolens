from fastapi.testclient import TestClient
from app.db import init_db
from app.main import app

init_db()
client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_rejects_wrong_mime():
    r = client.post("/api/scan", files={"file": ("x.txt", b"hi", "text/plain")})
    assert r.status_code == 415


def test_facilities_endpoint():
    r = client.post("/api/facilities/search", json={"location": "Andheri", "category": "All items"})
    assert r.status_code == 200
    assert len(r.json()["results"]) >= 1


def test_impact_persistence_and_reset():
    client.delete("/api/impact")
    created = client.post(
        "/api/impact/log",
        json={"item": "Old Phone", "action": "Recycled", "date": "Dec 16", "status": "Confirmed"},
    )
    assert created.status_code == 200
    assert created.json()["entry"]["item"] == "Old Phone"

    listed = client.get("/api/impact")
    assert listed.status_code == 200
    assert any(a["item"] == "Old Phone" for a in listed.json()["activities"])

    cleared = client.delete("/api/impact")
    assert cleared.status_code == 200
    assert client.get("/api/impact").json()["activities"] == []


def test_list_scans_endpoint():
    r = client.get("/api/scans")
    assert r.status_code == 200
    assert "scans" in r.json()