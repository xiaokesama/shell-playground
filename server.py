#!/usr/bin/env python3
"""
Shell Playground Server (Python 3 stdlib only).

Runs inside Linux / WSL2 / Docker and serves:
  - Offline static frontend from ./web/
  - REST API:
      GET  /api/lessons
      GET  /api/auth/me
      POST /api/auth/register
      POST /api/auth/login
      POST /api/auth/logout
      GET  /api/progress
      POST /api/init-lab
      POST /api/verify
  - RFC 6455 WebSocket: GET /ws/terminal backed by a real interactive Bash PTY

Auth modes:
  - Single-user mode (default when INVITE_CODE is empty/unset): frictionless local use.
  - Multi-user mode (when INVITE_CODE is set): invite-code registration, PBKDF2-SHA256
    passwords, SQLite session & progress persistence, and per-user isolated ~/lab.
"""

import argparse
import asyncio
import base64
import fcntl
import hashlib
import hmac
import json
import mimetypes
import os
import pty
import re
import secrets
import shlex
import signal
import sqlite3
import struct
import subprocess
import termios
import time
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlsplit

APP_ROOT = Path(__file__).resolve().parent
WEB_DIR = APP_ROOT / "web"
LESSONS_DIR = APP_ROOT / "data"
INIT_SCRIPT = APP_ROOT / "scripts" / "init_lab_data.sh"

DEFAULT_HOME = Path.home()
DEFAULT_LAB_DIR = Path(os.environ.get("LAB_DIR", str(DEFAULT_HOME / "lab")))

INVITE_CODE = os.environ.get("INVITE_CODE", "").strip()
AUTH_REQUIRED = bool(INVITE_CODE)


def _resolve_storage_dir() -> Path:
    env_dir = os.environ.get("SHELL_PLAYGROUND_DATA", "").strip()
    if env_dir:
        return Path(env_dir)
    docker_data = Path("/data")
    if docker_data.is_dir() and os.access(str(docker_data), os.W_OK):
        return docker_data
    return DEFAULT_HOME / ".shell-playground"


STORAGE_DIR = _resolve_storage_dir()
DB_PATH = STORAGE_DIR / "playground.db"
USERS_DIR = STORAGE_DIR / "users"

COOKIE_NAME = "sp_session"
COOKIE_MAX_AGE = 2592000  # 30 days
USERNAME_RE = re.compile(r"^[a-zA-Z0-9_-]{2,24}$")

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

LEVEL_RANK = {"beginner": 1, "intermediate": 2, "advanced": 3}
LESSON_FILE_DEFAULTS = (
    ("lessons_beginner.json", "beginner"),
    ("lessons_part1.json", "intermediate"),
    ("lessons_part2.json", "intermediate"),
    ("lessons_intermediate_extra.json", "intermediate"),
    ("lessons_advanced_part1.json", "advanced"),
    ("lessons_advanced_part2.json", "advanced"),
)

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


