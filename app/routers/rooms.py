"""Rooms, message history and online users."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from .. import crud
from ..database import get_db
from ..deps import get_current_user
from ..manager import manager
from ..models import User
from ..schemas import MessageOut, RoomCreate, RoomOut

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


@router.get("", response_model=list[RoomOut])
def list_rooms(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [
        RoomOut(id=r.id, name=r.name, online=manager.online_count(r.id))
        for r in crud.list_rooms(db)
    ]


@router.post("", response_model=RoomOut, status_code=status.HTTP_201_CREATED)
def create_room(
    data: RoomCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    try:
        room = crud.create_room(db, data.name, user.id)
    except crud.Duplicate as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e))
    return RoomOut(id=room.id, name=room.name, online=0)


def _room_or_404(db: Session, room_id: int):
    room = crud.get_room(db, room_id)
    if room is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Room not found")
    return room


@router.get("/{room_id}/messages", response_model=list[MessageOut])
def messages(
    room_id: int,
    limit: int = Query(50, ge=1, le=200),
    before_id: int | None = Query(None, ge=1),
    after_id: int | None = Query(None, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    _room_or_404(db, room_id)
    try:
        rows = crud.list_messages(db, room_id, limit, before_id, after_id)
    except crud.BadQuery as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e))
    return [
        MessageOut(
            id=m.id, room_id=m.room_id, user=u, content=m.content, created_at=m.created_at
        )
        for m, u in rows
    ]


@router.get("/{room_id}/online", response_model=list[str])
def online(room_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    _room_or_404(db, room_id)
    return manager.online(room_id)
