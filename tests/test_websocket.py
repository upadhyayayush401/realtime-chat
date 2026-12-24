import pytest
from starlette.websockets import WebSocketDisconnect

from tests.conftest import auth, register


def url(room_id, token):
    return f"/ws/rooms/{room_id}?token={token}"


def send(ws, text):
    ws.send_json({"type": "message", "content": text})


def test_invalid_token_closes_1008(client, room):
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(url(room["id"], "bad")) as ws:
            ws.receive_json()
    assert exc.value.code == 1008


def test_unknown_room_closes_4404(client, alice):
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(url(999, alice)) as ws:
            ws.receive_json()
    assert exc.value.code == 4404


def test_join_message_leave(client, alice, bob, room):
    rid = room["id"]
    with client.websocket_connect(url(rid, alice)) as wa:
        first = wa.receive_json()
        assert first == {"type": "presence", "event": "join", "user": "alice", "online": ["alice"]}

        with client.websocket_connect(url(rid, bob)) as wb:
            assert wa.receive_json()["user"] == "bob"      # alice sees bob join
            assert wb.receive_json()["online"] == ["alice", "bob"]

            send(wb, "hello alice")
            for ws in (wa, wb):                              # both get the message
                m = ws.receive_json()
                assert m["type"] == "message" and m["user"] == "bob"
                assert m["content"] == "hello alice" and m["id"] > 0

            # Online list over REST matches
            assert client.get(f"/api/rooms/{rid}/online", headers=auth(alice)).json() == ["alice", "bob"]

        leave = wa.receive_json()                            # bob closed
        assert leave["event"] == "leave" and leave["user"] == "bob" and leave["online"] == ["alice"]

    # message was saved: visible in history
    hist = client.get(f"/api/rooms/{rid}/messages", headers=auth(alice)).json()
    assert [m["content"] for m in hist] == ["hello alice"]


def test_rooms_are_isolated(client, alice, bob, room):
    other = client.post("/api/rooms", json={"name": "random"}, headers=auth(alice)).json()
    with client.websocket_connect(url(room["id"], alice)) as wa, \
         client.websocket_connect(url(other["id"], bob)) as wb:
        wa.receive_json(); wb.receive_json()
        send(wa, "only in general")
        assert wa.receive_json()["content"] == "only in general"
        send(wb, "only in random")
        assert wb.receive_json()["content"] == "only in random"  # not "only in general"


def test_second_tab_does_not_duplicate_join_or_leave(client, alice, bob, room):
    rid = room["id"]
    with client.websocket_connect(url(rid, bob)) as wb:
        wb.receive_json()                                    # bob's own join
        with client.websocket_connect(url(rid, alice)) as a1:
            assert wb.receive_json()["event"] == "join"
            a1.receive_json()
            with client.websocket_connect(url(rid, alice)) as a2:
                assert a2.receive_json()["event"] == "snapshot"   # only this tab is told
            # a2 closed, alice still has a1 -> no leave broadcast, next event is a message
            send(wb, "ping")
            assert wb.receive_json()["type"] == "message"
        assert wb.receive_json()["event"] == "leave"          # now alice is really gone


@pytest.mark.parametrize(
    "frame, expected",
    [
        ("not json", "valid JSON"),
        ('{"type": "nope"}', "expected"),
        ('[1, 2]', "expected"),
        ('{"type": "message", "content": "   "}', "empty"),
        ('{"type": "message", "content": 5}', "empty"),
        ('{"type": "message", "content": "' + "x" * 2001 + '"}', "too long"),
    ],
)
def test_bad_frames_get_error_and_connection_stays_open(client, alice, room, frame, expected):
    with client.websocket_connect(url(room["id"], alice)) as ws:
        ws.receive_json()
        ws.send_text(frame)
        err = ws.receive_json()
        assert err["type"] == "error" and expected in err["detail"]
        send(ws, "still works")                               # connection survived
        assert ws.receive_json()["content"] == "still works"


def test_binary_frame_is_rejected_not_fatal(client, alice, room):
    with client.websocket_connect(url(room["id"], alice)) as ws:
        ws.receive_json()
        ws.send_bytes(b"\x00\x01")
        assert ws.receive_json()["type"] == "error"


def test_rate_limit(client, alice, room):
    with client.websocket_connect(url(room["id"], alice)) as ws:
        ws.receive_json()
        for i in range(5):
            send(ws, f"m{i}")
            assert ws.receive_json()["type"] == "message"
        send(ws, "one too many")
        err = ws.receive_json()
        assert err["type"] == "error" and "too fast" in err["detail"]
