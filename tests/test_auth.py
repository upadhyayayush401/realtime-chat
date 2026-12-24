from app.security import create_access_token, decode_access_token, hash_password, verify_password
from tests.conftest import auth, register


def test_register_and_login(client):
    token = register(client, "Alice_1")  # stored lowercase
    me = client.get("/api/auth/me", headers=auth(token))
    assert me.status_code == 200 and me.json()["username"] == "alice_1"
    r = client.post("/api/auth/login", json={"username": "ALICE_1", "password": "password123"})
    assert r.status_code == 200 and r.json()["access_token"]


def test_duplicate_username(client):
    register(client, "alice")
    r = client.post("/api/auth/register", json={"username": "ALICE", "password": "password123"})
    assert r.status_code == 409


def test_wrong_password_and_unknown_user(client):
    register(client, "alice")
    assert client.post("/api/auth/login", json={"username": "alice", "password": "nope-nope"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "ghost", "password": "password123"}).status_code == 401


def test_validation(client):
    bad = [
        {"username": "ab", "password": "password123"},
        {"username": "bad name!", "password": "password123"},
        {"username": "alice", "password": "short"},
        {"username": "alice", "password": "x" * 73},
        {"username": "alice", "password": "é" * 40},  # 80 bytes > 72
    ]
    for body in bad:
        assert client.post("/api/auth/register", json=body).status_code == 422, body


def test_me_requires_valid_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers=auth("garbage")).status_code == 401


def test_password_hash_roundtrip():
    h = hash_password("password123")
    assert h != "password123" and verify_password("password123", h)
    assert not verify_password("other-pass", h)
    assert not verify_password("x", "not-a-bcrypt-hash")


def test_token_roundtrip_and_tamper():
    t = create_access_token(7)
    assert decode_access_token(t) == 7
    assert decode_access_token(t + "x") is None
    assert decode_access_token("") is None
