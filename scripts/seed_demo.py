"""Create demo users, rooms and a few messages.

Run from the project folder:   python -m scripts.seed_demo
Demo users: alice, bob, carol  (password: password123)
"""
from app.crud import add_message, create_room, create_user, get_user_by_username
from app.database import Base, SessionLocal, engine
from app.models import Room
from app.security import hash_password

USERS = ["alice", "bob", "carol"]
ROOMS = {
    "general": [("alice", "Welcome to the chat!"), ("bob", "Hi everyone"), ("carol", "Hello from the demo data")],
    "python": [("bob", "Anyone tried FastAPI WebSockets yet?"), ("alice", "Yes, they are surprisingly simple.")],
    "random": [],
}


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for name in USERS:
            if not get_user_by_username(db, name):
                create_user(db, name, hash_password("password123"))
        alice = get_user_by_username(db, "alice")
        for room_name, msgs in ROOMS.items():
            room = db.query(Room).filter(Room.name == room_name).first()
            if room:
                continue
            room = create_room(db, room_name, alice.id)
            for who, text in msgs:
                add_message(db, room.id, get_user_by_username(db, who).id, text)
    print("Demo data ready. Log in as alice / bob / carol with password: password123")


if __name__ == "__main__":
    main()