# ==============================================================================
# SQLite Auth & Progress Persistence (Multi-User Option A)
# ==============================================================================
def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    USERS_DIR.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS progress (
                user_id INTEGER NOT NULL,
                exercise_id TEXT NOT NULL,
                passed_at INTEGER NOT NULL,
                PRIMARY KEY (user_id, exercise_id)
            )
            """
        )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if ":" not in stored:
        return False
    salt_hex, hash_hex = stored.split(":", 1)
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return hmac.compare_digest(actual, expected)


def extract_session_token(headers: Dict[str, str]) -> Optional[str]:
    raw_cookie = headers.get("cookie", "")
    if not raw_cookie:
        return None
    cookie = SimpleCookie()
    try:
        cookie.load(raw_cookie)
    except Exception:
        return None
    morsel = cookie.get(COOKIE_NAME)
    if morsel and morsel.value:
        return morsel.value
    return None


def get_user_from_headers(headers: Dict[str, str]) -> Optional[Dict[str, Any]]:
    if not AUTH_REQUIRED:
        return None
    token = extract_session_token(headers)
    if not token:
        return None
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
    if not row:
        return None
    return {"id": int(row["id"]), "username": str(row["username"])}


def get_user_progress(user_id: int) -> List[str]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT exercise_id FROM progress WHERE user_id = ? ORDER BY passed_at ASC",
            (user_id,),
        ).fetchall()
    return [str(r["exercise_id"]) for r in rows]


def record_user_progress(user_id: int, exercise_id: str) -> None:
    if not exercise_id:
        return
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO progress (user_id, exercise_id, passed_at) VALUES (?, ?, ?)",
            (user_id, exercise_id, int(time.time())),
        )


def resolve_user_paths(user: Optional[Dict[str, Any]]) -> Tuple[Path, Path]:
    if AUTH_REQUIRED and user:
        user_home = USERS_DIR / user["username"]
        user_home.mkdir(parents=True, exist_ok=True)
        return user_home, user_home / "lab"
    return DEFAULT_HOME, DEFAULT_LAB_DIR


def make_session_cookie(token: str) -> str:
    return f"{COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={COOKIE_MAX_AGE}"


def clear_session_cookie() -> str:
    return f"{COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"


# ==============================================================================
# Lesson Loader
# ==============================================================================
def load_lessons() -> List[Dict[str, Any]]:
    lessons: List[Dict[str, Any]] = []
    loaded_names = set()

    def _load_file(path: Path, default_level: str) -> None:
        if not path.is_file():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        if not item.get("level"):
                            item["level"] = default_level
                        lessons.append(item)
        except Exception as exc:
            print(f"[warn] failed to load {path}: {exc}", flush=True)

    for filename, default_level in LESSON_FILE_DEFAULTS:
        loaded_names.add(filename)
        _load_file(LESSONS_DIR / filename, default_level)

    for extra_lesson_path in sorted(LESSONS_DIR.glob("lessons_*.json")):
        if extra_lesson_path.name in loaded_names:
            continue
        _load_file(extra_lesson_path, "intermediate")

    by_id: Dict[str, Dict[str, Any]] = {}
    for lesson in lessons:
        lid = lesson.get("id")
        if isinstance(lid, str):
            by_id[lid] = lesson

    for extra_path in sorted(LESSONS_DIR.glob("extra_exercises_*.json")):
        if not extra_path.is_file():
            continue
        try:
            extra_map = json.loads(extra_path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[warn] failed to load {extra_path}: {exc}", flush=True)
            continue
        if not isinstance(extra_map, dict):
            continue
        for lid, extra_list in extra_map.items():
            lesson = by_id.get(lid)
            if not lesson or not isinstance(extra_list, list):
                continue
            existing = lesson.get("exercises")
            if not isinstance(existing, list):
                existing = []
                lesson["exercises"] = existing
            seen_ids = {
                ex.get("id") for ex in existing if isinstance(ex, dict) and ex.get("id")
            }
            for ex in extra_list:
                if not isinstance(ex, dict):
                    continue
                ex_id = ex.get("id")
                if ex_id and ex_id in seen_ids:
                    continue
                existing.append(ex)
                if ex_id:
                    seen_ids.add(ex_id)

    lessons.sort(
        key=lambda item: (
            LEVEL_RANK.get(str(item.get("level", "intermediate")), 2),
            item.get("order", 9999),
        )
    )
    return lessons


def get_lesson_by_id(lesson_id: str) -> Optional[Dict[str, Any]]:
    for lesson in load_lessons():
        if lesson.get("id") == lesson_id:
            return lesson
    return None


def get_exercise_for_lesson(
    lesson: Dict[str, Any], exercise_id: str = ""
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Resolve an exercise object by exercise_id with backward-compatible fallback."""
    exercises = lesson.get("exercises")
    if isinstance(exercises, list) and exercises:
        if exercise_id:
            for ex in exercises:
                if isinstance(ex, dict) and ex.get("id") == exercise_id:
                    return ex, str(ex.get("id", ""))
            return None, exercise_id
        first = exercises[0]
        if isinstance(first, dict):
            return first, str(first.get("id", ""))
        return None, ""

    legacy = lesson.get("exercise")
    if isinstance(legacy, dict):
        legacy_id = str(legacy.get("id", ""))
        if not exercise_id or exercise_id == legacy_id:
            return legacy, legacy_id
    return None, exercise_id


