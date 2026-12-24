# Realtime Chat (FastAPI + WebSockets + MySQL)

A multi-room chat app. Users register and log in (JWT), pick or create a room, and send messages that appear instantly for everyone in that room. Messages are saved in MySQL, so history survives restarts.

**Stack:** Python, FastAPI, WebSockets, SQLAlchemy 2, MySQL (PyMySQL), JWT, bcrypt, plain HTML/CSS/JavaScript, pytest.

## Features

- Register / login with bcrypt-hashed passwords and JWT tokens
- Multiple rooms; create your own
- Live messages over WebSockets, saved to MySQL
- Online users per room (join / leave events; several tabs of one user count once)
- Message history with "load older" (cursor pagination)
- Auto-reconnect with backoff; missed messages are fetched after reconnecting
- Per-connection rate limit (5 messages per 5 seconds by default)
- Validation: empty, too long (2000 chars) and non-JSON messages get an error but keep the connection open
- XSS-safe page (user text is inserted with `textContent`)

## Run it on a Mac (VS Code + MySQL Workbench)

1. **Create the database.** In MySQL Workbench run: `CREATE DATABASE chat_app CHARACTER SET utf8mb4;`
2. **Open the project folder in VS Code**, then in the VS Code terminal:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements-dev.txt
   cp .env.example .env
   ```
3. **Edit `.env`**: put your real MySQL password in `DATABASE_URL`, and a long random `SECRET_KEY`
   (`python -c "import secrets; print(secrets.token_urlsafe(48))"`).
4. **Start the server** (the tables are created automatically on startup):
   ```bash
   python -m uvicorn app.main:app --reload
   ```
   Use `python -m uvicorn` so the venv's uvicorn is used, not another install on your Mac.
5. Open http://127.0.0.1:8000, register two users in two different browsers (or one normal and one private window), join the same room and chat.
6. Optional demo data: `python -m scripts.seed_demo` (users alice, bob, carol, password `password123`).
7. Interactive API docs: http://127.0.0.1:8000/docs

Run the tests (they use an in-memory SQLite database, so they need no MySQL):

```bash
python -m pytest
```

## Project layout

```
app/
  main.py        app setup, routers, serves the page
  config.py      settings from .env
  database.py    engine and sessions
  models.py      users, rooms, messages tables
  schemas.py     request/response validation
  security.py    bcrypt + JWT
  deps.py        "current user" dependency
  crud.py        database queries
  manager.py     who is connected to which room, broadcasting
  ratelimit.py   sliding-window limiter
  routers/       auth.py, rooms.py, ws.py (WebSocket)
  static/        index.html, style.css, app.js
sql/             schema.sql, useful_queries.sql
scripts/         seed_demo.py
tests/           REST, WebSocket, manager and security tests
```

## REST endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/register` | create account, returns a token |
| POST | `/api/auth/login` | returns a token |
| GET | `/api/auth/me` | current user |
| GET | `/api/rooms` | rooms with online counts |
| POST | `/api/rooms` | create a room |
| GET | `/api/rooms/{id}/messages?limit=&before_id=&after_id=` | history (oldest first) |
| GET | `/api/rooms/{id}/online` | who is online |
| GET | `/api/health` | health check |

## WebSocket protocol

Connect to `ws://host/ws/rooms/{room_id}?token=<JWT>`.

Client sends: `{"type": "message", "content": "hello"}`

Server sends:
- `{"type": "message", "id", "room_id", "user", "content", "created_at"}`
- `{"type": "presence", "event": "join" | "leave" | "snapshot", "user", "online": [...]}`
- `{"type": "error", "detail": "..."}` (connection stays open)

Close codes: `1008` bad or expired token, `4404` room not found.

## How a message travels

1. The browser sends JSON over its open WebSocket.
2. The server validates it (JSON, not empty, length) and checks the rate limit.
3. It saves the message to MySQL (in a thread pool, so the async server is never blocked by the database).
4. `ConnectionManager.broadcast` sends it to every socket in that room, including the sender, so everyone sees the same saved message with its real id and timestamp.

## Design decisions

- **Token in the query string for WebSockets**: browsers can't set an `Authorization` header on a WebSocket. Trade-off: URLs can end up in server logs. Hardening idea: issue a short-lived one-time ticket from a REST call.
- **Cursor pagination by message id** instead of offset: stays correct while new messages arrive, and uses the `(room_id, id)` index.
- **`after_id` catch-up** after a reconnect, plus de-duplication by id in the browser, so a message is never missed or shown twice.
- **Login does a dummy bcrypt check for unknown users**, so response time doesn't reveal which usernames exist.
- **Timestamps** are stored as UTC and sent as ISO strings ending in `Z`.

## Known limitations (good to be able to talk about)

- Connection state is in the memory of one process, so it works with **one server process only**. To run several, publish messages through Redis pub/sub so every process forwards them to its own sockets.
- Tokens last 60 minutes and there is no refresh token; the page logs out when the token expires.
- No message editing/deleting, private messages, or typing indicators.
- The sender's WebSocket is rate limited, but registration and login have no rate limit.
- Tested with SQLite and in a real browser; MySQL is what you run it against locally.

## Docker (optional)

`docker compose up --build` starts MySQL and the app together at http://localhost:8000. The compose file uses throwaway passwords meant for local use only.

## Ideas to extend it (make it your own)

- Redis pub/sub so it runs on multiple processes
- Typing indicators and read receipts
- Private (direct) messages
- Delete/edit your own messages
- Rate limiting on login
- Deploy it (Render / Railway) with a managed MySQL
