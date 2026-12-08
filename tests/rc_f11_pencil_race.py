"""并发失败测：两人同时预填同一未盖章工单，须有锁互斥，不得双双写上。

对应脚本 scripts/race_rc_f11_prefill_duel.py。
"""
from __future__ import annotations

import threading

from tests._f11_util import job_by_code, new_conn, rc_stack, shadow_strips

JOB_CODE = "RC-251201-02"


def test_dual_prefill_same_unstamped_job_only_one_wins(rc_stack):
    """双请求对打：同一影子条至多落一次，另一路须被规则拒绝。"""
    client, conn, path = rc_stack
    job_id = int(job_by_code(conn, JOB_CODE)["id"])

    barrier = threading.Barrier(2)
    results: list[tuple[int, str]] = []

    def hit() -> None:
        c = new_conn(path)
        try:
            barrier.wait(timeout=5)
            from backend.qa import hardness as qa_svc

            try:
                qa_svc.record_prefill(
                    c, sample_id=1, shored_hb=78.0, claimed_pass=False,
                    operator="qa02",
                )
                results.append((200, "ok"))
            except Exception as e:  # noqa: BLE001
                results.append((400, str(e)))
        finally:
            c.close()

    threads = [threading.Thread(target=hit) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    codes = sorted(code for code, _ in results)
    assert codes == [200, 400], (
        "同一未盖章工单的双预填须一人成功一人被拒，"
        f"实际 {results}"
    )
    strips = shadow_strips(conn, job_id)
    assert len(strips) <= 1, f"影子条不得被双写成多条，实际 {len(strips)}"