async def run_init_lab(
    user_home: Path, user_lab: Path, reset_workspace: bool = False
) -> Tuple[bool, str]:
    user_home.mkdir(parents=True, exist_ok=True)
    cmd = ["bash", str(INIT_SCRIPT)]
    if reset_workspace:
        cmd.append("--reset-workspace")
    cmd.append(str(user_lab))
    env = os.environ.copy()
    env["HOME"] = str(user_home)
    env["LAB_DIR"] = str(user_lab)
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    return proc.returncode == 0, out.decode("utf-8", errors="replace").strip()


# ==============================================================================
# Minimal HTTP/1.1 Helpers
# ==============================================================================
async def read_http_request(
    reader: asyncio.StreamReader,
) -> Optional[Tuple[str, str, Dict[str, str], bytes]]:
    try:
        header_bytes = await reader.readuntil(b"\r\n\r\n")
    except (asyncio.IncompleteReadError, ConnectionError, asyncio.LimitOverrunError):
        return None

    lines = header_bytes.decode("iso-8859-1").split("\r\n")
    if not lines or not lines[0]:
        return None

    parts = lines[0].split(" ", 2)
    if len(parts) < 2:
        return None
    method, target = parts[0].upper(), parts[1]

    headers: Dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            key = k.strip().lower()
            val = v.strip()
            if key == "cookie" and key in headers:
                headers[key] = f"{headers[key]}; {val}"
            else:
                headers[key] = val

    body = b""
    content_length = int(headers.get("content-length", "0") or "0")
    if content_length > 0:
        if content_length > 2 * 1024 * 1024:
            return None
        try:
            body = await reader.readexactly(content_length)
        except (asyncio.IncompleteReadError, ConnectionError):
            return None

    return method, target, headers, body


def build_http_response(
    status_code: int,
    reason: str,
    body: bytes,
    content_type: str = "application/octet-stream",
    extra_headers: Optional[Dict[str, str]] = None,
) -> bytes:
    headers = {
        "Content-Type": content_type,
        "Content-Length": str(len(body)),
        "Connection": "close",
        "Cache-Control": "no-cache",
    }
    if extra_headers:
        headers.update(extra_headers)
    head = (
        f"HTTP/1.1 {status_code} {reason}\r\n"
        + "".join(f"{k}: {v}\r\n" for k, v in headers.items())
        + "\r\n"
    )
    return head.encode("iso-8859-1") + body


def json_response(
    status_code: int,
    reason: str,
    payload: Any,
    extra_headers: Optional[Dict[str, str]] = None,
) -> bytes:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return build_http_response(
        status_code,
        reason,
        raw,
        content_type="application/json; charset=utf-8",
        extra_headers=extra_headers,
    )


# ==============================================================================
# RFC 6455 WebSocket Framing
# ==============================================================================
def ws_encode_frame(payload: bytes, opcode: int = 0x1) -> bytes:
    length = len(payload)
    first_byte = 0x80 | (opcode & 0x0F)
    if length < 126:
        header = struct.pack("!BB", first_byte, length)
    elif length < 65536:
        header = struct.pack("!BBH", first_byte, 126, length)
    else:
        header = struct.pack("!BBQ", first_byte, 127, length)
    return header + payload


async def ws_send_json(writer: asyncio.StreamWriter, obj: Dict[str, Any]) -> None:
    if writer.is_closing():
        return
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    writer.write(ws_encode_frame(data, opcode=0x1))
    await writer.drain()


