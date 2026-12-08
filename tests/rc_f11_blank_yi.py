"""失败测乙：章未盖时写下的硬度数只进影子预填条；盖章完成才原子升正。

口径 resincast-11：升正前正式硬度栏保持空白；影子预填条不得被对账误标成已检通过。
"""
from __future__ import annotations

from tests._f11_util import (
    job_by_code,
    login_qa,
    official_hb,
    rc_stack,
    shadow_strips,
    stamped,
)

JOB_CODE = "RC-251201-02"


def test_shadow_strip_captures_prefill_before_stamp(rc_stack):
    """章未盖的预填只能进影子条，正式栏仍空白。"""
    client, conn, _ = rc_stack
    h = login_qa(client)
    job_id = int(job_by_code(conn, JOB_CODE)["id"])

    r = client.post(
        "/api/qa/samples/prefill",
        headers=h,
        json={"sample_id": 1, "shored_hb": 78},
    )
    assert r.status_code == 200, r.text
    item = r.json()["item"]
    assert item["status"] == "影子"
    assert item["shored_hb"] == 78.0

    strips = shadow_strips(conn, job_id)
    assert len(strips) == 1
    assert strips[0]["shored_hb"] == 78.0
    assert official_hb(conn, job_id) == [(None, "待检")], (
        f"升正前正式硬度栏须空白，实际 {official_hb(conn, job_id)}"
    )


def test_prefill_named_pass_does_not_mark_checked(rc_stack):
    """影子条自报 passed=True 也不得标成已检通过。"""
    client, conn, _ = rc_stack
    h = login_qa(client)
    job_id = int(job_by_code(conn, JOB_CODE)["id"])

    r = client.post(
        "/api/qa/samples/prefill",
        headers=h,
        json={"sample_id": 1, "shored_hb": 78, "claimed_pass": True},
    )
    assert r.status_code == 200, r.text
    item = r.json()["item"]
    assert item["status"] == "影子", (
        "影子条即便自报通过也不得显示为已检通过，"
        f"实际 {item['status']}"
    )


def test_stamp_upgrades_shadow_atomically(rc_stack):
    """盖章完成才把影子条原子升正到正式硬度栏。"""
    client, conn, _ = rc_stack
    h = login_qa(client)
    job_id = int(job_by_code(conn, JOB_CODE)["id"])

    r = client.post(
        "/api/qa/samples/prefill",
        headers=h,
        json={"sample_id": 1, "shored_hb": 78},
    )
    assert r.status_code == 200, r.text
    assert official_hb(conn, job_id) == [(None, "待检")]

    r2 = client.post(
        f"/api/qa/stamp/{job_id}",
        headers=h,
        json={"vacuum": False, "hardness": True},
    )
    assert r2.status_code == 200, r2.text
    assert stamped(conn, job_id)

    assert official_hb(conn, job_id) == [(78.0, "合格")], (
        f"盖章后影子须升正，实际 {official_hb(conn, job_id)}"
    )
    assert shadow_strips(conn, job_id) == [], "升正后影子条应转为已升正"


def test_report_does_not_count_shadow_prefill_as_pass(rc_stack):
    """报表服务：影子预填不得计入合格率。"""
    client, conn, _ = rc_stack
    h = login_qa(client)
    job_id = int(job_by_code(conn, JOB_CODE)["id"])
    client.post(
        "/api/qa/samples/prefill",
        headers=h,
        json={"sample_id": 1, "shored_hb": 78},
    )

    rep = client.get("/api/reports/shift", headers=h).json()["report"]
    qa = rep["summary"]["qa"]
    assert qa["qualified"] == 0, (
        "未盖章的影子预填不得出现在合格数，"
        f"实际 {qa}"
    )
    assert qa["denominator"] == 0, (
        f"章未盖时合格率分母不应出现这件，实际 {qa}"
    )
