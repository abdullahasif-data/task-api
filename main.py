from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, StrictBool, StrictStr
from starlette.exceptions import HTTPException as StarletteHTTPException
from typing import Optional
import os
import sqlite3
from contextlib import closing
from pathlib import Path

app = FastAPI(
    title="Task API",
    version="2.0",
    description="A small to-do list API. Tasks are stored in a SQLite database (tasks.db), so they survive restarts.",
)


def custom_openapi():
    # FastAPI documents a 422 for every endpoint, but this API reports invalid input as 400, so hide the 422.
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
    for path in schema["paths"].values():
        for operation in path.values():
            operation["responses"].pop("422", None)
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi

# ---------------------------------------------------------------------------
# Storage layer: SQLite. The database is a single file, created automatically.
# ---------------------------------------------------------------------------
DB_PATH = os.environ.get("TASKS_DB", str(Path(__file__).resolve().parent / "tasks.db"))

SEED_TITLES = [
    ("Learn how HTTP works", 1),
    ("Build a CRUD API", 0),
    ("Publish it to GitHub", 0),
]


def connect():
    """Open a connection. One per request: sqlite3 connections must not be shared between threads."""
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create tasks.db and the tasks table if missing, then seed 3 tasks only if the table is empty."""
    with closing(connect()) as conn:
        conn.execute("BEGIN IMMEDIATE")  # take the write lock so two processes cannot both seed
        conn.execute(
            """CREATE TABLE IF NOT EXISTS tasks (
                   id    INTEGER PRIMARY KEY AUTOINCREMENT,
                   title TEXT NOT NULL,
                   done  INTEGER NOT NULL DEFAULT 0
               )"""
        )
        (count,) = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()
        if count == 0:
            conn.executemany("INSERT INTO tasks (title, done) VALUES (?, ?)", SEED_TITLES)
        conn.commit()  # seeding is one transaction: all three tasks or none


init_db()

@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request, exc):
    # Every error (404, 405, ...) comes back as {"error": "..."} instead of FastAPI's default {"detail": "..."}.
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    # FastAPI answers bad input with 422 by default; this assignment asks for 400 + {"error": "..."}.
    first = exc.errors()[0]
    where = ".".join(str(p) for p in first["loc"] if p != "body" and not isinstance(p, int)) or "body"
    return JSONResponse(status_code=400, content={"error": f"Invalid {where}: {first['msg']}"})


class TaskCreate(BaseModel):
    title: StrictStr


class TaskUpdate(BaseModel):
    title: Optional[StrictStr] = None
    done: Optional[StrictBool] = None


class Task(BaseModel):
    id: int
    title: str
    done: bool


class ErrorResponse(BaseModel):
    error: str


BAD_REQUEST = {400: {"model": ErrorResponse, "description": "Invalid or missing input"}}
NOT_FOUND = {404: {"model": ErrorResponse, "description": "No task with that id"}}


def row_to_task(row):
    """SQLite stores done as 0/1; the API shows it as true/false."""
    return {"id": row["id"], "title": row["title"], "done": bool(row["done"])}


def find_task(conn, task_id: int):
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    return row_to_task(row)


@app.get("/", summary="API info", description="Describes this API and lists its main endpoints.")
def root():
    return {"name": "Task API", "version": "1.0", "endpoints": ["/tasks"]}


@app.get("/health", summary="Health check", description="Returns ok if the server is alive.")
def health():
    return {"status": "ok"}


@app.get(
    "/tasks",
    response_model=list[Task],
    summary="List tasks",
    description="Optional filters: done, search (title contains), limit and offset for pagination.",
    responses=BAD_REQUEST,
)
def list_tasks(
    done: Optional[bool] = None,
    search: Optional[str] = None,
    limit: Optional[int] = Query(None, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    sql = "SELECT * FROM tasks"
    where, params = [], []
    if done is not None:
        where.append("done = ?")
        params.append(1 if done else 0)
    if search:
        # LIKE is case-insensitive for ASCII; escape % and _ so they match literally
        escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("title LIKE ? ESCAPE '\\'")
        params.append(f"%{escaped}%")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id LIMIT ? OFFSET ?"
    params += [-1 if limit is None else limit, offset]  # LIMIT -1 means "no limit" in SQLite
    with closing(connect()) as conn:
        return [row_to_task(r) for r in conn.execute(sql, params).fetchall()]


@app.get("/stats", summary="Task statistics", description="Counts of all, finished and open tasks.")
def stats():
    with closing(connect()) as conn:
        row = conn.execute("SELECT COUNT(*) AS total, COALESCE(SUM(done), 0) AS done FROM tasks").fetchone()
    return {"total": row["total"], "done": row["done"], "open": row["total"] - row["done"]}


@app.post("/reset", response_model=list[Task], summary="Reset data", description="Restores the 3 example tasks.")
def reset():
    with closing(connect()) as conn:
        with conn:  # one transaction: wipe, restart ids at 1, re-insert the 3 examples
            conn.execute("DELETE FROM tasks")
            conn.execute("DELETE FROM sqlite_sequence WHERE name = 'tasks'")
            conn.executemany("INSERT INTO tasks (title, done) VALUES (?, ?)", SEED_TITLES)
        return [row_to_task(r) for r in conn.execute("SELECT * FROM tasks ORDER BY id").fetchall()]


@app.get("/tasks/{task_id}", response_model=Task, summary="Get one task", responses={**NOT_FOUND, **BAD_REQUEST})
def get_task(task_id: int):
    with closing(connect()) as conn:
        return find_task(conn, task_id)


@app.post(
    "/tasks",
    status_code=201,
    response_model=Task,
    summary="Create a task",
    description="Send {\"title\": \"...\"}. The server assigns the id and sets done to false.",
    responses=BAD_REQUEST,
)
def create_task(body: TaskCreate):
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="title must not be empty")
    with closing(connect()) as conn:
        with conn:  # commits on success, rolls back on error
            cur = conn.execute("INSERT INTO tasks (title, done) VALUES (?, ?)", (title, 0))
        return find_task(conn, cur.lastrowid)  # the id was assigned by the database


@app.put(
    "/tasks/{task_id}",
    response_model=Task,
    summary="Update a task",
    description="Send title and/or done. At least one is required.",
    responses={**NOT_FOUND, **BAD_REQUEST},
)
def update_task(task_id: int, body: TaskUpdate):
    with closing(connect()) as conn:
        task = find_task(conn, task_id)
        if body.title is None and body.done is None:
            raise HTTPException(status_code=400, detail="send title and/or done")
        title, done = task["title"], task["done"]
        if body.title is not None:
            if not body.title.strip():
                raise HTTPException(status_code=400, detail="title must not be empty")
            title = body.title.strip()
        if body.done is not None:
            done = body.done
        with conn:
            conn.execute("UPDATE tasks SET title = ?, done = ? WHERE id = ?", (title, 1 if done else 0, task_id))
        return find_task(conn, task_id)


@app.delete(
    "/tasks/{task_id}",
    status_code=204,
    response_class=Response,
    summary="Delete a task",
    responses={**NOT_FOUND, **BAD_REQUEST},
)
def delete_task(task_id: int):
    with closing(connect()) as conn:
        find_task(conn, task_id)  # 404 if it does not exist
        with conn:
            conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return Response(status_code=204)  # 204 = success, empty body
