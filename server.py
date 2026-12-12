import argparse
import hashlib
import hmac
import http.cookies
import json
import mimetypes
import os
import queue
import secrets
import socket
import threading
import time
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from game_engine import DATA_DIR, DuplicateVoteError, GameEngine
from qr_svg import make_qr_svg
from tunnel import TunnelManager


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
AUTH_FILE = os.path.join(DATA_DIR, "auth.json")
SESSIONS_FILE = os.path.join(DATA_DIR, "sessions.json")
LOG_FILE = os.path.join(DATA_DIR, "server.log")
SESSION_COOKIE = "dg_session"
VOTER_COOKIE = "dg_voter"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days

_log_lock = threading.Lock()


def server_log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    with _log_lock:
        try:
            print(line, flush=True)
        except Exception:
            pass
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass


class AuthManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sessions: Dict[str, Tuple[str, float]] = {}  # token -> (username, expires_at)
        self._username = "admin"
        self._salt = ""
        self._password_hash = ""
        self._load_or_init()
        self._load_sessions()

    def _load_sessions(self) -> None:
        if not os.path.exists(SESSIONS_FILE):
            return
        try:
            with open(SESSIONS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            now = time.time()
            if isinstance(raw, dict):
                for tok, val in raw.items():
                    if (
                        isinstance(val, list)
                        and len(val) == 2
                        and isinstance(val[0], str)
                        and float(val[1]) > now
                    ):
                        self._sessions[str(tok)] = (val[0], float(val[1]))
        except Exception as exc:
            print(f"[Auth] Warning: could not load sessions.json ({exc}).")

    def _save_sessions(self) -> None:
        os.makedirs(DATA_DIR, exist_ok=True)
        now = time.time()
        alive = {tok: [user, exp] for tok, (user, exp) in self._sessions.items() if exp > now}
        self._sessions = {tok: (v[0], v[1]) for tok, v in alive.items()}
        tmp = SESSIONS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(alive, f, indent=2)
        os.replace(tmp, SESSIONS_FILE)

    @staticmethod
    def _hash_password(password: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000
        ).hex()

    def _load_or_init(self) -> None:
        os.makedirs(DATA_DIR, exist_ok=True)
        if os.path.exists(AUTH_FILE):
            try:
                with open(AUTH_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._username = str(data["username"])
                self._salt = str(data["salt"])
                self._password_hash = str(data["password_hash"])
                return
            except Exception as exc:
                print(f"[Auth] Warning: failed to load auth.json ({exc}), resetting to admin/admin.")

        self._username = "admin"
        self._salt = secrets.token_hex(16)
        self._password_hash = self._hash_password("admin", self._salt)
        self._save()

    def _save(self) -> None:
        os.makedirs(DATA_DIR, exist_ok=True)
        payload = {
            "username": self._username,
            "salt": self._salt,
            "password_hash": self._password_hash,
        }
        tmp = AUTH_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        os.replace(tmp, AUTH_FILE)

    def login(self, username: str, password: str) -> Optional[str]:
        with self._lock:
            if not hmac.compare_digest(username.strip(), self._username):
                return None
            candidate = self._hash_password(password, self._salt)
            if not hmac.compare_digest(candidate, self._password_hash):
                return None
            token = secrets.token_urlsafe(32)
            self._sessions[token] = (self._username, time.time() + SESSION_TTL_SECONDS)
            self._save_sessions()
            return token

    def validate(self, token: Optional[str]) -> Optional[str]:
        if not token:
            return None
        with self._lock:
            entry = self._sessions.get(token)
            if not entry:
                return None
            username, expires_at = entry
            if time.time() > expires_at:
                self._sessions.pop(token, None)
                self._save_sessions()
                return None
            return username

    def logout(self, token: Optional[str]) -> None:
        if not token:
            return
        with self._lock:
            if token in self._sessions:
                self._sessions.pop(token, None)
                self._save_sessions()

    def update_credentials(
        self, current_password: str, new_username: Optional[str], new_password: Optional[str]
    ) -> None:
        with self._lock:
            candidate = self._hash_password(current_password, self._salt)
            if not hmac.compare_digest(candidate, self._password_hash):
                raise ValueError("Current password is incorrect.")
            if new_username is not None and new_username.strip():
                self._username = new_username.strip()[:32]
            if new_password is not None and len(new_password) > 0:
                if len(new_password) < 4:
                    raise ValueError("New password must be at least 4 characters.")
                self._salt = secrets.token_hex(16)
                self._password_hash = self._hash_password(new_password, self._salt)
            self._save()


class SSEBroker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: List[queue.Queue] = []

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=20)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def publish(self, event_name: str, data: Dict[str, Any]) -> None:
        payload = f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8")
        with self._lock:
            subscribers = list(self._subscribers)
        for q in subscribers:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except Exception:
                    pass


broker = SSEBroker()
auth = AuthManager()
SERVER_PORT = 8080
_state_version_lock = threading.Lock()
STATE_VERSION = 1


def bump_state_version() -> int:
    global STATE_VERSION
    with _state_version_lock:
        STATE_VERSION += 1
        return STATE_VERSION


def get_state_version() -> int:
    with _state_version_lock:
        return STATE_VERSION


def get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


CACHED_LAN_IP = get_local_ip()


def build_full_state() -> Dict[str, Any]:
    state = engine.get_public_state()
    t_status = tunnel.get_status()
    lan_base = f"http://{CACHED_LAN_IP}:{SERVER_PORT}"
    public_base = t_status.get("url")
    vote_url = f"{public_base}/vote" if public_base else f"{lan_base}/vote"
    bus_url = f"{public_base}/bus" if public_base else f"{lan_base}/bus"
    state["tunnel"] = t_status
    state["lan_url"] = lan_base
    state["vote_url"] = vote_url
    state["bus_url"] = bus_url
    state["is_public_vote_url"] = bool(public_base)
    state["state_version"] = get_state_version()
    return state


def broadcast_state(_: Any = None) -> None:
    bump_state_version()
    broker.publish("state", build_full_state())


def _on_tunnel_connected(url: str) -> None:
    server_log(f"TUNNEL CONNECTED -> {url}/vote")
    engine.extend_active_vote_on_tunnel_ready()


def _on_vote_started() -> None:
    server_log("VOTE STARTED -> auto-opening 4G/5G public link...")
    tunnel.start(SERVER_PORT, provider="auto", auto=True)


def _on_vote_ended() -> None:
    server_log("VOTE ENDED -> stopping auto 4G/5G tunnel")
    tunnel.stop_if_auto()


tunnel = TunnelManager(on_update=broadcast_state, on_connected=_on_tunnel_connected)
engine = GameEngine(
    on_change=broadcast_state,
    on_vote_started=_on_vote_started,
    on_vote_ended=_on_vote_ended,
)


class DrinkingGameHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle(self) -> None:
        try:
            super().handle()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, OSError) as exc:
            server_log(f"SOCKET CLOSED ({self.client_address[0]}): {type(exc).__name__}")

    def log_message(self, format: str, *args: Any) -> None:
        msg = format % args if args else format
        # Skip noisy unchanged state-poll ticks so server.log stays clean all night
        if '"GET /api/state?since=' in msg and ' 200 ' in msg:
            return
        server_log(f"HTTP {self.client_address[0]} {msg}")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_cookie(self, name: str) -> Optional[str]:
        raw_cookie = self.headers.get("Cookie")
        if not raw_cookie:
            return None
        jar = http.cookies.SimpleCookie()
        try:
            jar.load(raw_cookie)
        except Exception:
            return None
        morsel = jar.get(name)
        return morsel.value if morsel else None

    def _get_session_token(self) -> Optional[str]:
        return self._get_cookie(SESSION_COOKIE)

    def _get_client_ip(self) -> str:
        for hdr in ("CF-Connecting-IP", "X-Forwarded-For", "X-Real-IP"):
            val = self.headers.get(hdr)
            if val:
                return val.split(",")[0].strip()
        return str(self.client_address[0]) if self.client_address else "unknown"

    def _compute_voter_fingerprint(self, client_fp: str) -> str:
        ip = self._get_client_ip()
        ua = self.headers.get("User-Agent", "")
        raw = f"{ip}|{ua}|{client_fp[:120]}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    def _require_auth(self) -> Optional[str]:
        user = auth.validate(self._get_session_token())
        if not user:
            self._send_json({"error": "Unauthorized. Please log in."}, HTTPStatus.UNAUTHORIZED)
            return None
        return user

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        if length > 1_000_000:
            raise ValueError("Request body too large.")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object.")
        return data

    def _send_json(
        self,
        data: Any,
        status: int = HTTPStatus.OK,
        extra_headers: Optional[List[Tuple[str, str]]] = None,
    ) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, rel_path: str) -> None:
        safe_path = os.path.normpath(os.path.join(PUBLIC_DIR, rel_path.lstrip("/")))
        if not safe_path.startswith(os.path.normpath(PUBLIC_DIR)) or not os.path.isfile(safe_path):
            self.close_connection = True
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        mime, _ = mimetypes.guess_type(safe_path)
        if not mime:
            mime = "application/octet-stream"
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            mime += "; charset=utf-8"
        with open(safe_path, "rb") as f:
            content = f.read()
        self.close_connection = True
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(content)

    # ------------------------------------------------------------------
    # GET Routes
    # ------------------------------------------------------------------
    def do_GET(self) -> None:
        path = urlparse(self.path).path

        if path == "/favicon.ico":
            self.close_connection = True
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            return

        if path == "/api/state":
            qs = parse_qs(urlparse(self.path).query)
            since = (qs.get("since") or [None])[0]
            cur_ver = get_state_version()
            if since is not None and since == str(cur_ver):
                self._send_json({"unchanged": True, "state_version": cur_ver, "server_time": time.time()})
                return
            self._send_json(build_full_state())
            return

        if path == "/api/qr.svg":
            qs = parse_qs(urlparse(self.path).query)
            target_url = (qs.get("url") or [None])[0] or build_full_state()["vote_url"]
            try:
                svg = make_qr_svg(target_url).encode("utf-8")
            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return
            self.close_connection = True
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(svg)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(svg)
            return

        if path == "/api/me":
            user = auth.validate(self._get_session_token())
            self._send_json({"authenticated": bool(user), "username": user})
            return

        if path == "/api/stream":
            self._handle_sse()
            return

        # Static pages & assets
        if path in ("/", "/index.html"):
            self._serve_file("index.html")
            return
        if path in ("/admin", "/admin/", "/admin.html"):
            self._serve_file("admin.html")
            return
        if path in ("/vote", "/vote/", "/vote.html"):
            self._serve_file("vote.html")
            return
        if path in ("/bus", "/bus/", "/bus.html"):
            self._serve_file("bus.html")
            return

        self._serve_file(path)

    def _handle_sse(self) -> None:
        self.close_connection = True
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        server_log(f"SSE OPEN from {self.client_address[0]} (active={len(broker._subscribers) + 1})")
        q = broker.subscribe()
        try:
            # Push initial snapshot immediately
            initial = build_full_state()
            init_payload = f"event: state\ndata: {json.dumps(initial, ensure_ascii=False)}\n\n".encode("utf-8")
            self.wfile.write(init_payload)
            self.wfile.flush()

            while True:
                try:
                    msg = q.get(timeout=5)
                    self.wfile.write(msg)
                    self.wfile.flush()
                except queue.Empty:
                    # Heartbeat keepalive (also quickly detects disconnected tabs)
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            broker.unsubscribe(q)
            server_log(f"SSE CLOSED from {self.client_address[0]} (active={len(broker._subscribers)})")

    # ------------------------------------------------------------------
    # POST Routes
    # ------------------------------------------------------------------
    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json({"error": f"Invalid JSON: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/login":
            username = str(body.get("username", ""))
            password = str(body.get("password", ""))
            token = auth.login(username, password)
            if not token:
                self._send_json({"error": "Invalid username or password."}, HTTPStatus.UNAUTHORIZED)
                return
            cookie = f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL_SECONDS}"
            self._send_json(
                {"ok": True, "username": username.strip()},
                HTTPStatus.OK,
                extra_headers=[("Set-Cookie", cookie)],
            )
            return

        if path == "/api/logout":
            auth.logout(self._get_session_token())
            cookie = f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
            self._send_json({"ok": True}, HTTPStatus.OK, extra_headers=[("Set-Cookie", cookie)])
            return

        # Public guest vote check (restores "already voted" state across reloads/incognito)
        if path == "/api/vote/check":
            cookie_voter = self._get_cookie(VOTER_COOKIE)
            voter_id = cookie_voter or str(body.get("voter_id", "")).strip()
            fp_hash = self._compute_voter_fingerprint(str(body.get("fingerprint", "")))
            prev = engine.get_voter_choice(voter_id, fp_hash)
            self._send_json({"already_voted": prev is not None, "voted_option_id": prev})
            return

        # Public guest vote submission (no login/email — locked by cookie/voter_id + IP/device fingerprint)
        if path == "/api/vote":
            try:
                cookie_voter = self._get_cookie(VOTER_COOKIE)
                voter_id = cookie_voter or str(body.get("voter_id", "")).strip() or ("v-" + secrets.token_hex(12))
                fp_hash = self._compute_voter_fingerprint(str(body.get("fingerprint", "")))
                option_id = str(body.get("option_id", "")).strip()
                engine.cast_vote(voter_id, fp_hash, option_id)
                extra = []
                if not cookie_voter:
                    extra.append(
                        ("Set-Cookie", f"{VOTER_COOKIE}={voter_id}; Path=/; SameSite=Lax; Max-Age={SESSION_TTL_SECONDS}")
                    )
                self._send_json(
                    {"ok": True, "voted_option_id": option_id, "state": build_full_state()},
                    HTTPStatus.OK,
                    extra_headers=extra,
                )
            except DuplicateVoteError as exc:
                self._send_json(
                    {
                        "error": str(exc),
                        "already_voted": True,
                        "voted_option_id": exc.option_id,
                        "state": build_full_state(),
                    },
                    HTTPStatus.CONFLICT,
                )
            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        # Public guest controller for The Bus (no login required)
        if path == "/api/bus/guess":
            try:
                choice = str(body.get("choice", "")).strip().lower()
                engine.bus_guess(choice)
                self._send_json({"ok": True, "state": build_full_state()})
            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        # All remaining POST endpoints require auth
        if not self._require_auth():
            return

        try:
            if path == "/api/players":
                if "names" in body and isinstance(body["names"], list):
                    added = engine.add_players_bulk([str(n) for n in body["names"]])
                    self._send_json({"added": added, "state": build_full_state()}, HTTPStatus.CREATED)
                else:
                    player = engine.add_player(str(body.get("name", "")))
                    self._send_json({"player": player, "state": build_full_state()}, HTTPStatus.CREATED)
                return

            if path == "/api/events":
                evt = engine.add_event(body)
                self._send_json({"event": evt, "state": build_full_state()}, HTTPStatus.CREATED)
                return

            if path == "/api/game/start":
                immediate = bool(body.get("immediate", True))
                engine.start_game(immediate=immediate)
                self._send_json(build_full_state())
                return

            if path == "/api/game/pause":
                engine.pause_game()
                self._send_json(build_full_state())
                return

            if path == "/api/game/resume":
                engine.resume_game()
                self._send_json(build_full_state())
                return

            if path == "/api/game/stop":
                engine.stop_game()
                self._send_json(build_full_state())
                return

            if path == "/api/game/reset":
                engine.reset_stats()
                self._send_json(build_full_state())
                return

            if path == "/api/game/clear-curse":
                engine.clear_curse()
                self._send_json(build_full_state())
                return

            if path == "/api/game/finish-round":
                engine.finish_current_round()
                self._send_json(build_full_state())
                return

            if path == "/api/game/close-vote":
                engine.close_active_vote()
                self._send_json(build_full_state())
                return

            if path == "/api/minigame/start":
                engine.start_minigame(str(body.get("game_id", "")))
                self._send_json(build_full_state())
                return

            if path == "/api/minigame/action":
                engine.minigame_action(
                    str(body.get("action", "")),
                    body.get("payload") if isinstance(body.get("payload"), dict) else {},
                )
                self._send_json(build_full_state())
                return

            if path == "/api/minigame/stop":
                engine.stop_minigame()
                self._send_json(build_full_state())
                return

            if path == "/api/tunnel/start":
                provider = str(body.get("provider", "auto"))
                status = tunnel.start(SERVER_PORT, provider=provider)
                self._send_json({"tunnel": status, "state": build_full_state()})
                return

            if path == "/api/tunnel/stop":
                status = tunnel.stop()
                self._send_json({"tunnel": status, "state": build_full_state()})
                return

            if path == "/api/tunnel/manual":
                status = tunnel.set_manual_url(body.get("url"))
                self._send_json({"tunnel": status, "state": build_full_state()})
                return

            if path == "/api/game/trigger":
                engine.trigger_next_round(
                    force_type=body.get("force_type"),
                    force_player_id=body.get("force_player_id"),
                    force_event_id=body.get("force_event_id"),
                )
                self._send_json(build_full_state())
                return

            if path == "/api/auth/credentials":
                auth.update_credentials(
                    current_password=str(body.get("current_password", "")),
                    new_username=body.get("new_username"),
                    new_password=body.get("new_password"),
                )
                self._send_json({"ok": True})
                return

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except KeyError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            server_log(f"ERROR 500 on POST {path}: {traceback.format_exc()}")
            self._send_json({"error": f"Server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    # ------------------------------------------------------------------
    # PUT / PATCH Routes
    # ------------------------------------------------------------------
    def do_PUT(self) -> None:
        self._handle_update()

    def do_PATCH(self) -> None:
        self._handle_update()

    def _handle_update(self) -> None:
        if not self._require_auth():
            return
        path = urlparse(self.path).path
        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json({"error": f"Invalid JSON: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        try:
            if path == "/api/settings":
                settings = engine.update_settings(body)
                self._send_json({"settings": settings, "state": build_full_state()})
                return

            if path.startswith("/api/players/"):
                player_id = path.split("/api/players/", 1)[1].strip("/")
                player = engine.update_player(player_id, body)
                self._send_json({"player": player, "state": build_full_state()})
                return

            if path.startswith("/api/events/"):
                event_id = path.split("/api/events/", 1)[1].strip("/")
                evt = engine.update_event(event_id, body)
                self._send_json({"event": evt, "state": build_full_state()})
                return

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except KeyError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            server_log(f"ERROR 500 on POST {path}: {traceback.format_exc()}")
            self._send_json({"error": f"Server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    # ------------------------------------------------------------------
    # DELETE Routes
    # ------------------------------------------------------------------
    def do_DELETE(self) -> None:
        if not self._require_auth():
            return
        path = urlparse(self.path).path
        try:
            if path.startswith("/api/players/"):
                player_id = path.split("/api/players/", 1)[1].strip("/")
                engine.delete_player(player_id)
                self._send_json({"ok": True, "state": build_full_state()})
                return

            if path.startswith("/api/events/"):
                event_id = path.split("/api/events/", 1)[1].strip("/")
                engine.delete_event(event_id)
                self._send_json({"ok": True, "state": build_full_state()})
                return

            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except KeyError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            server_log(f"ERROR 500 on POST {path}: {traceback.format_exc()}")
            self._send_json({"error": f"Server error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        import sys
        _, exc, _ = sys.exc_info()
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, OSError)):
            return
        super().handle_error(request, client_address)


def main() -> None:
    global SERVER_PORT
    parser = argparse.ArgumentParser(description="Sip & Chaos Drinking Game Server")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    parser.add_argument("--public", action="store_true", help="Auto-start zero-install public tunnel for 4G/5G voting")
    args = parser.parse_args()
    SERVER_PORT = args.port

    server = QuietThreadingHTTPServer((args.host, args.port), DrinkingGameHandler)
    lan_ip = get_local_ip()

    print("=" * 60)
    print("  SIP & CHAOS — Drinking Game Server Running!")
    print("=" * 60)
    print(f"  TV / Party Display : http://localhost:{args.port}")
    print(f"  Admin Dashboard    : http://localhost:{args.port}/admin")
    print(f"  Mobile Voting Page : http://{lan_ip}:{args.port}/vote")
    print("  Default Login      : admin / admin")
    if args.public:
        print("  Public Tunnel      : Starting public HTTPS link...")
        tunnel.start(args.port, provider="auto")
    print("=" * 60)
    print("  Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        tunnel.stop()
        engine.stop_engine()
        server.server_close()


if __name__ == "__main__":
    main()
