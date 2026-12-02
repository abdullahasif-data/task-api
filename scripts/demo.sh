#!/usr/bin/env bash
# Runs the full CRUD cycle with curl -i so you can see every status code.
# Usage: start the server first (uvicorn main:app --reload), then: bash scripts/demo.sh
# Works on a database that already holds data: it creates its own task and uses that task's id.
BASE="${BASE:-http://localhost:8000}"
JSON='Content-Type: application/json'

step() { printf '\n\n=== %s ===\n' "$1"; }

step "GET /tasks (list)  -> 200"
curl -i "$BASE/tasks"

step "GET /tasks/1 (one task)  -> 200"
curl -i "$BASE/tasks/1"

step "GET /tasks/99999 (unknown id)  -> 404"
curl -i "$BASE/tasks/99999"

step "POST /tasks (create)  -> 201"
CREATED=$(curl -s -i -X POST "$BASE/tasks" -H "$JSON" -d '{"title":"Buy milk"}')
printf '%s\n' "$CREATED"
ID=$(printf '%s' "$CREATED" | tr -d '\r' | grep -o '"id":[0-9]*' | head -1 | cut -d: -f2)
if [ -z "$ID" ]; then echo "Could not read the new id. Is the server running at $BASE?"; exit 1; fi

step "POST /tasks with {} (invalid)  -> 400"
curl -i -X POST "$BASE/tasks" -H "$JSON" -d '{}'

step "PUT /tasks/$ID (mark done)  -> 200"
curl -i -X PUT "$BASE/tasks/$ID" -H "$JSON" -d '{"done":true}'

step "PUT /tasks/99999 (unknown id)  -> 404"
curl -i -X PUT "$BASE/tasks/99999" -H "$JSON" -d '{"done":true}'

step "DELETE /tasks/$ID  -> 204"
curl -i -X DELETE "$BASE/tasks/$ID"

step "DELETE /tasks/$ID again (already gone)  -> 404"
curl -i -X DELETE "$BASE/tasks/$ID"

step "GET /tasks (final list)  -> 200"
curl -i "$BASE/tasks"
echo
