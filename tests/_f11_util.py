"""resincast-11 硬度预填题共用夹具与工具。"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.db import bootstrap, connect


def _mk_tmp() -> Path:
    fd, name = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return Path(name)


@pytest.fixture()
def rc_stack(monkeypatch):
    """把主应用临时接到独立 sqlite 库，返回 TestClient、连接与库路径。"""
    import backend.main as m

    path = _mk_tmp()
    monkeypatch.setenv("RESINCAST_DB", str(path))
    conn = bootstrap(path)
    old = m._conn
    m._conn = conn
    try:
        with TestClient(m.app) as c:
            yield c, conn, path
    finally:
        m._conn = old
        conn.close()
        try:
            os.unlink(path)
        except OSError:
            pass


def login(client: TestClient, user: str = "cast01", password: str = "cast01") -> dict:
    r = client.post("/api/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def login_qa(client: TestClient) -> dict:
    return login(client, "qa02", "qa-demo")


def new_conn(path: Path):
    """并发用例专用：独立写连接。"""
    conn = connect(path)
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def job_by_code(conn, code: str):
    return conn.execute(
        "SELECT * FROM casting_jobs WHERE job_code = ?", (code,)
    ).fetchone()


def official_hb(conn, job_id: int):
    rows = conn.execute(
        "SELECT shored_hb, result FROM hardness_samples WHERE job_id = ?", (job_id,)
    ).fetchall()
    return [(r["shored_hb"], r["result"]) for r in rows]


def stamped(conn, job_id: int) -> bool:
    row = conn.execute(
        "SELECT hardness_stamp FROM release_stamps WHERE job_id = ?", (job_id,)
    ).fetchone()
    return bool(row and int(row["hardness_stamp"]))


def shadow_strips(conn, job_id: int):
    return conn.execute(
        "SELECT * FROM hardness_prefill_strips WHERE job_id = ? AND status = '影子'",
        (job_id,),
    ).fetchall()
