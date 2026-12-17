#!/bin/bash
set -eu

: "${BOT_TOKEN:?BOT_TOKEN environment variable is required}"
: "${API_ID:?API_ID environment variable is required}"
: "${API_HASH:?API_HASH environment variable is required}"

mkdir -p /data/telegram-bot-api

# Telegram requires the bot to be logged out from the official cloud API
# once before its token can be used by a self-hosted Bot API server.
MIGRATION_MARKER="/data/.skachatqr_local_bot_api_migrated"
if [ ! -f "$MIGRATION_MARKER" ]; then
    echo "Switching bot token to the self-hosted Telegram Bot API..."
    LOGOUT_RESPONSE="$(curl -fsS --max-time 30 -X POST "https://api.telegram.org/bot${BOT_TOKEN}/logOut" || true)"
    echo "$LOGOUT_RESPONSE" | grep -q '"ok"[[:space:]]*:[[:space:]]*true' || {
        echo "Telegram Bot API logOut failed; refusing to start polling on two API servers."
        echo "$LOGOUT_RESPONSE"
        exit 1
    }
    touch "$MIGRATION_MARKER"
fi

echo "Starting Telegram Local Bot API server..."
telegram-bot-api \
    --api-id="${API_ID}" \
    --api-hash="${API_HASH}" \
    --local \
    --http-ip-address=127.0.0.1 \
    --http-port=8081 \
    --dir=/data/telegram-bot-api &
API_PID=$!

cleanup() {
    kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

ready=0
i=0
while [ "$i" -lt 60 ]; do
    if curl -fsS --max-time 2 "http://127.0.0.1:8081/bot${BOT_TOKEN}/getMe" 2>/dev/null | grep -q '"ok"[[:space:]]*:[[:space:]]*true'; then
        ready=1
        break
    fi
    if ! kill -0 "$API_PID" 2>/dev/null; then
        echo "Telegram Local Bot API server exited during startup."
        exit 1
    fi
    i=$((i + 1))
    sleep 1
done

if [ "$ready" -ne 1 ]; then
    echo "Telegram Local Bot API server did not become ready within 60 seconds."
    exit 1
fi

echo "Local Bot API ready; starting SkachatQr bot."
python /app/main.py &
BOT_PID=$!
set +e
wait -n "$API_PID" "$BOT_PID"
RESULT=$?
set -e
exit "$RESULT"
