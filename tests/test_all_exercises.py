#!/usr/bin/env python3
"""
End-to-end CI test runner for Shell Playground (Python 3 stdlib only).

Verifies:
  1. Schema integrity: 15 lessons x 14 exercises = 210 globally unique exercises.
  2. Live server startup on an ephemeral port (default 18765).
  3. All 210 exercises pass (lesson setup + exercise setup + solution -> POST /api/verify).
  4. Clean teardown of the ephemeral server and any temporary background sleep processes.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

APP_ROOT = Path(__file__).resolve().parent.parent
SERVER_PY = APP_ROOT / "server.py"
INIT_SCRIPT = APP_ROOT / "scripts" / "init_lab_data.sh"

REQUIRED_EXERCISE_FIELDS = (
    "id",
    "title",
    "difficulty",
    "prompt",
    "expected",
    "hint",
    "solution",
    "verify_cmd",
)


def http_get_json(url: str, timeout: float = 10.0) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        if resp.status != 200:
            raise RuntimeError(f"GET {url} returned HTTP {resp.status}")
        return json.loads(resp.read().decode("utf-8"))


def http_post_json(url: str, payload: Dict[str, Any], timeout: float = 20.0) -> Any:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            raise RuntimeError(f"POST {url} returned HTTP {resp.status}")
        return json.loads(resp.read().decode("utf-8"))


def wait_for_server(base_url: str, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    last_err: Exception = RuntimeError("server did not start")
    while time.monotonic() < deadline:
        try:
            http_get_json(f"{base_url}/api/lessons", timeout=2.0)
            return
        except Exception as exc:
            last_err = exc
            time.sleep(0.2)
    raise RuntimeError(f"Server failed to become ready at {base_url}: {last_err}")


def validate_schema(lessons: List[Dict[str, Any]]) -> None:
    if len(lessons) != 15:
        raise AssertionError(f"Expected 15 lessons, got {len(lessons)}")

    orders = [lesson.get("order") for lesson in lessons]
    if orders != list(range(1, 16)):
        raise AssertionError(f"Lesson orders must be 1..15, got {orders}")

    seen_lesson_ids = set()
    seen_ex_ids = set()
    total_exercises = 0

    for lesson in lessons:
        lid = lesson.get("id")
        if not lid or lid in seen_lesson_ids:
            raise AssertionError(f"Missing or duplicate lesson id: {lid}")
        seen_lesson_ids.add(lid)

        exercises = lesson.get("exercises")
        if not isinstance(exercises, list) or len(exercises) != 14:
            got = len(exercises) if isinstance(exercises, list) else type(exercises).__name__
            raise AssertionError(f"Lesson {lid} must have 14 exercises, got {got}")

        for ex in exercises:
            for field in REQUIRED_EXERCISE_FIELDS:
                if field not in ex or ex[field] is None or str(ex[field]).strip() == "":
                    raise AssertionError(f"Exercise {ex.get('id')} in {lid} missing field '{field}'")
            eid = ex["id"]
            if eid in seen_ex_ids:
                raise AssertionError(f"Duplicate exercise id: {eid}")
            seen_ex_ids.add(eid)
            total_exercises += 1

    if total_exercises != 210:
        raise AssertionError(f"Expected 210 total exercises, got {total_exercises}")


def run_tests(port: int) -> int:
    base_url = f"http://127.0.0.1:{port}"
    print(f"==> Initializing lab data via {INIT_SCRIPT.name} ...", flush=True)
    subprocess.run(["bash", str(INIT_SCRIPT), "--reset-workspace"], check=True)

    print(f"==> Starting ephemeral server on port {port} ...", flush=True)
    srv_proc = subprocess.Popen(
        [sys.executable, str(SERVER_PY), "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    failures: List[str] = []
    passed_count = 0
    total_count = 0
    t0 = time.monotonic()

    try:
        wait_for_server(base_url)
        data = http_get_json(f"{base_url}/api/lessons")
        lessons = data.get("lessons", [])
        validate_schema(lessons)
        print("==> Schema OK: 15 lessons x 14 exercises = 210 unique exercises", flush=True)

        env = os.environ.copy()
        env["LANG"] = "C.UTF-8"
        env["LC_ALL"] = "C.UTF-8"

        for lesson in lessons:
            lid = lesson["id"]
            lesson_setup = [str(c) for c in (lesson.get("setup_commands") or [])]
            lesson_pass = 0

            for ex in lesson["exercises"]:
                total_count += 1
                eid = ex["id"]
                ex_setup = [str(c) for c in (ex.get("setup_commands") or [])]
                solution = str(ex["solution"])

                script = "\n".join(lesson_setup + ex_setup + [solution])
                sol_res = subprocess.run(
                    ["bash", "-lc", script],
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    timeout=20,
                )
                if sol_res.returncode != 0:
                    msg = f"{lid}/{eid}: solution failed (rc={sol_res.returncode}): {sol_res.stdout.strip()[:160]}"
                    failures.append(msg)
                    continue

                ver_res = http_post_json(
                    f"{base_url}/api/verify",
                    {"lesson_id": lid, "exercise_id": eid},
                )
                if ver_res.get("passed") is True:
                    passed_count += 1
                    lesson_pass += 1
                else:
                    msg = f"{lid}/{eid}: verify failed: {str(ver_res.get('output', '')).strip()[:160]}"
                    failures.append(msg)

            status_tag = "PASS" if lesson_pass == 14 else "FAIL"
            print(f"  [{status_tag}] {lesson['order']:02d} {lid:<18} ({lesson_pass}/14)", flush=True)

    finally:
        # Clean up any temporary background sleep processes from m4-process-port
        subprocess.run(["pkill", "-f", "^sleep 120$"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if srv_proc.poll() is None:
            try:
                os.killpg(srv_proc.pid, signal.SIGTERM)
                srv_proc.wait(timeout=3)
            except Exception:
                try:
                    os.killpg(srv_proc.pid, signal.SIGKILL)
                except Exception:
                    pass
                srv_proc.kill()
                srv_proc.wait(timeout=2)

    elapsed = time.monotonic() - t0
    print("=" * 60)
    print(f"Result: {passed_count} / {total_count} exercises PASSED in {elapsed:.1f}s")
    print("=" * 60)

    if failures:
        print("\nFailures:")
        for f in failures:
            print(f"  - {f}")
        return 1

    return 0 if passed_count == 210 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Run all 210 Shell Playground exercise tests")
    parser.add_argument("--port", type=int, default=18765, help="Ephemeral test port (default: 18765)")
    args = parser.parse_args()
    sys.exit(run_tests(args.port))


if __name__ == "__main__":
    main()
