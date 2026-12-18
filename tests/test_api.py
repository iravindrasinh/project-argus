"""Exercise the real routes and scoring pipeline with a disposable SQLite database."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    with patch.dict("os.environ", {"DATABASE_URL": "sqlite://"}):
        from backend import storage
        from backend.main import app

    # Prevent a preloaded module or local .env from pointing tests at a working database.
    assert str(storage.engine.url) == "sqlite://"
    with TestClient(app) as session:
        yield session
    storage.engine.dispose()


def upload(client, csv):
    response = client.post("/api/import", files={"file": ("ledger.csv", csv, "text/csv")})
    response.raise_for_status()
    return response.json()


def test_demo_analysis_and_network(client):
    model = client.get("/api/model").json()
    assert model["train_count"] > 0 and model["test_count"] > 0
    assert set(model["metrics"]) == {"baseline", "xgboost"}
    transactions = client.get("/api/transactions?dataset=demo").json()
    tx = next(row for row in transactions if row["sender"] == "AC-4821" and row["receiver"] == "AC-1094")
    assert 0 <= tx["score"] <= 100
    network = client.get(f"/api/transactions/{tx['id']}/network").json()
    assert any(tx["id"] in edge["ids"] and edge["count"] > 1 for edge in network["edges"])
    assert network["paths"]
    assert client.get("/api/transactions/missing/network").status_code == 404


def test_import_retry_keeps_good_payments_once(client):
    csv = (
        "id,timestamp,sender,receiver,amount,channel\n"
        "P1,2026-01-05T09:00:00Z,A,B,250.50,UPI\n"
        "P2,2026-01-05T09:05:00Z,A,C,,UPI\n"
        "P3,2026-01-05T09:15:00Z,B,A,400,NEFT\n"
    )
    first = upload(client, csv)
    assert first["imported"] == 2
    assert first["errors"][0]["row"] == 3
    retry = upload(client, csv)
    assert retry["imported"] == 0 and retry["duplicates"] == 2
    imported = client.get("/api/transactions?dataset=imported").json()
    assert sorted(tx["id"] for tx in imported) == ["P1", "P3"]
    assert all(0 <= tx["score"] <= 100 for tx in imported)


def test_case_evidence_is_scoped_to_its_dataset(client):
    upload(client, (
        "id,timestamp,sender,receiver,amount,channel\n"
        "E1,2026-01-05T09:00:00Z,A,B,250.50,UPI\n"
        "E2,2026-01-05T09:05:00Z,B,A,100,UPI\n"
    ))
    demo_id = client.get("/api/transactions?dataset=demo").json()[0]["id"]
    response = client.post("/api/cases", json={"title": "Check return payments", "transaction_id": "E1"})
    response.raise_for_status()
    case = response.json()
    path = f"/api/cases/{case['id']}"
    assert case["status"] == "Open" and case["transaction_ids"] == ["E1"]
    assert client.patch(path, json={"transaction_id": "missing"}).status_code == 404
    assert client.patch(path, json={"transaction_id": demo_id}).status_code in {400, 409, 422}

    note = "Compare the two amounts."
    change = client.patch(path, json={"transaction_id": "E2", "note": note, "status": "In review"})
    change.raise_for_status()
    saved = client.get("/api/cases?dataset=imported").json()
    assert len(saved) == 1 and saved[0]["status"] == "In review"
    assert saved[0]["transaction_ids"] == ["E1", "E2"]
    assert all(item["id"] != case["id"] for item in client.get("/api/cases?dataset=demo").json())

    response = client.post(f"{path}/report", json={"use_llm": False})
    response.raise_for_status()
    report = response.json()
    assert report["mode"] == "template" and note in report["text"]
    evidence = report["evidence"]["transactions"]
    assert {tx["id"] for tx in evidence} == {"E1", "E2"}
    assert all(tx["explanations"] and tx["paths"] for tx in evidence)
