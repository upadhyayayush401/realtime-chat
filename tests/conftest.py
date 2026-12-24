import os

# Must be set BEFORE the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-hs256-signing"
os.environ["RATE_LIMIT_MESSAGES"] = "5"
os.environ["RATE_LIMIT_WINDOW_SECONDS"] = "30"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.manager import manager  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_state():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    manager.rooms.clear()
    yield
    manager.rooms.clear()


@pytest.fixture
def client():
    # `with` keeps one event loop alive so several websockets can share it
    with TestClient(app) as c:
        yield c


def register(client, username="alice", password="password123"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def alice(client):
    return register(client, "alice")


@pytest.fixture
def bob(client):
    return register(client, "bob")


@pytest.fixture
def room(client, alice):
    r = client.post("/api/rooms", json={"name": "general"}, headers=auth(alice))
    assert r.status_code == 201
    return r.json()
