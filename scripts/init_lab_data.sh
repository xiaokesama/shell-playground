#!/usr/bin/env bash
# ==============================================================================
# Interactive Shell Learning Playground — Lab Data Initializer (Idempotent)
# ==============================================================================
# Usage:
#   ./scripts/init_lab_data.sh [LAB_DIR]
#   ./scripts/init_lab_data.sh --reset-workspace [LAB_DIR]
# ==============================================================================

set -Eeuo pipefail

RESET_WORKSPACE=0
CUSTOM_DIR=""

while (($# > 0)); do
  case "$1" in
    --reset-workspace)
      RESET_WORKSPACE=1
      shift
      ;;
    -h|--help)
      printf 'Usage: %s [--reset-workspace] [LAB_DIR]\n' "$0"
      exit 0
      ;;
    *)
      CUSTOM_DIR="$1"
      shift
      ;;
  esac
done

LAB_DIR="${CUSTOM_DIR:-${LAB_DIR:-$HOME/shell-interactive-lab}}"

case "$LAB_DIR" in
  ""|"/"|"/home"|"/root"|"$HOME")
    printf 'Error: unsafe LAB_DIR: %q\n' "$LAB_DIR" >&2
    exit 1
    ;;
esac

mkdir -p -- \
  "$LAB_DIR/logs" \
  "$LAB_DIR/configs" \
  "$LAB_DIR/data" \
  "$LAB_DIR/files/logs" \
  "$LAB_DIR/files/notes" \
  "$LAB_DIR/files/cache" \
  "$LAB_DIR/workspace"

if ((RESET_WORKSPACE == 1)); then
  rm -rf -- "$LAB_DIR/workspace"
  mkdir -p -- "$LAB_DIR/workspace"
fi

# 1. logs/access.log (Standard Nginx combined format, +0800 timestamps)
#    $1=IP, $7=path, $9=status, $10=bytes
cat > "$LAB_DIR/logs/access.log" <<'EOF'
192.168.1.10 - - [10/Apr/2026:09:00:01 +0800] "GET /index.html HTTP/1.1" 200 1024 "-" "Mozilla/5.0"
192.168.1.11 - - [10/Apr/2026:09:00:04 +0800] "GET /api/products HTTP/1.1" 200 4096 "-" "Mozilla/5.0"
192.168.1.10 - - [10/Apr/2026:09:00:08 +0800] "GET /api/orders HTTP/1.1" 200 2048 "-" "Mozilla/5.0"
192.168.1.12 - - [10/Apr/2026:09:00:11 +0800] "GET /old-page HTTP/1.1" 404 512 "-" "curl/8.5.0"
192.168.1.10 - - [10/Apr/2026:09:00:15 +0800] "POST /api/checkout HTTP/1.1" 500 256 "-" "Mozilla/5.0"
192.168.1.13 - - [10/Apr/2026:09:00:19 +0800] "GET /api/users HTTP/1.1" 200 1536 "-" "Mozilla/5.0"
192.168.1.11 - - [10/Apr/2026:09:00:24 +0800] "GET /api/products HTTP/1.1" 200 4096 "-" "Mozilla/5.0"
192.168.1.14 - - [10/Apr/2026:09:00:29 +0800] "POST /api/pay HTTP/1.1" 500 300 "-" "Mozilla/5.0"
192.168.1.10 - - [10/Apr/2026:09:00:33 +0800] "GET /health HTTP/1.1" 200 64 "-" "kube-probe/1.30"
192.168.1.12 - - [10/Apr/2026:09:00:38 +0800] "GET /missing.css HTTP/1.1" 404 512 "-" "Mozilla/5.0"
192.168.1.11 - - [10/Apr/2026:09:00:44 +0800] "POST /api/checkout HTTP/1.1" 500 256 "-" "Mozilla/5.0"
192.168.1.13 - - [10/Apr/2026:09:00:49 +0800] "GET /api/orders HTTP/1.1" 200 2048 "-" "Mozilla/5.0"
192.168.1.10 - - [10/Apr/2026:09:00:54 +0800] "GET /about.html HTTP/1.1" 200 512 "-" "Mozilla/5.0"
192.168.1.15 - - [10/Apr/2026:09:01:02 +0800] "GET /admin HTTP/1.1" 404 512 "-" "python-requests/2.31"
192.168.1.11 - - [10/Apr/2026:09:01:06 +0800] "GET /api/users HTTP/1.1" 200 1536 "-" "Mozilla/5.0"
192.168.1.14 - - [10/Apr/2026:09:01:12 +0800] "POST /api/pay HTTP/1.1" 500 300 "-" "Mozilla/5.0"
EOF

# 2. logs/app.log (INFO / WARN / ERROR lines)
cat > "$LAB_DIR/logs/app.log" <<'EOF'
2026-04-10 09:00:01 INFO  [gateway] server started on port 8080
2026-04-10 09:00:05 INFO  [auth] user alice logged in from 192.168.1.10
2026-04-10 09:00:12 WARN  [cache] redis latency high: 180ms
2026-04-10 09:00:15 ERROR [order] failed to charge card: timeout after 3000ms
2026-04-10 09:00:22 INFO  [order] order #1024 created successfully
2026-04-10 09:00:29 ERROR [payment] upstream gateway returned 502 Bad Gateway
2026-04-10 09:00:35 WARN  [db] connection pool usage at 85%
2026-04-10 09:00:44 ERROR [order] database deadlock detected on table orders
2026-04-10 09:00:50 INFO  [health] all readiness checks passed
2026-04-10 09:01:12 ERROR [payment] stripe webhook signature verification failed
EOF

# 3. configs/app.conf (Simple key=value config)
cat > "$LAB_DIR/configs/app.conf" <<'EOF'
# App Configuration
PORT=8080
DEBUG=true
ENV=dev
MAX_CONN=100

# Logging
LOG_LEVEL=info
EOF

# 4. data/users.json (Clean JSON array)
cat > "$LAB_DIR/data/users.json" <<'EOF'
[
  {"id": 1, "name": "Alice Chen", "role": "admin", "active": true, "email": "alice@example.com"},
  {"id": 2, "name": "Bob Li", "role": "developer", "active": true, "email": "bob@example.com"},
  {"id": 3, "name": "Carol Wu", "role": "admin", "active": false, "email": "carol@example.com"},
  {"id": 4, "name": "Dave Zhang", "role": "admin", "active": true, "email": "dave@example.com"},
  {"id": 5, "name": "Eve Lin", "role": "viewer", "active": true, "email": "eve@example.com"},
  {"id": 6, "name": "Frank Zhou", "role": "developer", "active": false, "email": "frank@example.com"}
]
EOF

# 5. files/ (Nested .log, .txt, .tmp files including spaces)
printf '2026 annual summary report\nstatus: draft\n' > "$LAB_DIR/files/report 2026.txt"
printf 'server boot log\nready\n' > "$LAB_DIR/files/logs/app.log"
printf 'daily metrics log\nok\n' > "$LAB_DIR/files/logs/daily report.log"
printf 'meeting notes\n- learn find\n- learn grep\n' > "$LAB_DIR/files/notes/todo.txt"
printf 'temporary cache file 1\n' > "$LAB_DIR/files/cache/session.tmp"
printf 'temporary cache file 2\n' > "$LAB_DIR/files/cache/old cache.tmp"

printf 'Lab data ready at %s\n' "$LAB_DIR"
