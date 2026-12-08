"""并发双请求脚本：两人同时预填同一未盖章工单，观察谁能写上。

用法：
    python scripts/race_rc_f11_prefill_duel.py
    python scripts/race_rc_f11_prefill_duel.py --db /path/to.sqlite3

退出码 0 表示互斥成立（恰一人成功，另一人被拒）；非 0 表示双写或异常。
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import threading
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.db import bootstrap, connect  # noqa: E402


def _tmp_db() -> Path:
    fd, name = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return Path(name)


def _one_attempt(path: Path, barrier: threading.Barrier, out: list) -> None:
    conn = connect(path)
    conn.execute("PRAGMA busy_timeout = 10000")
    try:
        from backend.qa import hardness as qa_svc

        barrier.wait(timeout=5)
        qa_svc.record_prefill(
            conn, sample_id=1, shored_hb=78.0, claimed_pass=False, operator="qa02"
        )
        out.append(("ok", "成功写入影子预填"))
    except Exception as e:  # noqa: BLE001
        out.append(("rejected", f"{type(e).__name__}: {e}"))
    finally:
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=None, help="目标 sqlite 库；缺省用临时库")
    ap.add_argument("--keep", action="store_true", help="保留临时库")
    args = ap.parse_args()

    path = Path(args.db) if args.db else _tmp_db()
    conn = bootstrap(path)
    job = conn.execute(
        "SELECT id FROM casting_jobs WHERE job_code = 'RC-251201-02'"
    ).fetchone()
    if not job:
        print("种子里缺少 RC-251201-02", file=sys.stderr)
        return 2
    job_id = int(job["id"])
    conn.close()

    barrier = threading.Barrier(2)
    out: list = []
    threads = [
        threading.Thread(target=_one_attempt, args=(path, barrier, out), daemon=True)
        for _ in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    for line in out:
        print(f"  {line[0]:>9}: {line[1]}")
    reader = connect(path)
    n = reader.execute(
        "SELECT COUNT(*) FROM hardness_prefill_strips WHERE job_id = ?",
        (job_id,),
    ).fetchone()[0]
    off = reader.execute(
        "SELECT shored_hb FROM hardness_samples WHERE job_id = ?", (job_id,)
    ).fetchone()
    reader.close()

    ok = sum(1 for k, _ in out if k == "ok")
    print(f"影子预填条数={n} 正式硬度栏={off[0] if off else None} 成功数={ok}")

    if not args.db and not args.keep:
        try:
            os.unlink(path)
        except OSError:
            pass
    if ok == 1 and n <= 1 and (off[0] is None if off else True):
        print("互斥成立")
        return 0
    print("互斥不成立：存在双写或落正式栏", file=sys.stderr)
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        raise SystemExit(3)
