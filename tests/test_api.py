"""Run with:  pytest -q   (needs: pip install -r requirements-dev.txt)

The same checks A1 had (status codes + JSON shapes) must still pass against SQLite:
identical tests passing is the proof that storage is "just an implementation detail".
"""
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "test.db"))
    main.init_db()
    return TestClient(main.app)


def test_seed_three_tasks(client):
    r = client.get("/tasks")
    assert r.status_code == 200
    assert [t["title"] for t in r.json()] == ["Learn how HTTP works", "Build a CRUD API", "Publish it to GitHub"]
    assert [t["done"] for t in r.json()] == [True, False, False]


def test_seed_runs_only_once(client):
    for _ in range(3):
        main.init_db()  # simulates restarting the app
    assert len(client.get("/tasks").json()) == 3


def test_get_one_and_404(client):
    assert client.get("/tasks/2").json() == {"id": 2, "title": "Build a CRUD API", "done": False}
    r = client.get("/tasks/999")
    assert r.status_code == 404 and "error" in r.json()


def test_non_numeric_id_is_400(client):
    r = client.get("/tasks/abc")
    assert r.status_code == 400 and "error" in r.json()


def test_create(client):
    r = client.post("/tasks", json={"title": "  Buy milk  "})
    assert r.status_code == 201
    assert r.json() == {"id": 4, "title": "Buy milk", "done": False}
    assert len(client.get("/tasks").json()) == 4


@pytest.mark.parametrize("body", [{}, {"title": ""}, {"title": "   "}, {"title": 5}, {"title": None}])
def test_create_invalid_is_400(client, body):
    r = client.post("/tasks", json=body)
    assert r.status_code == 400 and "error" in r.json()


def test_create_malformed_json_is_400(client):
    r = client.post("/tasks", content="{nope", headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and "error" in r.json()


def test_update(client):
    r = client.put("/tasks/2", json={"done": True})
    assert r.status_code == 200 and r.json() == {"id": 2, "title": "Build a CRUD API", "done": True}
    r = client.put("/tasks/2", json={"title": "Renamed", "done": False})
    assert r.json() == {"id": 2, "title": "Renamed", "done": False}
    assert client.get("/tasks/2").json()["title"] == "Renamed"


def test_update_errors(client):
    assert client.put("/tasks/999", json={"done": True}).status_code == 404
    assert client.put("/tasks/1", json={}).status_code == 400
    assert client.put("/tasks/1", json={"title": "  "}).status_code == 400
    assert client.put("/tasks/1", json={"done": "yes"}).status_code == 400
    assert client.get("/tasks/1").json()["title"] == "Learn how HTTP works"  # unchanged


def test_delete(client):
    r = client.delete("/tasks/3")
    assert r.status_code == 204 and r.content == b""
    assert client.get("/tasks/3").status_code == 404
    assert client.delete("/tasks/3").status_code == 404


def test_ids_never_reused(client):
    client.delete("/tasks/3")
    assert client.post("/tasks", json={"title": "x"}).json()["id"] == 4


def test_full_cycle_with_restart(client):
    new = client.post("/tasks", json={"title": "Persist me"}).json()
    client.put(f"/tasks/{new['id']}", json={"done": True})
    main.init_db()  # "restart"
    client2 = TestClient(main.app)
    assert client2.get(f"/tasks/{new['id']}").json() == {"id": new["id"], "title": "Persist me", "done": True}
    assert client2.delete(f"/tasks/{new['id']}").status_code == 204
    assert client2.get(f"/tasks/{new['id']}").status_code == 404


def test_filters_search_pagination(client):
    assert [t["id"] for t in client.get("/tasks?done=true").json()] == [1]
    assert [t["id"] for t in client.get("/tasks?done=false").json()] == [2, 3]
    assert [t["id"] for t in client.get("/tasks?search=crud").json()] == [2]
    assert client.get("/tasks?search=%25").json() == []  # % is matched literally, not as a wildcard
    assert [t["id"] for t in client.get("/tasks?limit=1&offset=1").json()] == [2]
    assert client.get("/tasks?limit=0").status_code == 400
    assert client.get("/tasks?done=maybe").status_code == 400


def test_sql_injection_is_just_text(client):
    evil = "x'); DROP TABLE tasks; --"
    assert client.post("/tasks", json={"title": evil}).json()["title"] == evil
    assert client.get("/tasks", params={"search": "' OR 1=1 --"}).json() == []
    assert len(client.get("/tasks").json()) == 4


def test_stats_and_reset(client):
    assert client.get("/stats").json() == {"total": 3, "done": 1, "open": 2}
    client.post("/tasks", json={"title": "extra"})
    r = client.post("/reset")
    assert r.status_code == 200 and [t["id"] for t in r.json()] == [1, 2, 3]
    assert client.get("/stats").json() == {"total": 3, "done": 1, "open": 2}


def test_root_health_and_errors(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/").status_code == 200
    r = client.get("/nope")
    assert r.status_code == 404 and "error" in r.json()


def test_table_schema(client):
    with sqlite3.connect(main.DB_PATH) as conn:
        cols = [(r[1], r[2]) for r in conn.execute("PRAGMA table_info(tasks)")]
    assert cols == [("id", "INTEGER"), ("title", "TEXT"), ("done", "INTEGER")]


def test_real_server_persists_across_restart(tmp_path):
    """Starts a real uvicorn process, writes data, kills it, starts it again, reads the data back."""
    db = tmp_path / "live.db"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "TASKS_DB": str(db)}

    def start():
        p = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--port", str(port), "--log-level", "warning"],
            cwd=ROOT, env=env,
        )
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1)
                return p
            except Exception:
                time.sleep(0.1)
        p.kill()
        raise RuntimeError("server did not start")

    def call(method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)

    for _ in range(3):  # restart three times: still exactly 3 seeded tasks
        p = start()
        try:
            assert len(call("GET", "/tasks")[1]) == 3
        finally:
            p.terminate(); p.wait()
    p = start()
    try:
        assert call("POST", "/tasks", {"title": "survivor"})[0] == 201
    finally:
        p.terminate(); p.wait()
    p = start()
    try:
        assert [t["title"] for t in call("GET", "/tasks")[1]][-1] == "survivor"
    finally:
        p.terminate(); p.wait()
