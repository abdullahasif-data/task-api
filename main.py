from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, StrictBool, StrictStr
from starlette.exceptions import HTTPException as StarletteHTTPException
from typing import Optional

app = FastAPI(
    title="Task API",
    version="1.0",
    description="A small to-do list API. Data lives in memory only, so it resets when the server restarts.",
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

# In-memory "database": a plain list. It is wiped every time the server restarts.
SEED_TASKS = [
    {"id": 1, "title": "Learn how HTTP works", "done": True},
    {"id": 2, "title": "Build a CRUD API", "done": False},
    {"id": 3, "title": "Publish it to GitHub", "done": False},
]
tasks = [dict(t) for t in SEED_TASKS]
next_id = 4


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


def find_task(task_id: int):
    for task in tasks:
        if task["id"] == task_id:
            return task
    raise HTTPException(status_code=404, detail=f"Task {task_id} not found")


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
    result = tasks
    if done is not None:
        result = [t for t in result if t["done"] == done]
    if search:
        result = [t for t in result if search.lower() in t["title"].lower()]
    end = None if limit is None else offset + limit
    return result[offset:end]


@app.get("/stats", summary="Task statistics", description="Counts of all, finished and open tasks.")
def stats():
    finished = sum(1 for t in tasks if t["done"])
    return {"total": len(tasks), "done": finished, "open": len(tasks) - finished}


@app.post("/reset", response_model=list[Task], summary="Reset data", description="Restores the 3 example tasks.")
def reset():
    global next_id
    tasks.clear()
    tasks.extend(dict(t) for t in SEED_TASKS)
    next_id = 4
    return tasks


@app.get("/tasks/{task_id}", response_model=Task, summary="Get one task", responses={**NOT_FOUND, **BAD_REQUEST})
def get_task(task_id: int):
    return find_task(task_id)


@app.post(
    "/tasks",
    status_code=201,
    response_model=Task,
    summary="Create a task",
    description="Send {\"title\": \"...\"}. The server assigns the id and sets done to false.",
    responses=BAD_REQUEST,
)
def create_task(body: TaskCreate):
    global next_id
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="title must not be empty")
    task = {"id": next_id, "title": title, "done": False}
    next_id += 1  # ids are never reused, even after a delete
    tasks.append(task)
    return task


@app.put(
    "/tasks/{task_id}",
    response_model=Task,
    summary="Update a task",
    description="Send title and/or done. At least one is required.",
    responses={**NOT_FOUND, **BAD_REQUEST},
)
def update_task(task_id: int, body: TaskUpdate):
    task = find_task(task_id)
    if body.title is None and body.done is None:
        raise HTTPException(status_code=400, detail="send title and/or done")
    if body.title is not None:
        if not body.title.strip():
            raise HTTPException(status_code=400, detail="title must not be empty")
        task["title"] = body.title.strip()
    if body.done is not None:
        task["done"] = body.done
    return task


@app.delete(
    "/tasks/{task_id}",
    status_code=204,
    response_class=Response,
    summary="Delete a task",
    responses={**NOT_FOUND, **BAD_REQUEST},
)
def delete_task(task_id: int):
    tasks.remove(find_task(task_id))
    return Response(status_code=204)  # 204 = success, empty body
