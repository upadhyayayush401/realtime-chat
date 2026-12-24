"""Database operations. Routers call these; they hold no HTTP logic."""
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Message, Room, User


class Duplicate(Exception):
    pass


class BadQuery(Exception):
    pass


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def create_user(db: Session, username: str, password_hash: str) -> User:
    user = User(username=username, password_hash=password_hash)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise Duplicate("username already taken")
    return user


def create_room(db: Session, name: str, user_id: int) -> Room:
    exists = db.scalar(select(Room.id).where(func.lower(Room.name) == name.lower()))
    if exists:
        raise Duplicate("a room with this name already exists")
    room = Room(name=name, created_by=user_id)
    db.add(room)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise Duplicate("a room with this name already exists")
    return room


def list_rooms(db: Session) -> list[Room]:
    return list(db.scalars(select(Room).order_by(Room.name)))


def get_room(db: Session, room_id: int) -> Room | None:
    return db.get(Room, room_id)


def add_message(db: Session, room_id: int, user_id: int, content: str) -> Message:
    msg = Message(room_id=room_id, user_id=user_id, content=content)
    db.add(msg)
    db.commit()
    return msg


def list_messages(
    db: Session,
    room_id: int,
    limit: int = 50,
    before_id: int | None = None,
    after_id: int | None = None,
) -> list[tuple[Message, str]]:
    """Messages of a room as (message, username), oldest first.

    before_id: the newest `limit` messages older than that id (for "load older").
    after_id:  messages newer than that id (for catching up after a reconnect).
    """
    if before_id is not None and after_id is not None:
        raise BadQuery("use either before_id or after_id, not both")
    q = (
        select(Message, User.username)
        .join(User, User.id == Message.user_id)
        .where(Message.room_id == room_id)
    )
    if after_id is not None:
        rows = db.execute(q.where(Message.id > after_id).order_by(Message.id).limit(limit)).all()
        return [(m, u) for m, u in rows]
    if before_id is not None:
        q = q.where(Message.id < before_id)
    rows = db.execute(q.order_by(Message.id.desc()).limit(limit)).all()
    return [(m, u) for m, u in reversed(rows)]
