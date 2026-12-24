"""Keeps track of who is connected to which room and sends them messages.

State lives in this process's memory, so it only works with ONE server process.
To scale to several processes you would publish messages through Redis pub/sub
(or similar) so every process can forward them to its own sockets.
"""
import logging

log = logging.getLogger("chat")


class ConnectionManager:
    def __init__(self) -> None:
        # room_id -> {websocket: username}
        self.rooms: dict[int, dict] = {}

    def connect(self, room_id: int, ws, username: str) -> bool:
        """Register an accepted socket. True if it's the user's first connection in the room."""
        room = self.rooms.setdefault(room_id, {})
        first = username not in room.values()
        room[ws] = username
        return first

    def disconnect(self, room_id: int, ws) -> bool:
        """Remove a socket. True if it was the user's last connection in the room."""
        room = self.rooms.get(room_id)
        if not room or ws not in room:
            return False
        username = room.pop(ws)
        last = username not in room.values()
        if not room:
            del self.rooms[room_id]
        return last

    def online(self, room_id: int) -> list[str]:
        return sorted(set(self.rooms.get(room_id, {}).values()))

    def online_count(self, room_id: int) -> int:
        return len(self.online(room_id))

    async def broadcast(self, room_id: int, payload: dict) -> None:
        dead = []
        for ws in list(self.rooms.get(room_id, {})):
            try:
                await ws.send_json(payload)
            except Exception:  # socket closed or broken: drop it
                dead.append(ws)
        for ws in dead:
            self.disconnect(room_id, ws)


manager = ConnectionManager()