async def ws_read_message(
    reader: asyncio.StreamReader,
) -> Optional[Tuple[int, bytes]]:
    """Read a complete WebSocket message (handling fragmentation & control frames)."""
    fragments: List[bytes] = []
    msg_opcode: Optional[int] = None

    while True:
        try:
            hdr = await reader.readexactly(2)
        except (asyncio.IncompleteReadError, ConnectionError):
            return None

        b1, b2 = hdr[0], hdr[1]
        fin = (b1 & 0x80) != 0
        opcode = b1 & 0x0F
        masked = (b2 & 0x80) != 0
        payload_len = b2 & 0x7F

        if payload_len == 126:
            ext = await reader.readexactly(2)
            payload_len = struct.unpack("!H", ext)[0]
        elif payload_len == 127:
            ext = await reader.readexactly(8)
            payload_len = struct.unpack("!Q", ext)[0]

        if payload_len > 4 * 1024 * 1024:
            return None

        mask_key = b""
        if masked:
            mask_key = await reader.readexactly(4)

        payload = await reader.readexactly(payload_len) if payload_len > 0 else b""
        if masked and payload:
            payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))

        if opcode in (0x8, 0x9, 0xA):
            return opcode, payload

        if opcode != 0x0:
            msg_opcode = opcode
            fragments = [payload]
        else:
            fragments.append(payload)

        if fin:
            return (msg_opcode if msg_opcode is not None else 0x1), b"".join(fragments)


# ==============================================================================
# Live Bash PTY Session over WebSocket
# ==============================================================================
def set_pty_winsize(fd: int, rows: int, cols: int) -> None:
    rows = max(5, min(200, int(rows)))
    cols = max(20, min(400, int(cols)))
    winsize = struct.pack("HHHH", rows, cols, 0, 0)
    try:
        fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)
    except OSError:
        pass


def spawn_bash_pty(
    user_home: Path,
    user_lab: Path,
    prompt_user: str = "",
    cols: int = 100,
    rows: int = 30,
) -> Tuple[int, subprocess.Popen]:
    master_fd, slave_fd = pty.openpty()
    set_pty_winsize(slave_fd, rows, cols)

    env = os.environ.copy()
    env["HOME"] = str(user_home)
    env["LAB_DIR"] = str(user_lab)
    env["TERM"] = "xterm-256color"
    env["COLORTERM"] = "truecolor"
    env["LANG"] = "C.UTF-8"
    env["LC_ALL"] = "C.UTF-8"
    display_user = prompt_user if prompt_user else r"\u"
    env["PS1"] = rf"\[\e[1;32m\]{display_user}@lab\[\e[0m\]:\[\e[1;34m\]\w\[\e[0m\]\$ "

    def _setup_ctty() -> None:
        os.setsid()
        try:
            fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)
        except OSError:
            pass

    proc = subprocess.Popen(
        ["bash", "--login"],
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        cwd=str(user_lab),
        env=env,
        preexec_fn=_setup_ctty,
        close_fds=True,
    )
    os.close(slave_fd)
    os.set_blocking(master_fd, False)
    return master_fd, proc


