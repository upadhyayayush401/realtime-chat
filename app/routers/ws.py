"""The WebSocket endpoint: /ws/rooms/{room_id}?token=JWT

Messages from the client:   {"type": "message", "content": "hello"}
Messages from the server:
  {"type": "message",  "id", "room_id", "user", "content", "created_at"}
  {"type": "presence", "event": "join" | "leave" | "snapshot", "user", "online": [...]}
  {"type": "error",    "detail": "..."}

Close codes: 1008 = bad/expired token, 4404 = room does not exist.
"""
import json

from fastapi import APIRouter, WebSocket
from starlette.concurrency import run_in_threadpool

from .. import crud
from ..config import settings
from ..database import SessionLocal
from ..manager import manager
from ..models import User
from ..ratelimit import SlidingWindow
from ..schemas import MessageOut
from ..security import decode_access_token

router = APIRouter()


def _lookup(token: str, room_id: int):
    """Blocking DB work: returns (user_id, username, room_exists) or None for a bad token."""
    user_id = decode_access_token(token)
    if user_id is None:
        return None
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None:
            return None
        return user.id, user.username, crud.get_room(db, room_id) is not None


def _save(room_id: int, user_id: int, username: str, content: str) -> dict:
    with SessionLocal() as db:
        msg = crud.add_message(db, room_id, user_id, content)
        return MessageOut(
            id=msg.id,
            room_id=room_id,
            user=username,
            content=msg.content,
            created_at=msg.created_at,
        ).model_dump(mode="json")


@router.websocket("/ws/rooms/{room_id}")
async def chat(websocket: WebSocket, room_id: int, token: str = ""):
    await websocket.accept()

    info = await run_in_threadpool(_lookup, token, room_id)
    if info is None:
        await websocket.close(code=1008, reason="invalid token")
        return
    user_id, username, room_exists = info
    if not room_exists:
        await websocket.close(code=4404, reason="room not found")
        return

    first = manager.connect(room_id, websocket, username)
    online = manager.online(room_id)
    if first:
        await manager.broadcast(
            room_id, {"type": "presence", "event": "join", "user": username, "online": online}
        )
    else:  # another tab of the same user: only tell this tab who is here
        await websocket.send_json(
            {"type": "presence", "event": "snapshot", "user": username, "online": online}
        )

    limiter = SlidingWindow(settings.rate_limit_messages, settings.rate_limit_window_seconds)

    async def error(detail: str) -> None:
        await websocket.send_json({"type": "error", "detail": detail})

    try:
        while True:
            event = await websocket.receive()
            if event["type"] == "websocket.disconnect":
                break
            raw = event.get("text")
            if raw is None:
                await error("only text frames are supported")
                continue
            try:
                data = json.loads(raw)
            except ValueError:
                await error("message must be valid JSON")
                continue
            if not isinstance(data, dict) or data.get("type") != "message":
                await error('expected {"type": "message", "content": "..."}')
                continue
            content = data.get("content")
            if not isinstance(content, str) or not content.strip():
                await error("message cannot be empty")
                continue
            content = content.strip()
            if len(content) > settings.max_message_length:
                await error(f"message too long (max {settings.max_message_length} characters)")
                continue
            if not limiter.allow():
                await error("you are sending messages too fast, slow down")
                continue
            payload = await run_in_threadpool(_save, room_id, user_id, username, content)
            payload["type"] = "message"
            await manager.broadcast(room_id, payload)
    finally:
        if manager.disconnect(room_id, websocket):
            await manager.broadcast(
                room_id,
                {
                    "type": "presence",
                    "event": "leave",
                    "user": username,
                    "online": manager.online(room_id),
                },
            )
