#!/usr/bin/env bash
# Runs the full CRUD cycle with curl -i so you can see every status code.
# Usage: start the server first (uvicorn main:app --reload), then: bash scripts/demo.sh
BASE="${BASE:-http://localhost:8000}"
JSON='Content-Type: application/json'

step() { printf '\n\n=== %s ===\n' "$1"; }

step "GET /tasks (list)  -> 200"
curl -i "$BASE/tasks"

step "GET /tasks/1 (one task)  -> 200"
curl -i "$BASE/tasks/1"

step "GET /tasks/99 (unknown id)  -> 404"
curl -i "$BASE/tasks/99"

step "POST /tasks (create)  -> 201"
curl -i -X POST "$BASE/tasks" -H "$JSON" -d '{"title":"Buy milk"}'

step "POST /tasks with {} (invalid)  -> 400"
curl -i -X POST "$BASE/tasks" -H "$JSON" -d '{}'

step "PUT /tasks/4 (mark done)  -> 200"
curl -i -X PUT "$BASE/tasks/4" -H "$JSON" -d '{"done":true}'

step "PUT /tasks/99 (unknown id)  -> 404"
curl -i -X PUT "$BASE/tasks/99" -H "$JSON" -d '{"done":true}'

step "DELETE /tasks/4  -> 204"
curl -i -X DELETE "$BASE/tasks/4"

step "DELETE /tasks/4 again (already gone)  -> 404"
curl -i -X DELETE "$BASE/tasks/4"

step "GET /tasks (final list)  -> 200"
curl -i "$BASE/tasks"
echo