async def handle_ws_terminal(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    headers: Dict[str, str],
    user: Optional[Dict[str, Any]],
) -> None:
    if AUTH_REQUIRED and not user:
        writer.write(json_response(401, "Unauthorized", {"error": "请先登录"}))
        await writer.drain()
        return

    ws_key = headers.get("sec-websocket-key")
    if not ws_key:
        writer.write(build_http_response(400, "Bad Request", b"Missing Sec-WebSocket-Key"))
        await writer.drain()
        return

    accept_val = base64.b64encode(
        hashlib.sha1((ws_key + WS_GUID).encode("ascii")).digest()
    ).decode("ascii")

    handshake = (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {accept_val}\r\n"
        "\r\n"
    )
    writer.write(handshake.encode("ascii"))
    await writer.drain()

    user_home, user_lab = resolve_user_paths(user)
    if not user_lab.is_dir():
        await run_init_lab(user_home, user_lab, reset_workspace=False)

    prompt_user = user["username"] if user else ""
    master_fd, proc = spawn_bash_pty(user_home, user_lab, prompt_user=prompt_user)
    loop = asyncio.get_running_loop()
    out_queue: asyncio.Queue[Optional[bytes]] = asyncio.Queue()

    def on_pty_readable() -> None:
        try:
            chunk = os.read(master_fd, 4096)
            if chunk:
                out_queue.put_nowait(chunk)
            else:
                out_queue.put_nowait(None)
        except BlockingIOError:
            pass
        except OSError:
            out_queue.put_nowait(None)

    loop.add_reader(master_fd, on_pty_readable)

    async def pump_pty_to_ws() -> None:
        try:
            while True:
                chunk = await out_queue.get()
                if chunk is None:
                    break
                text = chunk.decode("utf-8", errors="replace")
                await ws_send_json(writer, {"type": "output", "data": text})
        except (ConnectionError, OSError, asyncio.CancelledError):
            pass

    pump_task = asyncio.create_task(pump_pty_to_ws())

    try:
        await ws_send_json(
            writer,
            {"type": "ready", "message": f"Bash 终端已就绪 ({user_lab})"},
        )

        while True:
            msg = await ws_read_message(reader)
            if msg is None:
                break
            opcode, payload = msg

            if opcode == 0x8:
                try:
                    writer.write(ws_encode_frame(b"", opcode=0x8))
                    await writer.drain()
                except Exception:
                    pass
                break
            elif opcode == 0x9:
                writer.write(ws_encode_frame(payload, opcode=0xA))
                await writer.drain()
                continue
            elif opcode == 0xA:
                continue
            elif opcode != 0x1:
                continue

            try:
                event = json.loads(payload.decode("utf-8", errors="replace"))
            except json.JSONDecodeError:
                continue

            ev_type = event.get("type")
            if ev_type == "input":
                raw = str(event.get("data", "")).encode("utf-8")
                if raw:
                    try:
                        os.write(master_fd, raw)
                    except OSError:
                        break
            elif ev_type == "resize":
                cols = event.get("cols", 100)
                rows = event.get("rows", 30)
                set_pty_winsize(master_fd, rows, cols)
                try:
                    os.killpg(proc.pid, signal.SIGWINCH)
                except OSError:
                    pass
            elif ev_type == "prepare_lesson":
                lesson_id = str(event.get("lesson_id", ""))
                lesson = get_lesson_by_id(lesson_id)
                # Option 1: restore official sample files while preserving user's workspace/
                await run_init_lab(user_home, user_lab, reset_workspace=False)
                if lesson:
                    setup_cmds = lesson.get("setup_commands") or []
                    title = lesson.get("title", lesson_id)
                    lines = ["clear"]
                    lines.extend(str(c) for c in setup_cmds)
                    lines.append(
                        "printf '\\033[1;32m✨ 本课环境已自动就绪：%s\\033[0m\\n' "
                        + shlex.quote(str(title))
                    )
                    try:
                        os.write(master_fd, b"\x03")
                        await asyncio.sleep(0.05)
                        os.write(master_fd, ("\n".join(lines) + "\n").encode("utf-8"))
                    except OSError:
                        break
            elif ev_type == "prepare_exercise":
                lesson_id = str(event.get("lesson_id", ""))
                exercise_id = str(event.get("exercise_id", ""))
                lesson = get_lesson_by_id(lesson_id)
                if lesson:
                    ex, resolved_ex_id = get_exercise_for_lesson(lesson, exercise_id)
                    ex_cmds = (ex.get("setup_commands") or []) if ex else []
                    if ex_cmds:
                        if not user_lab.is_dir():
                            await run_init_lab(user_home, user_lab, reset_workspace=False)
                        ex_title = (
                            (ex.get("title") or resolved_ex_id or exercise_id)
                            if ex
                            else exercise_id
                        )
                        lines = [str(c) for c in ex_cmds]
                        lines.append(
                            "printf '\\033[1;36m🔧 本题环境已就绪：%s\\033[0m\\n' "
                            + shlex.quote(str(ex_title))
                        )
                        try:
                            os.write(master_fd, b"\x03")
                            await asyncio.sleep(0.05)
                            os.write(master_fd, ("\n".join(lines) + "\n").encode("utf-8"))
                        except OSError:
                            break
    finally:
        loop.remove_reader(master_fd)
        pump_task.cancel()
        try:
            await pump_task
        except asyncio.CancelledError:
            pass
        try:
            os.close(master_fd)
        except OSError:
            pass
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGHUP)
            except OSError:
                pass
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                try:
                    proc.kill()
                    proc.wait(timeout=1.0)
                except Exception:
                    pass


