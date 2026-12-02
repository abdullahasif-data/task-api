# Task API

A small to-do list API built with Python and FastAPI. It supports the four CRUD operations
(create, read, update, delete) on tasks, with data kept **in memory** (no database, no files).
Interactive documentation is available in Swagger UI at `/docs`.

Built for FlyRank Internship, Backend Track, Week 2, Assignment A1.

## Install and run

Requires Python 3.10+.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

The server starts at [http://localhost:8000](http://localhost:8000). Open [http://localhost:8000/docs](http://localhost:8000/docs) for Swagger UI.

(After the first install, running the app again is just `uvicorn main:app --reload`.)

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

## The mortality experiment

I created a new task, restarted the server, and called GET /tasks again: the new task was gone and only the 3 original example tasks were left. This happens because the tasks are stored in a Python list in memory, which is erased whenever the program stops, so a database is needed to keep data permanently.

## Project layout

```
main.py            the whole API
requirements.txt   dependencies (fastapi, uvicorn)
scripts/demo.sh    runs the full CRUD cycle with curl -i
```
