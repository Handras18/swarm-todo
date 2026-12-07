import os
import socket
import time

import psycopg
from flask import Flask, jsonify, request

app = Flask(__name__)

DB_HOST = os.getenv("DB_HOST", "db")          # a service NEVE a Swarmban
DB_NAME = os.getenv("DB_NAME", "todos")
DB_USER = os.getenv("DB_USER", "todo")
HOSTNAME = socket.gethostname()               # melyik replika válaszolt


def read_password():
    """A jelszót Docker secretből olvassuk, nem környezeti változóból."""
    path = os.getenv("DB_PASSWORD_FILE", "/run/secrets/db_password")
    with open(path) as f:
        return f.read().strip()


def get_conn():
    return psycopg.connect(
        host=DB_HOST, dbname=DB_NAME, user=DB_USER, password=read_password()
    )


def init_db(retries=30):
    """Indításkor megvárjuk az adatbázist, és létrehozzuk a táblát."""
    for i in range(retries):
        try:
            with get_conn() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS todos (
                        id SERIAL PRIMARY KEY,
                        title TEXT NOT NULL,
                        done BOOLEAN NOT NULL DEFAULT FALSE,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                """)
            print("DB ready", flush=True)
            return
        except psycopg.OperationalError as e:
            print(f"Waiting for DB ({i + 1}/{retries}): {e}", flush=True)
            time.sleep(2)
    raise RuntimeError("Database not reachable")


def row_to_dict(r):
    return {"id": r[0], "title": r[1], "done": r[2], "created_at": r[3].isoformat()}


@app.get("/api/health")
def health():
    return jsonify(status="ok", served_by=HOSTNAME)


@app.get("/api/todos")
def list_todos():
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, title, done, created_at FROM todos ORDER BY id"
        ).fetchall()
    return jsonify(served_by=HOSTNAME, todos=[row_to_dict(r) for r in rows])


@app.post("/api/todos")
def create_todo():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    if not title or len(title) > 200:
        return jsonify(error="A cím kötelező (max. 200 karakter)"), 400
    with get_conn() as conn:
        r = conn.execute(
            "INSERT INTO todos (title) VALUES (%s) RETURNING id, title, done, created_at",
            (title,),
        ).fetchone()
    return jsonify(served_by=HOSTNAME, todo=row_to_dict(r)), 201


@app.patch("/api/todos/<int:todo_id>")
def toggle_todo(todo_id):
    with get_conn() as conn:
        r = conn.execute(
            "UPDATE todos SET done = NOT done WHERE id = %s "
            "RETURNING id, title, done, created_at",
            (todo_id,),
        ).fetchone()
    if r is None:
        return jsonify(error="Nincs ilyen elem"), 404
    return jsonify(served_by=HOSTNAME, todo=row_to_dict(r))


@app.delete("/api/todos/<int:todo_id>")
def delete_todo(todo_id):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM todos WHERE id = %s", (todo_id,))
    if cur.rowcount == 0:
        return jsonify(error="Nincs ilyen elem"), 404
    return "", 204


init_db()