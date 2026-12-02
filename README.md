# Task API

A small to-do list API built with Python and FastAPI. It supports the four CRUD operations
(create, read, update, delete) on tasks, now stored in a **SQLite database** (`tasks.db`), so
data survives a server restart. Interactive documentation is available in Swagger UI at `/docs`.

Built for FlyRank Internship, Backend Track, Week 3, Assignment A2 (continuing A1 in the same repo).

## Install and run

Requires Python 3.10+.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

The server starts at [http://localhost:8000](http://localhost:8000). Open [http://localhost:8000/docs](http://localhost:8000/docs) for Swagger UI.
No database setup is needed: `tasks.db`, the `tasks` table and the 3 example tasks are created automatically on first run.

(After the first install, running the app again is just `uvicorn main:app --reload`.)

## Why SQLite

- **Single file, zero setup:** the whole database is one file, `tasks.db`. No server to install or run, and Python ships with the `sqlite3` module.
- **Survives restarts:** data lives on disk instead of in a Python list.
- **Right size for this project:** a small single-user API. A bigger system would reach for Postgres, but the API code would look the same: only the storage layer changes.

## Where the database lives

`tasks.db` is created next to `main.py` the first time the app runs. It is listed in `.gitignore`, so every clone starts with a fresh database
(an empty table is seeded with 3 example tasks, only when the table is empty, so restarting never duplicates them). Set the `TASKS_DB` environment variable to use another file.

Schema: `tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0)`, where `done` is stored as 0/1 and shown as `false`/`true` by the API.
All queries use `?` placeholders (parameterized queries), so user input is never glued into SQL strings.

## Endpoints

| Method | Path            | What it does                                 | Success | Errors   |
| ------ | --------------- | -------------------------------------------- | ------- | -------- |
| GET    | `/`           | API name, version and endpoint list          | 200     |          |
| GET    | `/health`     | Health check, returns `{"status": "ok"}`   | 200     |          |
| GET    | `/tasks`      | List all tasks (supports filters, see below) | 200     | 400      |
| GET    | `/tasks/{id}` | Get one task                                 | 200     | 404      |
| POST   | `/tasks`      | Create a task from `{"title": "..."}`      | 201     | 400      |
| PUT    | `/tasks/{id}` | Update `title` and/or `done`             | 200     | 400, 404 |
| DELETE | `/tasks/{id}` | Delete a task (empty response body)          | 204     | 404      |
| GET    | `/stats`      | `{"total", "done", "open"}` counts         | 200     |          |
| POST   | `/reset`      | Restore the 3 example tasks                  | 200     |          |

A task looks like `{"id": 1, "title": "Buy milk", "done": false}`.

Every error is JSON in the form `{"error": "Task 99 not found"}`:

- **400** when input is invalid (missing, empty or wrongly typed `title`/`done`, empty PUT body, non-numeric id, bad query value)
- **404** when no task has the requested id

### Extras: filtering, search and pagination

`GET /tasks` accepts optional query parameters that can be combined:

| Parameter  | Example                     | Effect                                                 |
| ---------- | --------------------------- | ------------------------------------------------------ |
| `done`   | `/tasks?done=true`        | Only finished (`true`) or open (`false`) tasks     |
| `search` | `/tasks?search=milk`      | Tasks whose title contains the word (case-insensitive) |
| `limit`  | `/tasks?limit=2`          | Return at most N tasks (1 to 100)                      |
| `offset` | `/tasks?limit=2&offset=2` | Skip the first N tasks                                 |

Real APIs paginate because a list can grow to millions of rows. Returning everything would be slow,
waste bandwidth and memory, and could crash the client. Pages keep every response small and predictable.

## Example `curl -i` output

```text
$ curl -i -X POST http://localhost:8000/tasks -H "Content-Type: application/json" -d '{"title":"Buy milk"}'
HTTP/1.1 201 Created
date: Wed, 02 Dec 2026 12:58:17 GMT
server: uvicorn
content-length: 40
content-type: application/json

{"id":4,"title":"Buy milk","done":false}
```

Run the whole cycle (all status codes) with `bash scripts/demo.sh` while the server is running.

## Swagger UI

![Swagger UI](docs/swagger.png) 

## Persistence experiment

In A1 a new task vanished after a restart. Now: I created a task, stopped the server, started it again and called `GET /tasks`: the task was still there,
because it is a row in `tasks.db` instead of an item in a list in memory.

## DB Browser screenshot

![tasks.db open in DB Browser for SQLite](docs/db-browser.png)

## Stage 4: SQL by hand

Example query I ran in DB Browser's "Execute SQL" tab (all queries are in `scripts/explore.sql`):

```sql
SELECT * FROM tasks WHERE done = 1;
```

It returned only the completed tasks (on a fresh database that is just task 1, "Learn how HTTP works"). After running `UPDATE tasks SET done = 1;` by hand,
`GET /tasks` immediately showed every task as done, with no server restart, because the API and DB Browser read the same file.

## Tests

The same endpoint checks as A1 (status codes and JSON shapes) run against the SQLite version, plus a test that starts a real server, writes data,
restarts it and reads the data back.

```bash
pip install -r requirements-dev.txt
pytest -q
```

The identical tests passing is the proof that storage is just an implementation detail: the API is the promise, the database is where the promise is kept.

## Stretch goals included

- **Transaction:** seeding the 3 tasks (and `POST /reset`) run in a single transaction, so it is all-or-nothing: a crash halfway can never leave a half-seeded table.
- **SQL does the work:** `search` uses `WHERE title LIKE ?`, `done` uses `WHERE done = ?`, pagination uses `LIMIT`/`OFFSET`, and `/stats` uses `COUNT(*)`/`SUM(done)`.

## Project layout

```
main.py                 the whole API (SQLite storage layer + routes)
requirements.txt        dependencies (fastapi, uvicorn)
requirements-dev.txt    test dependencies (pytest, httpx)
tests/                  pytest suite
scripts/demo.sh         runs the full CRUD cycle with curl -i
scripts/explore.sql     the Stage 4 queries
```
