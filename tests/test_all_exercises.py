#!/usr/bin/env python3
"""
End-to-end CI test runner for Shell Playground (Python 3 stdlib only).

Verifies:
  1. Schema integrity across all 3 tracks (beginner, intermediate, advanced):
     default thresholds: 35 lessons, 410 globally unique exercises.
  2. Live server startup on an ephemeral port (default 18765).
  3. All loaded exercises pass (lesson setup + exercise setup + solution -> POST /api/verify).
  4. Clean teardown of the ephemeral server and any temporary background sleep processes.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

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


def validate_schema(
    lessons: List[Dict[str, Any]],
    min_lessons: int,
    min_exercises: int,
) -> Tuple[int, int, Dict[str, Tuple[int, int]]]:
    if len(lessons) < min_lessons:
        raise AssertionError(f"Expected at least {min_lessons} lessons, got {len(lessons)}")

    seen_lesson_ids = set()
    seen_ex_ids = set()
    total_exercises = 0
    level_lessons: Dict[str, int] = defaultdict(int)
    level_exercises: Dict[str, int] = defaultdict(int)

    for lesson in lessons:
        lid = lesson.get("id")
        level = str(lesson.get("level", "intermediate"))
        if not lid or lid in seen_lesson_ids:
            raise AssertionError(f"Missing or duplicate lesson id: {lid}")
        seen_lesson_ids.add(lid)
        level_lessons[level] += 1

        exercises = lesson.get("exercises")
        if not isinstance(exercises, list) or len(exercises) == 0:
            raise AssertionError(f"Lesson {lid} must have a non-empty exercises list")

        for ex in exercises:
            for field in REQUIRED_EXERCISE_FIELDS:
                if field not in ex or ex[field] is None or str(ex[field]).strip() == "":
                    raise AssertionError(
                        f"Exercise {ex.get('id')} in {lid} missing field '{field}'"
                    )
            eid = ex["id"]
            if eid in seen_ex_ids:
                raise AssertionError(f"Duplicate exercise id: {eid}")
            seen_ex_ids.add(eid)
            total_exercises += 1
            level_exercises[level] += 1

    if total_exercises < min_exercises:
        raise AssertionError(
            f"Expected at least {min_exercises} total exercises, got {total_exercises}"
        )

    per_level = {
        lvl: (level_lessons[lvl], level_exercises[lvl])
        for lvl in ("beginner", "intermediate", "advanced")
        if level_lessons[lvl] > 0
    }
    for lvl in level_lessons:
        if lvl not in per_level:
            per_level[lvl] = (level_lessons[lvl], level_exercises[lvl])

    return len(lessons), total_exercises, per_level


def run_tests(port: int, min_lessons: int, min_exercises: int) -> int:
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
    level_pass_counts: Dict[str, int] = defaultdict(int)
    level_total_counts: Dict[str, int] = defaultdict(int)
    t0 = time.monotonic()

    try:
        wait_for_server(base_url)
        data = http_get_json(f"{base_url}/api/lessons")
        lessons = data.get("lessons", [])
        n_lessons, n_exercises, per_level = validate_schema(
            lessons, min_lessons=min_lessons, min_exercises=min_exercises
        )
        level_summary = ", ".join(
            f"{lvl}={cnt_l} lessons/{cnt_e} ex" for lvl, (cnt_l, cnt_e) in per_level.items()
        )
        print(
            f"==> Schema OK: {n_lessons} lessons, {n_exercises} unique exercises ({level_summary})",
            flush=True,
        )

        env = os.environ.copy()
        env["LANG"] = "C.UTF-8"
        env["LC_ALL"] = "C.UTF-8"

        for lesson in lessons:
            lid = lesson["id"]
            level = str(lesson.get("level", "intermediate"))
            lesson_setup = [str(c) for c in (lesson.get("setup_commands") or [])]
            exercises = lesson["exercises"]
            lesson_pass = 0

            for ex in exercises:
                total_count += 1
                level_total_counts[level] += 1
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
                    msg = (
                        f"{lid}/{eid}: solution failed (rc={sol_res.returncode}): "
                        f"{sol_res.stdout.strip()[:160]}"
                    )
                    failures.append(msg)
                    continue

                ver_res = http_post_json(
                    f"{base_url}/api/verify",
                    {"lesson_id": lid, "exercise_id": eid},
                )
                if ver_res.get("passed") is True:
                    passed_count += 1
                    lesson_pass += 1
                    level_pass_counts[level] += 1
                else:
                    msg = (
                        f"{lid}/{eid}: verify failed: "
                        f"{str(ver_res.get('output', '')).strip()[:160]}"
                    )
                    failures.append(msg)

            status_tag = "PASS" if lesson_pass == len(exercises) else "FAIL"
            print(
                f"  [{status_tag}] [{level:<12}] {lesson['order']:02d} {lid:<22} "
                f"({lesson_pass}/{len(exercises)})",
                flush=True,
            )

    finally:
        subprocess.run(
            ["pkill", "-f", "^sleep 120$"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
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
    print("=" * 68)
    for lvl in ("beginner", "intermediate", "advanced"):
        if level_total_counts[lvl] > 0:
            print(
                f"  Track {lvl:<12}: {level_pass_counts[lvl]:3d} / {level_total_counts[lvl]:3d} PASSED"
            )
    print(f"Total Result: {passed_count} / {total_count} exercises PASSED in {elapsed:.1f}s")
    print("=" * 68)

    if failures:
        print("\nFailures:")
        for f in failures:
            print(f"  - {f}")
        return 1

    return 0 if (passed_count == total_count and total_count >= min_exercises) else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Run all Shell Playground exercise tests")
    parser.add_argument(
        "--port", type=int, default=18765, help="Ephemeral test port (default: 18765)"
    )
    parser.add_argument(
        "--min-lessons",
        type=int,
        default=35,
        help="Minimum expected lessons count (default: 35)",
    )
    parser.add_argument(
        "--min-exercises",
        type=int,
        default=410,
        help="Minimum expected exercises count (default: 410)",
    )
    args = parser.parse_args()
    sys.exit(run_tests(args.port, args.min_lessons, args.min_exercises))


if __name__ == "__main__":
    main()
