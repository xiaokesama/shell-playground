#!/usr/bin/env python3
"""
Interactive Shell Learning Playground Server (Python 3 stdlib only).

Runs inside WSL2 Ubuntu-24.04 and serves:
  - Static frontend from ./web/
  - REST API: GET /api/lessons, POST /api/init-lab, POST /api/verify
  - RFC 6455 WebSocket: GET /ws/terminal backed by a real interactive Bash PTY
"""

import argparse
import asyncio
import base64
import fcntl
import hashlib
import json
import mimetypes
import os
import pty
import shlex
import signal
import struct
import subprocess
import termios
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlsplit

APP_ROOT = Path(__file__).resolve().parent
WEB_DIR = APP_ROOT / "web"
DATA_DIR = APP_ROOT / "data"
INIT_SCRIPT = APP_ROOT / "scripts" / "init_lab_data.sh"
LAB_DIR = Path(os.environ.get("LAB_DIR", str(Path.home() / "shell-interactive-lab")))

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
        _load_file(DATA_DIR / filename, default_level)

    for extra_lesson_path in sorted(DATA_DIR.glob("lessons_*.json")):
        if extra_lesson_path.name in loaded_names:
            continue
        _load_file(extra_lesson_path, "intermediate")

    by_id: Dict[str, Dict[str, Any]] = {}
    for lesson in lessons:
        lid = lesson.get("id")
        if isinstance(lid, str):
            by_id[lid] = lesson

    for extra_path in sorted(DATA_DIR.glob("extra_exercises_*.json")):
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


async def run_init_lab(reset_workspace: bool = False) -> Tuple[bool, str]:
    cmd = ["bash", str(INIT_SCRIPT)]
    if reset_workspace:
        cmd.append("--reset-workspace")
    cmd.append(str(LAB_DIR))
    proc = await asyncio.create_subprocess_exec(
        *cmd,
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
            headers[k.strip().lower()] = v.strip()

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
    head = f"HTTP/1.1 {status_code} {reason}\r\n" + "".join(
        f"{k}: {v}\r\n" for k, v in headers.items()
    ) + "\r\n"
    return head.encode("iso-8859-1") + body


def json_response(status_code: int, reason: str, payload: Any) -> bytes:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return build_http_response(
        status_code,
        reason,
        raw,
        content_type="application/json; charset=utf-8",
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

        # Control frames (close, ping, pong) are never fragmented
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


def spawn_bash_pty(cwd: Path, cols: int = 100, rows: int = 30) -> Tuple[int, subprocess.Popen]:
    master_fd, slave_fd = pty.openpty()
    set_pty_winsize(slave_fd, rows, cols)

    env = os.environ.copy()
    env["TERM"] = "xterm-256color"
    env["COLORTERM"] = "truecolor"
    env["LANG"] = "C.UTF-8"
    env["LC_ALL"] = "C.UTF-8"
    env["LAB_DIR"] = str(cwd)
    env["PS1"] = r"\[\e[1;32m\]\u@wsl\[\e[0m\]:\[\e[1;34m\]\w\[\e[0m\]\$ "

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
        cwd=str(cwd),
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
) -> None:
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

    if not LAB_DIR.is_dir():
        await run_init_lab(reset_workspace=False)

    master_fd, proc = spawn_bash_pty(LAB_DIR)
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
            {"type": "ready", "message": f"WSL2 Bash 终端已就绪 ({LAB_DIR})"},
        )

        while True:
            msg = await ws_read_message(reader)
            if msg is None:
                break
            opcode, payload = msg

            if opcode == 0x8:  # Close
                try:
                    writer.write(ws_encode_frame(b"", opcode=0x8))
                    await writer.drain()
                except Exception:
                    pass
                break
            elif opcode == 0x9:  # Ping -> Pong
                writer.write(ws_encode_frame(payload, opcode=0xA))
                await writer.drain()
                continue
            elif opcode == 0xA:  # Pong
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
                await run_init_lab(reset_workspace=False)
                if lesson:
                    setup_cmds = lesson.get("setup_commands") or []
                    title = lesson.get("title", lesson_id)
                    lines = ["clear"]
                    lines.extend(str(c) for c in setup_cmds)
                    lines.append(
                        "printf '\\033[1;32m✨ 本课环境已自动就绪：%s\\033[0m\\n' "
                        + shlex.quote(str(title))
                    )
                    # Cancel any half-typed input line first with Ctrl+C, then run setup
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
                        if not LAB_DIR.is_dir():
                            await run_init_lab(reset_workspace=False)
                        ex_title = (ex.get("title") or resolved_ex_id or exercise_id) if ex else exercise_id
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

        # WebSocket upgrade
        if path == "/ws/terminal" and headers.get("upgrade", "").lower() == "websocket":
            await handle_ws_terminal(reader, writer, headers)
            return

        # API routes
        if method == "GET" and path == "/api/lessons":
            writer.write(json_response(200, "OK", {"lessons": load_lessons()}))
            await writer.drain()
            return

        if method == "POST" and path == "/api/init-lab":
            reset_ws = False
            if body:
                try:
                    payload = json.loads(body.decode("utf-8"))
                    reset_ws = bool(payload.get("reset_workspace", False))
                except Exception:
                    pass
            ok, msg = await run_init_lab(reset_workspace=reset_ws)
            writer.write(
                json_response(
                    200 if ok else 500,
                    "OK" if ok else "Internal Server Error",
                    {"ok": ok, "lab_dir": str(LAB_DIR), "message": msg},
                )
            )
            await writer.drain()
            return

        if method == "POST" and path == "/api/verify":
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

            if not LAB_DIR.is_dir():
                await run_init_lab(reset_workspace=False)

            env = os.environ.copy()
            env["LAB_DIR"] = str(LAB_DIR)
            env["LANG"] = "C.UTF-8"
            env["LC_ALL"] = "C.UTF-8"

            proc = await asyncio.create_subprocess_exec(
                "bash",
                "-lc",
                verify_cmd,
                cwd=str(LAB_DIR),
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
                if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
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
    await run_init_lab(reset_workspace=False)
    server = await asyncio.start_server(handle_client, host=host, port=port)
    addrs = ", ".join(str(sock.getsockname()) for sock in (server.sockets or []))
    print(f"==> Shell Interactive Playground listening on http://localhost:{port} (bound {addrs})", flush=True)
    print(f"    Lab directory: {LAB_DIR}", flush=True)
    async with server:
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Interactive Shell Learning Playground Server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    args = parser.parse_args()

    try:
        asyncio.run(run_server(args.host, args.port))
    except KeyboardInterrupt:
        print("\n==> Server stopped.", flush=True)


if __name__ == "__main__":
    main()
