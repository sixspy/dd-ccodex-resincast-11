"""失败测甲：合格章未盖前，硬度质检服务不得把预填写进正式硬度栏。

口径 resincast-11：硬度栏填写与合格章是否已盖编入同一数据库事务；
章未盖则整单退回，正式硬度栏零改。
"""
from __future__ import annotations

from tests._f11_util import job_by_code, login, login_qa, rc_stack, stamped

JOB_CODE = "RC-251201-02"


def _official(conn, sample_id: int = 1):
    row = conn.execute(
        "SELECT shored_hb, result FROM hardness_samples WHERE id = ?", (sample_id,)
    ).fetchone()
    return row["shored_hb"], row["result"]


def test_repro_unstamped_chapter_rejects_official_hardness(rc_stack):
    """复现：章未盖而硬度栏已被预写 78 —— 修复前此处应红。"""
    client, conn, _ = rc_stack
    h = login_qa(client)
    job = job_by_code(conn, JOB_CODE)
    assert job is not None, "种子里应存在 RC-251201-02"
    job_id = int(job["id"])
    assert not stamped(conn, job_id), "前置：合格章此刻未盖"

    r = client.post(
        "/api/qa/samples/result",
        headers=h,
        json={"sample_id": 1, "shored_hb": 78, "passed": True},
    )
    assert r.status_code == 400, (
        "章未盖时硬度质检服务不得把预填写进正式硬度栏，"
        f"实际 {r.status_code} / {r.text}"
    )
    err = r.json().get("error", "")
    assert "章" in err or "预填" in err, f"错误信息须点明章/预填，实际 {err!r}"

    assert _official(conn) == (None, "待检"), (
        f"正式硬度栏须保持空白，实际 {_official(conn)}"
    )
    assert int(job_by_code(conn, JOB_CODE)["hardness_prefilled"]) == 0, (
        "被拒的预填不得点亮工单硬度预填标记"
    )
    assert not stamped(conn, job_id), "失败预填不得连带盖章"


def test_after_chapter_stamped_official_write_allowed(rc_stack):
    """章盖后才准回填正式硬度栏（升正路径仍可用）。"""
    client, conn, _ = rc_stack
    h = login_qa(client)
    job = job_by_code(conn, JOB_CODE)
    job_id = int(job["id"])

    r = client.post(
        f"/api/qa/stamp/{job_id}",
        headers=h,
        json={"vacuum": False, "hardness": True},
    )
    assert r.status_code == 200, r.text
    assert stamped(conn, job_id)

    r2 = client.post(
        "/api/qa/samples/result",
        headers=h,
        json={"sample_id": 1, "shored_hb": 78, "passed": True},
    )
    assert r2.status_code == 200, r2.text
    assert _official(conn) == (78.0, "合格")


def test_only_qa_group_may_write_official_after_stamp(rc_stack):
    """门户鉴权：章已盖后也只有质检乙组可写正式硬度栏。"""
    client, conn, _ = rc_stack
    hq = login_qa(client)
    ho = login(client, "cast01", "cast01")
    job = job_by_code(conn, JOB_CODE)
    job_id = int(job["id"])
    r = client.post(
        f"/api/qa/stamp/{job_id}",
        headers=hq,
        json={"vacuum": False, "hardness": True},
    )
    assert r.status_code == 200, r.text

    r2 = client.post(
        "/api/qa/samples/result",
        headers=ho,
        json={"sample_id": 1, "shored_hb": 78, "passed": True},
    )
    assert r2.status_code == 401, (
        "非质检乙组不得写正式硬度栏，"
        f"实际 {r2.status_code} / {r2.text}"
    )
    assert _official(conn) == (None, "待检")
