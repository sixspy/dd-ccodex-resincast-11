"""硬度样采集、影子预填、盖章升正与放行戳。"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend.config import JOB_STATUS_DEMOLD, JOB_STATUS_RELEASE
from backend.db import row_to_dict, utc_now
from backend.rules import RuleError, require_non_empty, require_positive
from backend import validators as vld

PREFILL_SHADOW = "影子"
PREFILL_UPGRADED = "已升正"


def list_samples(
    conn: sqlite3.Connection, job_id: int | None = None
) -> list[dict[str, Any]]:
    if job_id:
        rows = conn.execute(
            """
            SELECT s.*, j.job_code
            FROM hardness_samples s
            JOIN casting_jobs j ON j.id = s.job_id
            WHERE s.job_id = ?
            ORDER BY s.id DESC
            """,
            (job_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT s.*, j.job_code
            FROM hardness_samples s
            JOIN casting_jobs j ON j.id = s.job_id
            ORDER BY s.id DESC
            LIMIT 120
            """,
        ).fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]


def list_prefill_strips(
    conn: sqlite3.Connection, job_id: int | None = None
) -> list[dict[str, Any]]:
    """影子预填条：章未盖时只在这里显示，不得冒充正式硬度。"""
    if job_id:
        rows = conn.execute(
            """
            SELECT p.*, j.job_code, s.sample_code
            FROM hardness_prefill_strips p
            JOIN casting_jobs j ON j.id = p.job_id
            JOIN hardness_samples s ON s.id = p.sample_id
            WHERE p.job_id = ?
            ORDER BY p.id DESC
            """,
            (job_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT p.*, j.job_code, s.sample_code
            FROM hardness_prefill_strips p
            JOIN casting_jobs j ON j.id = p.job_id
            JOIN hardness_samples s ON s.id = p.sample_id
            ORDER BY p.id DESC
            LIMIT 120
            """
        ).fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]


def list_stamps(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT r.*, j.job_code
        FROM release_stamps r
        JOIN casting_jobs j ON j.id = r.job_id
        ORDER BY r.id DESC
        """
    ).fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]


def _hardness_stamped(conn: sqlite3.Connection, job_id: int) -> bool:
    row = conn.execute(
        "SELECT hardness_stamp FROM release_stamps WHERE job_id = ?", (job_id,)
    ).fetchone()
    return bool(row and int(row["hardness_stamp"]))


