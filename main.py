from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, StrictBool, StrictStr
from starlette.exceptions import HTTPException as StarletteHTTPException
from typing import Optional

app = FastAPI(title="Task API")

# In-memory "database": a plain list. It is wiped every time the server restarts.
tasks = [
    {"id": 1, "title": "Learn how HTTP works", "done": True},
    {"id": 2, "title": "Build a CRUD API", "done": False},
    {"id": 3, "title": "Publish it to GitHub", "done": False},
]
next_id = 4


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request, exc):
    # Every error (404, 405, ...) comes back as {"error": "..."} instead of FastAPI's default {"detail": "..."}.
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    # FastAPI answers bad input with 422 by default; this assignment asks for 400 + {"error": "..."}.
    first = exc.errors()[0]
    where = ".".join(str(part) for part in first["loc"] if part != "body") or "body"
    return JSONResponse(status_code=400, content={"error": f"Invalid {where}: {first['msg']}"})


class TaskCreate(BaseModel):
    title: StrictStr


class TaskUpdate(BaseModel):
    title: Optional[StrictStr] = None
    done: Optional[StrictBool] = None


def find_task(task_id: int):
    for task in tasks:
        if task["id"] == task_id:
            return task
    raise HTTPException(status_code=404, detail=f"Task {task_id} not found")


@app.get("/")
def root():
    return {"name": "Task API", "version": "1.0", "endpoints": ["/tasks"]}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/tasks")
def list_tasks():
    return tasks


@app.get("/tasks/{task_id}")
def get_task(task_id: int):
    return find_task(task_id)


@app.post("/tasks", status_code=201)
def create_task(body: TaskCreate):
    global next_id
    title = body.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="title must not be empty")
    task = {"id": next_id, "title": title, "done": False}
    next_id += 1  # ids are never reused, even after a delete
    tasks.append(task)
    return task


@app.put("/tasks/{task_id}")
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


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int):
    tasks.remove(find_task(task_id))
    return Response(status_code=204)  # 204 = success, empty body
