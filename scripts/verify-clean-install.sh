#!/usr/bin/env bash
set -euo pipefail

# REQ DELV-01 — Clean-checkout install→build→start verification.
# Uses a dedicated venv (.venv-verify) to avoid polluting the developer's existing .venv.

VERIFY_VENV=".venv-verify"
SERVER_PID=""

cleanup() {
    if [[ -n "$SERVER_PID" ]]; then
        kill "$SERVER_PID" 2>/dev/null || true
    fi
    rm -rf "$VERIFY_VENV"
}
trap cleanup EXIT

echo "[1/5] Creating temp venv at $VERIFY_VENV ..."
python3 -m venv "$VERIFY_VENV"

echo "[2/5] Installing requirements.txt into $VERIFY_VENV ..."
"$VERIFY_VENV/bin/pip" install --quiet -r requirements.txt

echo "[3/5] Running npm install + build in app/web ..."
cd app/web
npm install --silent
npm run build
cd ../..

echo "[4/5] Starting main.py in background ..."
"$VERIFY_VENV/bin/python" main.py &
SERVER_PID=$!

# Poll /api/health for up to 15s — cold-start lifespan (initialize_database +
# reconcile + verify + sweep) on a fresh venv exceeds a fixed 2s sleep.
echo "[5/5] Waiting for /api/health to come up (max 15s) ..."
start=$SECONDS
deadline=$((SECONDS + 15))
until curl -fsS -o /dev/null http://127.0.0.1:3003/api/health 2>/dev/null; do
    if (( SECONDS >= deadline )); then
        echo "Server failed to bind /api/health within 15s" >&2
        exit 1
    fi
    sleep 1
done
echo "Server bound after $((SECONDS - start))s"

echo "Asserting 6-field JSON shape ..."
curl -fsS http://127.0.0.1:3003/api/health | python3 -c "
import json, sys
body = json.load(sys.stdin)
required = {'ok', 'disclaimer', 'version', 'git_sha', 'started_at', 'build_id'}
missing = required - body.keys()
if missing:
    print(f'Missing health fields: {missing}', file=sys.stderr)
    sys.exit(1)
print('OK: 6-field health shape verified')
"

echo "verify-clean-install.sh: PASSED"