def take_sample(
    conn: sqlite3.Connection,
    *,
    sample_code: str,
    job_id: int,
    operator: str,
) -> dict[str, Any]:
    code = vld.lint_sample_code(require_non_empty(sample_code, "样号不能为空"))
    job = conn.execute(
        "SELECT * FROM casting_jobs WHERE id = ?", (job_id,)
    ).fetchone()
    if not job:
        raise RuleError("工单不存在")
    dup = conn.execute(
        "SELECT id FROM hardness_samples WHERE sample_code = ?", (code,)
    ).fetchone()
    if dup:
        raise RuleError("样号重复")
    now = utc_now()
    cur = conn.execute(
        """
        INSERT INTO hardness_samples
        (sample_code, job_id, taken_at, operator, result)
        VALUES (?,?,?,?, '待检')
        """,
        (code, job_id, now, operator),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM hardness_samples WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def record_prefill(
    conn: sqlite3.Connection,
    *,
    sample_id: int,
    shored_hb: float,
    claimed_pass: bool,
    operator: str,
) -> dict[str, Any]:
    """合格章未盖时的硬度数只能落影子预填条，不得进正式硬度栏。

    同一硬度样至多一条影子条；并发双写须由唯一约束锁死，后者被拒。
    """
    hb = vld.check_hardness(require_positive(shored_hb, "硬度读数须为正"))
    row = conn.execute(
        "SELECT * FROM hardness_samples WHERE id = ?", (sample_id,)
    ).fetchone()
    if not row:
        raise RuleError("硬度样不存在")
    job_id = int(row["job_id"])
    if _hardness_stamped(conn, job_id):
        raise RuleError("合格章已盖，硬度须走正式回填，不得再落影子预填")
    existing = conn.execute(
        "SELECT id FROM hardness_prefill_strips WHERE sample_id = ?", (sample_id,)
    ).fetchone()
    if existing:
        raise RuleError("该硬度样已有影子预填，禁止重复预填")
    now = utc_now()
    try:
        cur = conn.execute(
            """
            INSERT INTO hardness_prefill_strips
            (job_id, sample_id, shored_hb, status, claimed_pass, operator, created_at)
            VALUES (?,?,?,?,?,?,?)
            """,
            (
                job_id,
                sample_id,
                hb,
                PREFILL_SHADOW,
                1 if claimed_pass else 0,
                operator,
                now,
            ),
        )
    except sqlite3.IntegrityError as e:
        raise RuleError("该硬度样已有影子预填，禁止重复预填") from e
    conn.commit()
    return row_to_dict(
        conn.execute(
            "SELECT * FROM hardness_prefill_strips WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    )  # type: ignore[return-value]


def record_result(
    conn: sqlite3.Connection,
    *,
    sample_id: int,
    shored_hb: float,
    passed: bool,
    operator: str,
) -> dict[str, Any]:
    """正式硬度栏回填：须合格章已盖，与章态在同一事务内判定。

    章未盖则整单退回，正式硬度栏零改。
    """
    hb = vld.check_hardness(require_positive(shored_hb, "硬度读数须为正"))
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute(
            "SELECT * FROM hardness_samples WHERE id = ?", (sample_id,)
        ).fetchone()
        if not row:
            raise RuleError("硬度样不存在")
        job_id = int(row["job_id"])
        if not _hardness_stamped(conn, job_id):
            raise RuleError("合格章未盖，硬度栏禁预填：须先盖章再填硬度")
        result = "合格" if passed else "不合格"
        now = utc_now()
        conn.execute(
            """
            UPDATE hardness_samples
            SET shored_hb = ?, result = ?, resulted_at = ?, operator = ?
            WHERE id = ?
            """,
            (hb, result, now, operator, sample_id),
        )
        conn.execute(
            """
            UPDATE hardness_prefill_strips
            SET status = ?, upgraded_at = ?
            WHERE sample_id = ? AND status = ?
            """,
            (PREFILL_UPGRADED, now, sample_id, PREFILL_SHADOW),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return row_to_dict(
        conn.execute(
            "SELECT * FROM hardness_samples WHERE id = ?", (sample_id,)
        ).fetchone()
    )  # type: ignore[return-value]


def try_mark_release(
    conn: sqlite3.Connection, job_id: int, operator: str
) -> dict[str, Any]:
    job = conn.execute(
        "SELECT * FROM casting_jobs WHERE id = ?", (job_id,)
    ).fetchone()
    if not job:
        raise RuleError("工单不存在")
    if job["status"] != JOB_STATUS_DEMOLD:
        raise RuleError("须先进入待脱模才可盖脱模合格")
    pending = conn.execute(
        """
        SELECT COUNT(*) FROM hardness_samples
        WHERE job_id = ? AND result = '待检'
        """,
        (job_id,),
    ).fetchone()[0]
    if pending:
        raise RuleError("硬度样未全部回传，禁止盖脱模合格")
    if int(job["hardness_prefilled"]):
        raise RuleError("存在未盖章的硬度预填")
    stamp = conn.execute(
        "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
    ).fetchone()
    if not stamp:
        conn.execute(
            "INSERT INTO release_stamps (job_id) VALUES (?)", (job_id,)
        )
        stamp = conn.execute(
            "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
        ).fetchone()
    if not int(stamp["vacuum_stamp"]) or not int(stamp["hardness_stamp"]):
        raise RuleError("出库戳记不完整：须同时具备真空与硬度双戳")
    now = utc_now()
    conn.execute(
        """
        UPDATE casting_jobs
        SET status = ?, updated_at = ?, operator = ?
        WHERE id = ?
        """,
        (JOB_STATUS_RELEASE, now, operator, job_id),
    )
    conn.commit()
    from backend.casting import jobs as job_svc

    job_svc.append_timeline(conn, job_id, "合格待出", "脱模合格并进入待出库")
    conn.commit()
    return job_svc.get_job(conn, job_id)


def _upgrade_shadow_strips(
    conn: sqlite3.Connection, job_id: int, operator: str
) -> None:
    """盖章完成时把该工单的影子预填条原子升正到正式硬度栏。"""
    strips = conn.execute(
        """
        SELECT * FROM hardness_prefill_strips
        WHERE job_id = ? AND status = ?
        """,
        (job_id, PREFILL_SHADOW),
    ).fetchall()
    now = utc_now()
    for strip in strips:
        passed = float(strip["shored_hb"]) >= vld.HARDNESS_PASS_MIN_HB
        conn.execute(
            """
            UPDATE hardness_samples
            SET shored_hb = ?, result = ?, resulted_at = ?, operator = ?
            WHERE id = ? AND result = '待检'
            """,
            (
                float(strip["shored_hb"]),
                "合格" if passed else "不合格",
                now,
                operator,
                int(strip["sample_id"]),
            ),
        )
        conn.execute(
            """
            UPDATE hardness_prefill_strips
            SET status = ?, upgraded_at = ?
            WHERE id = ?
            """,
            (PREFILL_UPGRADED, now, int(strip["id"]),
            ),
        )


def stamp_release(
    conn: sqlite3.Connection,
    job_id: int,
    *,
    vacuum: bool,
    hardness: bool,
    operator: str,
) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
    ).fetchone()
    if not row:
        conn.execute("INSERT INTO release_stamps (job_id) VALUES (?)", (job_id,))
        row = conn.execute(
            "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
        ).fetchone()
    now = utc_now()
    conn.execute(
        """
        UPDATE release_stamps
        SET vacuum_stamp = ?, hardness_stamp = ?, stamped_at = ?, operator = ?
        WHERE job_id = ?
        """,
        (
            1 if vacuum else int(row["vacuum_stamp"]),
            1 if hardness else int(row["hardness_stamp"]),
            now,
            operator,
            job_id,
        ),
    )
    if hardness:
        _upgrade_shadow_strips(conn, job_id, operator)
    conn.commit()
    return row_to_dict(
        conn.execute(
            "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
        ).fetchone()
    )  # type: ignore[return-value]


def qa_tally(conn: sqlite3.Connection) -> dict[str, int]:
    """合格率口径：只计已盖合格章且正式硬度栏已回填的样。

    章未盖的影子预填既不计入合格数，也不进分母。
    """
    qualified = conn.execute(
        """
        SELECT COUNT(*) FROM hardness_samples s
        JOIN release_stamps r ON r.job_id = s.job_id
        WHERE r.hardness_stamp = 1 AND s.result = '合格'
        """
    ).fetchone()[0]
    denominator = conn.execute(
        """
        SELECT COUNT(*) FROM hardness_samples s
        JOIN release_stamps r ON r.job_id = s.job_id
        WHERE r.hardness_stamp = 1
        """
    ).fetchone()[0]
    return {"qualified": int(qualified), "denominator": int(denominator)}
