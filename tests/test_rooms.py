from app.crud import add_message
from app.database import SessionLocal
from tests.conftest import auth


def test_rooms_need_login(client):
    assert client.get("/api/rooms").status_code == 401
    assert client.post("/api/rooms", json={"name": "x1"}).status_code == 401


def test_create_and_list_rooms(client, alice, room):
    r = client.get("/api/rooms", headers=auth(alice))
    assert [x["name"] for x in r.json()] == ["general"]
    assert r.json()[0]["online"] == 0


def test_duplicate_room_is_case_insensitive(client, alice, room):
    r = client.post("/api/rooms", json={"name": "GENERAL"}, headers=auth(alice))
    assert r.status_code == 409


def test_room_name_validation(client, alice):
    assert client.post("/api/rooms", json={"name": "a"}, headers=auth(alice)).status_code == 422
    assert client.post("/api/rooms", json={"name": "x" * 51}, headers=auth(alice)).status_code == 422


def _seed(room_id, n):
    with SessionLocal() as db:
        for i in range(1, n + 1):
            add_message(db, room_id, 1, f"msg {i}")


def test_pagination(client, alice, room):
    _seed(room["id"], 10)
    h = auth(alice)
    url = f"/api/rooms/{room['id']}/messages"

    latest = client.get(url, params={"limit": 4}, headers=h).json()
    assert [m["content"] for m in latest] == ["msg 7", "msg 8", "msg 9", "msg 10"]  # oldest first

    older = client.get(url, params={"limit": 4, "before_id": latest[0]["id"]}, headers=h).json()
    assert [m["content"] for m in older] == ["msg 3", "msg 4", "msg 5", "msg 6"]

    newer = client.get(url, params={"after_id": latest[1]["id"]}, headers=h).json()
    assert [m["content"] for m in newer] == ["msg 9", "msg 10"]

    both = client.get(url, params={"before_id": 5, "after_id": 2}, headers=h)
    assert both.status_code == 422


def test_message_timestamp_is_utc_iso(client, alice, room):
    _seed(room["id"], 1)
    m = client.get(f"/api/rooms/{room['id']}/messages", headers=auth(alice)).json()[0]
    assert m["created_at"].endswith("Z") and m["user"] == "alice"


def test_unknown_room(client, alice):
    assert client.get("/api/rooms/999/messages", headers=auth(alice)).status_code == 404
    assert client.get("/api/rooms/999/online", headers=auth(alice)).status_code == 404