# ==============================================================================
# Main Connection Router
# ==============================================================================
async def handle_client(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter
) -> None:
    try:
        req = await read_http_request(reader)
        if req is None:
            return
        method, target, headers, body = req
        parsed = urlsplit(target)
        path = unquote(parsed.path)
        user = get_user_from_headers(headers)

        # WebSocket upgrade
        if path == "/ws/terminal" and headers.get("upgrade", "").lower() == "websocket":
            await handle_ws_terminal(reader, writer, headers, user)
            return

        # Auth API routes (always accessible)
        if method == "GET" and path == "/api/auth/me":
            progress = get_user_progress(user["id"]) if user else []
            writer.write(
                json_response(
                    200,
                    "OK",
                    {
                        "auth_required": AUTH_REQUIRED,
                        "authenticated": bool(user),
                        "user": user,
                        "progress": progress,
                    },
                )
            )
            await writer.drain()
            return

        if method == "POST" and path == "/api/auth/register":
            if not AUTH_REQUIRED:
                writer.write(
                    json_response(400, "Bad Request", {"error": "当前为单人模式，无需注册"})
                )
                await writer.drain()
                return
            try:
                payload = json.loads(body.decode("utf-8")) if body else {}
            except json.JSONDecodeError:
                writer.write(json_response(400, "Bad Request", {"error": "请求格式无效"}))
                await writer.drain()
                return

            username = str(payload.get("username", "")).strip()
            password = str(payload.get("password", ""))
            invite = str(payload.get("invite_code", "")).strip()

            if not hmac.compare_digest(invite, INVITE_CODE):
                writer.write(
                    json_response(
                        403, "Forbidden", {"error": "邀请码错误，请联系管理员获取正确邀请码"}
                    )
                )
                await writer.drain()
                return

            if not USERNAME_RE.fullmatch(username):
                writer.write(
                    json_response(
                        400,
                        "Bad Request",
                        {"error": "用户名需为 2-24 位字母、数字、下划线或短横线"},
                    )
                )
                await writer.drain()
                return

            if len(password) < 6:
                writer.write(
                    json_response(400, "Bad Request", {"error": "密码长度至少 6 位"})
                )
                await writer.drain()
                return

            pw_hash = hash_password(password)
            now = int(time.time())
            try:
                with get_db() as conn:
                    cur = conn.execute(
                        "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                        (username, pw_hash, now),
                    )
                    uid = int(cur.lastrowid)
                    token = secrets.token_urlsafe(32)
                    conn.execute(
                        "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                        (token, uid, now),
                    )
            except sqlite3.IntegrityError:
                writer.write(
                    json_response(409, "Conflict", {"error": "该用户名已被注册，请换一个或直接登录"})
                )
                await writer.drain()
                return

            new_user = {"id": uid, "username": username}
            u_home, u_lab = resolve_user_paths(new_user)
            await run_init_lab(u_home, u_lab, reset_workspace=False)

            writer.write(
                json_response(
                    200,
                    "OK",
                    {"ok": True, "user": new_user, "progress": []},
                    extra_headers={"Set-Cookie": make_session_cookie(token)},
                )
            )
            await writer.drain()
            return

        if method == "POST" and path == "/api/auth/login":
            if not AUTH_REQUIRED:
                writer.write(
                    json_response(400, "Bad Request", {"error": "当前为单人模式，无需登录"})
                )
                await writer.drain()
                return
            try:
                payload = json.loads(body.decode("utf-8")) if body else {}
            except json.JSONDecodeError:
                writer.write(json_response(400, "Bad Request", {"error": "请求格式无效"}))
                await writer.drain()
                return

            username = str(payload.get("username", "")).strip()
            password = str(payload.get("password", ""))

            with get_db() as conn:
                row = conn.execute(
                    "SELECT id, username, password_hash FROM users WHERE username = ?",
                    (username,),
                ).fetchone()

            if not row or not verify_password(password, str(row["password_hash"])):
                writer.write(
                    json_response(401, "Unauthorized", {"error": "用户名或密码错误"})
                )
                await writer.drain()
                return

            uid = int(row["id"])
            token = secrets.token_urlsafe(32)
            with get_db() as conn:
                conn.execute(
                    "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                    (token, uid, int(time.time())),
                )

            logged_user = {"id": uid, "username": str(row["username"])}
            u_home, u_lab = resolve_user_paths(logged_user)
            if not u_lab.is_dir():
                await run_init_lab(u_home, u_lab, reset_workspace=False)

            progress = get_user_progress(uid)
            writer.write(
                json_response(
                    200,
                    "OK",
                    {"ok": True, "user": logged_user, "progress": progress},
                    extra_headers={"Set-Cookie": make_session_cookie(token)},
                )
            )
            await writer.drain()
            return

        if method == "POST" and path == "/api/auth/logout":
            token = extract_session_token(headers)
            if AUTH_REQUIRED and token:
                with get_db() as conn:
                    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            writer.write(
                json_response(
                    200,
                    "OK",
                    {"ok": True},
                    extra_headers={"Set-Cookie": clear_session_cookie()},
                )
            )
            await writer.drain()
            return

        if method == "GET" and path == "/api/progress":
            if AUTH_REQUIRED and not user:
                writer.write(json_response(401, "Unauthorized", {"error": "请先登录"}))
                await writer.drain()
                return
            passed = get_user_progress(user["id"]) if user else []
            writer.write(json_response(200, "OK", {"passed": passed}))
            await writer.drain()
            return

        # Public lessons API
        if method == "GET" and path == "/api/lessons":
            writer.write(json_response(200, "OK", {"lessons": load_lessons()}))
            await writer.drain()
            return

        # Protected lab/verify routes
        if method == "POST" and path == "/api/init-lab":
            if AUTH_REQUIRED and not user:
                writer.write(json_response(401, "Unauthorized", {"error": "请先登录"}))
                await writer.drain()
                return
            reset_ws = False
            if body:
                try:
                    payload = json.loads(body.decode("utf-8"))
                    reset_ws = bool(payload.get("reset_workspace", False))
                except Exception:
                    pass
            u_home, u_lab = resolve_user_paths(user)
            ok, msg = await run_init_lab(u_home, u_lab, reset_workspace=reset_ws)
            writer.write(
                json_response(
                    200 if ok else 500,
                    "OK" if ok else "Internal Server Error",
                    {"ok": ok, "lab_dir": str(u_lab), "message": msg},
                )
            )
            await writer.drain()
            return

        if method == "POST" and path == "/api/verify":
            if AUTH_REQUIRED and not user:
                writer.write(json_response(401, "Unauthorized", {"error": "请先登录"}))
                await writer.drain()
                return
            try:
                payload = json.loads(body.decode("utf-8")) if body else {}
            except json.JSONDecodeError:
                writer.write(json_response(400, "Bad Request", {"error": "Invalid JSON"}))
                await writer.drain()
                return

            lesson_id = str(payload.get("lesson_id", ""))
            exercise_id = str(payload.get("exercise_id", ""))
            lesson = get_lesson_by_id(lesson_id)
            if not lesson:
                writer.write(
                    json_response(404, "Not Found", {"error": f"Unknown lesson_id: {lesson_id}"})
                )
                await writer.drain()
                return

            exercise, resolved_ex_id = get_exercise_for_lesson(lesson, exercise_id)
            if exercise is None:
                writer.write(
                    json_response(
                        404,
                        "Not Found",
                        {"error": f"Unknown exercise_id: {exercise_id} in lesson {lesson_id}"},
                    )
                )
                await writer.drain()
                return

            verify_cmd = str(exercise.get("verify_cmd", "")).strip()
            hint = str(exercise.get("hint", ""))
            if not verify_cmd:
                if user and resolved_ex_id:
                    record_user_progress(user["id"], resolved_ex_id)
                writer.write(
                    json_response(
                        200,
                        "OK",
                        {
                            "passed": True,
                            "output": "No verify_cmd defined.",
                            "hint": hint,
                            "lesson_id": lesson_id,
                            "exercise_id": resolved_ex_id,
                        },
                    )
                )
                await writer.drain()
                return

            u_home, u_lab = resolve_user_paths(user)
            if not u_lab.is_dir():
                await run_init_lab(u_home, u_lab, reset_workspace=False)

            env = os.environ.copy()
            env["HOME"] = str(u_home)
            env["LAB_DIR"] = str(u_lab)
            env["LANG"] = "C.UTF-8"
            env["LC_ALL"] = "C.UTF-8"

            proc = await asyncio.create_subprocess_exec(
                "bash",
                "-lc",
                verify_cmd,
                cwd=str(u_lab),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            try:
                out_bytes, _ = await asyncio.wait_for(proc.communicate(), timeout=15.0)
                passed = proc.returncode == 0
                output = out_bytes.decode("utf-8", errors="replace").strip()
            except asyncio.TimeoutError:
                proc.kill()
                await proc.communicate()
                passed = False
                output = "Verification timed out after 15 seconds."

            if passed and user and resolved_ex_id:
                record_user_progress(user["id"], resolved_ex_id)

            writer.write(
                json_response(
                    200,
                    "OK",
                    {
                        "passed": passed,
                        "output": output,
                        "hint": hint,
                        "lesson_id": lesson_id,
                        "exercise_id": resolved_ex_id,
                    },
                )
            )
            await writer.drain()
            return

        # Static file serving from ./web/
        if method in ("GET", "HEAD"):
            rel_path = "index.html" if path in ("", "/") else path.lstrip("/")
            try:
                file_path = (WEB_DIR / rel_path).resolve()
                file_path.relative_to(WEB_DIR.resolve())
            except ValueError:
                writer.write(build_http_response(403, "Forbidden", b"Forbidden"))
                await writer.drain()
                return

            if file_path.is_file():
                ctype, _ = mimetypes.guess_type(str(file_path))
                if not ctype:
                    ctype = "application/octet-stream"
                if ctype.startswith("text/") or ctype in (
                    "application/javascript",
                    "application/json",
                ):
                    ctype = f"{ctype}; charset=utf-8"
                data = file_path.read_bytes()
                if method == "HEAD":
                    writer.write(build_http_response(200, "OK", b"", content_type=ctype))
                else:
                    writer.write(build_http_response(200, "OK", data, content_type=ctype))
                await writer.drain()
                return

        writer.write(build_http_response(404, "Not Found", b"Not Found", content_type="text/plain"))
        await writer.drain()
    except Exception as exc:
        print(f"[error] request handler: {exc}", flush=True)
    finally:
        if not writer.is_closing():
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass


async def run_server(host: str, port: int) -> None:
    if AUTH_REQUIRED:
        init_db()
    else:
        await run_init_lab(DEFAULT_HOME, DEFAULT_LAB_DIR, reset_workspace=False)

    server = await asyncio.start_server(handle_client, host=host, port=port)
    addrs = ", ".join(str(sock.getsockname()) for sock in (server.sockets or []))
    mode = f"MULTI-USER (SQLite: {DB_PATH})" if AUTH_REQUIRED else f"SINGLE-USER (Lab: {DEFAULT_LAB_DIR})"
    print(f"==> Shell Playground listening on http://localhost:{port} (bound {addrs})", flush=True)
    print(f"    Mode: {mode}", flush=True)
    async with server:
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Shell Playground Server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    args = parser.parse_args()

    try:
        asyncio.run(run_server(args.host, args.port))
    except KeyboardInterrupt:
        print("\n==> Server stopped.", flush=True)


if __name__ == "__main__":
    main()
