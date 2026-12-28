"""Isolated Finance contracts. No linked accounts or provider calls."""
from fastapi.testclient import TestClient


def test_local_ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "fixture.db"))
    monkeypatch.setenv("PLAID_CLIENT_ID", "fixture")
    monkeypatch.setenv("PLAID_SECRET", "fixture")
    monkeypatch.setenv("FINANCE_NOVA_TOKEN", "fixture")
    from app.main import app, get_db, Transaction
    from sqlmodel import Session, SQLModel, create_engine

    engine = create_engine("sqlite:///" + str(tmp_path / "ledger.db"))
    SQLModel.metadata.create_all(engine)

    def isolated():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = isolated
    try:
        client = TestClient(app)
        assert client.post("/api/nova/budget", json={}).status_code == 401
        client.headers["Authorization"] = "Bearer fixture"
        assert client.post("/api/nova/refresh", json={}).status_code == 422
        item = {"name": "Fixture", "amount": 4, "date": "2026-12-21"}
        key = client.post("/api/nova/add", json=item).json()["id"]
        assert client.post("/api/nova/edit", json=dict(item, amount=5, transaction_id=key)).is_success
        assert client.post("/api/nova/transactions", json={}).json()["transactions"][0]["amount"] == 5
        assert client.post("/api/nova/edit", json={"transaction_id": key, "amount": 15}).is_success
        row = client.post("/api/nova/transactions", json={}).json()["transactions"][0]
        assert (row["name"], row["date"], row["amount"]) == ("Fixture", item["date"], 15)
        assert client.post("/api/nova/edit", json={"transaction_id": key}).status_code == 422
        assert client.post("/api/nova/delete", json={"transaction_id": key}).is_success
        with Session(engine) as session:
            session.add(Transaction(id="imported", date=item["date"], source="plaid"))
            session.commit()
        for action in ("edit", "delete"):
            assert client.post("/api/nova/" + action, json=dict(item, transaction_id="imported")).status_code == 409
        assert client.post("/api/nova/investments", json={}).is_success
    finally:
        app.dependency_overrides.pop(get_db)
