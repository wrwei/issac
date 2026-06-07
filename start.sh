#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Create virtual env if missing
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi

source venv/bin/activate
pip install -q -r requirements.txt

echo "=== Starting Mock Principia on :3000 ==="
uvicorn mock_principia.main:app --port 3000 &
MOCK_PID=$!

echo "=== Starting Isaac Agent Service on :8083 ==="
uvicorn app.main:app --reload --port 8083 &
AGENT_PID=$!

trap "kill $MOCK_PID $AGENT_PID 2>/dev/null" EXIT

wait
