"""Pydantic models: request validation and response shapes."""
import re
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, field_serializer, field_validator

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


def utc_iso(dt: datetime) -> str:
    """Naive UTC datetime -> ISO string ending in Z (so JS parses it as UTC)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class RegisterIn(BaseModel):
    username: str
    password: str

    @field_validator("username")
    @classmethod
    def check_username(cls, v: str) -> str:
        v = v.strip()
        if not 3 <= len(v) <= 30:
            raise ValueError("username must be 3 to 30 characters")
        if not USERNAME_RE.match(v):
            raise ValueError("username may only contain letters, digits and underscore")
        return v.lower()

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        if not 8 <= len(v) <= 72:
            raise ValueError("password must be 8 to 72 characters")
        if len(v.encode("utf-8")) > 72:
            raise ValueError("password is too long (bcrypt limit is 72 bytes)")
        return v


class LoginIn(BaseModel):
    username: str
    password: str

    @field_validator("username")
    @classmethod
    def lower(cls, v: str) -> str:
        return v.strip().lower()


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str


class RoomCreate(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not 2 <= len(v) <= 50:
            raise ValueError("room name must be 2 to 50 characters")
        return v


class RoomOut(BaseModel):
    id: int
    name: str
    online: int = 0


class MessageOut(BaseModel):
    id: int
    room_id: int
    user: str
    content: str
    created_at: datetime

    @field_serializer("created_at")
    def ser_dt(self, v: datetime) -> str:
        return utc_iso(v)
