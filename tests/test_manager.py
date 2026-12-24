import asyncio

from app.manager import ConnectionManager
from app.ratelimit import SlidingWindow


class FakeSocket:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    async def send_json(self, payload):
        if self.fail:
            raise RuntimeError("closed")
        self.sent.append(payload)


def test_first_and_last_connection_flags():
    m = ConnectionManager()
    a1, a2, b = FakeSocket(), FakeSocket(), FakeSocket()
    assert m.connect(1, a1, "alice") is True
    assert m.connect(1, a2, "alice") is False      # second tab
    assert m.connect(1, b, "bob") is True
    assert m.online(1) == ["alice", "bob"] and m.online_count(1) == 2
    assert m.disconnect(1, a1) is False            # alice still has a2
    assert m.disconnect(1, a2) is True
    assert m.online(1) == ["bob"]
    assert m.disconnect(1, b) is True
    assert 1 not in m.rooms                         # empty rooms are cleaned up


def test_disconnect_unknown_is_safe():
    m = ConnectionManager()
    assert m.disconnect(5, FakeSocket()) is False


def test_broadcast_drops_dead_sockets():
    m = ConnectionManager()
    good, dead = FakeSocket(), FakeSocket(fail=True)
    m.connect(1, good, "alice")
    m.connect(1, dead, "bob")
    asyncio.run(m.broadcast(1, {"x": 1}))
    assert good.sent == [{"x": 1}]
    assert m.online(1) == ["alice"]


def test_sliding_window():
    w = SlidingWindow(2, 60)
    assert w.allow() and w.allow()
    assert not w.allow()
    w2 = SlidingWindow(1, 0.0)  # zero-length window: always expires
    assert w2.allow() and w2.allow()
