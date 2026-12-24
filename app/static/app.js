"use strict";
// Plain JavaScript, no framework. All user text is inserted with textContent
// (never innerHTML), so a message like "<script>" is shown as text, not run.

const $ = (id) => document.getElementById(id);

const state = {
  token: sessionStorage.getItem("token"),
  username: sessionStorage.getItem("username"),
  roomId: null,
  roomName: "",
  ws: null,
  lastId: 0,          // highest message id shown in the current room
  firstId: null,      // lowest message id shown (for "load older")
  seen: new Set(),    // ids already rendered (de-duplication)
  retry: 0,
  retryTimer: null,
  registering: false,
  rooms: [],
};

// ---------- helpers ----------
async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = "Bearer " + state.token;
  const res = await fetch(path, { ...options, headers });
  let data = null;
  try { data = await res.json(); } catch (_) { /* no body */ }
  if (res.status === 401 && state.token) { logout(); throw new Error("Session expired, please sign in again"); }
  if (!res.ok) {
    let msg = "Request failed";
    if (data && typeof data.detail === "string") msg = data.detail;
    else if (data && Array.isArray(data.detail) && data.detail[0]) msg = data.detail[0].msg.replace(/^Value error, /, "");
    throw new Error(msg);
  }
  return data;
}

function fmtTime(iso) {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function show(view) {
  $("auth-view").classList.toggle("hidden", view !== "auth");
  $("chat-view").classList.toggle("hidden", view !== "chat");
}

// ---------- auth ----------
function setAuthMode(registering) {
  state.registering = registering;
  $("auth-sub").textContent = registering ? "Create an account" : "Sign in to join a room";
  $("auth-submit").textContent = registering ? "Register" : "Sign in";
  $("auth-toggle").textContent = registering ? "Have an account? Sign in" : "No account? Register";
  $("password").autocomplete = registering ? "new-password" : "current-password";
  $("auth-error").textContent = "";
}

$("auth-toggle").addEventListener("click", () => setAuthMode(!state.registering));

$("auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("auth-error").textContent = "";
  try {
    const data = await api("/api/auth/" + (state.registering ? "register" : "login"), {
      method: "POST",
      body: JSON.stringify({ username: $("username").value, password: $("password").value }),
    });
    state.token = data.access_token;
    state.username = data.username;
    sessionStorage.setItem("token", state.token);
    sessionStorage.setItem("username", state.username);
    $("password").value = "";
    await enterChat();
  } catch (err) {
    $("auth-error").textContent = err.message;
  }
});

function logout() {
  closeSocket();
  state.token = null; state.username = null; state.roomId = null;
  sessionStorage.removeItem("token");
  sessionStorage.removeItem("username");
  $("message-list").replaceChildren();
  $("online-list").replaceChildren();
  show("auth");
}
$("logout").addEventListener("click", logout);

// ---------- rooms ----------
async function loadRooms() {
  state.rooms = await api("/api/rooms");
  renderRooms();
}

function renderRooms() {
  const list = $("room-list");
  list.replaceChildren();
  for (const r of state.rooms) {
    const li = document.createElement("li");
    li.dataset.id = r.id;
    if (r.id === state.roomId) li.className = "active";
    const name = document.createElement("span");
    name.textContent = "# " + r.name;
    const count = document.createElement("span");
    count.className = "count";
    count.textContent = r.online ? r.online + " online" : "";
    li.append(name, count);
    li.addEventListener("click", () => openRoom(r));
    list.append(li);
  }
}

$("room-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("room-error").textContent = "";
  try {
    const room = await api("/api/rooms", { method: "POST", body: JSON.stringify({ name: $("room-name").value }) });
    $("room-name").value = "";
    await loadRooms();
    openRoom(room);
  } catch (err) {
    $("room-error").textContent = err.message;
  }
});

// ---------- messages ----------
function addMessage(m, { prepend = false } = {}) {
  if (state.seen.has(m.id)) return;
  state.seen.add(m.id);
  const li = document.createElement("li");
  li.className = "msg" + (m.user === state.username ? " mine" : "");
  const meta = document.createElement("div");
  meta.className = "meta";
  const who = document.createElement("b");
  who.textContent = m.user;
  meta.append(who, " · " + fmtTime(m.created_at));
  const text = document.createElement("div");
  text.className = "text";
  text.textContent = m.content;
  li.append(meta, text);
  const list = $("message-list");
  if (prepend) list.prepend(li); else list.append(li);
  state.lastId = Math.max(state.lastId, m.id);
  state.firstId = state.firstId === null ? m.id : Math.min(state.firstId, m.id);
}

function addNotice(text) {
  const li = document.createElement("li");
  li.className = "notice";
  li.textContent = text;
  $("message-list").append(li);
}

function scrollBottom() {
  const box = $("messages");
  box.scrollTop = box.scrollHeight;
}

