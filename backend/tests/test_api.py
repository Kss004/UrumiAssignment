import os
# Set test mode before importing main to ensure startup logic behaves correctly
os.environ["TEST_MODE"] = "true"

from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool
import pytest
from unittest.mock import MagicMock
from main import app, get_session
import main

# Mock the global k8s_service to avoid real subprocess calls
main.k8s_service = MagicMock()
main.k8s_service.check_status.return_value = "Provisioning"

# In-memory DB for testing
@pytest.fixture(name="session")
def session_fixture():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session

@pytest.fixture(name="client")
def client_fixture(session: Session):
    def get_session_override():
        return session

    app.dependency_overrides[get_session] = get_session_override
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()

def test_create_store(client):
    response = client.post(
        "/stores",
        json={"name": "test-store", "type": "medusa"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "test-store"
    assert data["status"] == "Provisioning"
    assert len(data["id"]) == 8

def test_list_stores(client):
    client.post("/stores", json={"name": "store-1", "type": "medusa"})
    client.post("/stores", json={"name": "store-2", "type": "medusa"})

    response = client.get("/stores")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2

def test_idempotency(client):
    client.post("/stores", json={"name": "unique-store", "type": "medusa"})
    response = client.post("/stores", json={"name": "unique-store", "type": "medusa"})

    # Should return 200 (OK) returning existing store
    assert response.status_code == 200

    # Check that we still only have 1 store
    list_response = client.get("/stores")
    assert len(list_response.json()) == 1

def test_cors_headers(client):
    response = client.options(
        "/stores",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}
    )
    assert "access-control-allow-origin" in response.headers

def test_delete_store(client):
    # Create a store first
    create_response = client.post("/stores", json={"name": "delete-me", "type": "medusa"})
    store_id = create_response.json()["id"]

    # Delete it
    response = client.delete(f"/stores/{store_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "Deletion started"

def test_delete_nonexistent_store(client):
    response = client.delete("/stores/nonexistent")
    assert response.status_code == 404