function nearBottom() {
  const box = $("messages");
  return box.scrollHeight - box.scrollTop - box.clientHeight < 80;
}

function renderOnline(names) {
  const ul = $("online-list");
  ul.replaceChildren();
  for (const n of names) {
    const li = document.createElement("li");
    li.textContent = n;
    ul.append(li);
  }
}

async function openRoom(room) {
  if (state.roomId === room.id) return;
  closeSocket();
  state.roomId = room.id;
  state.roomName = room.name;
  state.lastId = 0; state.firstId = null; state.seen = new Set(); state.retry = 0;
  $("room-title").textContent = "# " + room.name;
  $("message-list").replaceChildren();
  $("send-error").textContent = "";
  renderOnline([]);
  renderRooms();
  try {
    const msgs = await api(`/api/rooms/${room.id}/messages?limit=50`);
    msgs.forEach((m) => addMessage(m));
    $("load-older").classList.toggle("hidden", msgs.length < 50);
    scrollBottom();
  } catch (err) {
    $("send-error").textContent = err.message;
  }
  connect();
}

$("load-older").addEventListener("click", async () => {
  if (state.firstId === null) return;
  const box = $("messages");
  const prevHeight = box.scrollHeight;
  const msgs = await api(`/api/rooms/${state.roomId}/messages?limit=50&before_id=${state.firstId}`);
  // msgs is oldest-first; prepend newest-first so the order stays right
  for (let i = msgs.length - 1; i >= 0; i--) addMessage(msgs[i], { prepend: true });
  $("load-older").classList.toggle("hidden", msgs.length < 50);
  box.scrollTop = box.scrollHeight - prevHeight;
});

// ---------- websocket ----------
function setConn(label, cls) {
  const b = $("conn");
  b.textContent = label;
  b.className = "badge " + (cls || "");
}

function setInputEnabled(on) {
  $("text").disabled = !on;
  $("send-btn").disabled = !on;
}

function closeSocket() {
  clearTimeout(state.retryTimer);
  if (state.ws) {
    state.ws.onclose = null;
    state.ws.close();
    state.ws = null;
  }
  setInputEnabled(false);
  setConn("offline");
}

function connect() {
  const roomId = state.roomId;
  if (roomId === null) return;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws/rooms/${roomId}?token=${encodeURIComponent(state.token)}`);
  state.ws = ws;
  setConn(state.retry ? "reconnecting…" : "connecting…", "retry");

  ws.onopen = async () => {
    const wasRetry = state.retry > 0;
    state.retry = 0;
    setConn("online", "on");
    setInputEnabled(true);
    $("text").focus();
    if (wasRetry) await catchUp(roomId);
  };

  ws.onmessage = (ev) => {
    if (roomId !== state.roomId) return;
    let data;
    try { data = JSON.parse(ev.data); } catch (_) { return; }
    if (data.type === "message") {
      const stick = nearBottom() || data.user === state.username;
      addMessage(data);
      if (stick) scrollBottom();
    } else if (data.type === "presence") {
      renderOnline(data.online);
      if (data.event === "join" && data.user !== state.username) addNotice(data.user + " joined");
      if (data.event === "leave") addNotice(data.user + " left");
      loadRooms().catch(() => {});
    } else if (data.type === "error") {
      $("send-error").textContent = data.detail;
      setTimeout(() => { if ($("send-error").textContent === data.detail) $("send-error").textContent = ""; }, 4000);
    }
  };

  ws.onclose = (ev) => {
    if (state.ws !== ws) return;
    setInputEnabled(false);
    if (ev.code === 1008) { logout(); $("auth-error").textContent = "Session expired, please sign in again"; return; }
    if (ev.code === 4404) { setConn("room not found"); return; }
    // reconnect with exponential backoff: 1s, 2s, 4s ... max 15s
    state.retry += 1;
    const delay = Math.min(15000, 1000 * 2 ** (state.retry - 1));
    setConn("reconnecting…", "retry");
    state.retryTimer = setTimeout(connect, delay);
  };
}

// After a reconnect, fetch messages we missed while offline.
async function catchUp(roomId) {
  try {
    const msgs = await api(`/api/rooms/${roomId}/messages?limit=200&after_id=${state.lastId}`);
    if (roomId !== state.roomId) return;
    msgs.forEach((m) => addMessage(m));
    scrollBottom();
  } catch (_) { /* next reconnect will try again */ }
}

$("send-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("text").value;
  if (!text.trim() || !state.ws || state.ws.readyState !== WebSocket.OPEN) return;
  state.ws.send(JSON.stringify({ type: "message", content: text }));
  $("text").value = "";
});

// ---------- start ----------
async function enterChat() {
  $("me").textContent = state.username;
  show("chat");
  try { await loadRooms(); } catch (_) { /* logout() already handled 401 */ }
}

if (state.token) enterChat(); else show("auth");
