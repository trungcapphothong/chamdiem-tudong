"""SQLite database schema and persistence helpers."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config import (
    DB_PATH,
    DEFAULT_GEMINI_API_KEY,
    DEFAULT_GEMINI_MODEL,
    SCAN_INBOX_DIR,
    ensure_directories,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def short_id(prefix: str = "") -> str:
    token = uuid.uuid4().hex[:8].upper()
    return f"{prefix}{token}" if prefix else token


@contextmanager
def get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    ensure_directories()
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS exams (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT 'Toán học',
                school_name TEXT NOT NULL DEFAULT 'TRƯỜNG TRUNG CẤP PHỔ THÔNG',
                grade_class TEXT NOT NULL DEFAULT '',
                mode TEXT NOT NULL DEFAULT 'standard_sheet',
                pages_per_paper INTEGER NOT NULL DEFAULT 2,
                config_json TEXT NOT NULL DEFAULT '{}',
                answer_keys_json TEXT NOT NULL DEFAULT '{}',
                students_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS batches (
                id TEXT PRIMARY KEY,
                exam_id TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'upload',
                filename TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                total_pages INTEGER NOT NULL DEFAULT 0,
                total_papers INTEGER NOT NULL DEFAULT 0,
                processed_papers INTEGER NOT NULL DEFAULT 0,
                error_message TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                completed_at TEXT NOT NULL DEFAULT '',
                FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS submissions (
                id TEXT PRIMARY KEY,
                exam_id TEXT NOT NULL,
                batch_id TEXT NOT NULL,
                paper_index INTEGER NOT NULL DEFAULT 1,
                sbd TEXT NOT NULL DEFAULT '',
                student_name TEXT NOT NULL DEFAULT '',
                student_class TEXT NOT NULL DEFAULT '',
                exam_code TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'graded',
                review_reasons_json TEXT NOT NULL DEFAULT '[]',
                mcq_score REAL NOT NULL DEFAULT 0.0,
                tf_score REAL NOT NULL DEFAULT 0.0,
                short_score REAL NOT NULL DEFAULT 0.0,
                essay_score REAL NOT NULL DEFAULT 0.0,
                total_score REAL NOT NULL DEFAULT 0.0,
                max_score REAL NOT NULL DEFAULT 10.0,
                details_json TEXT NOT NULL DEFAULT '{}',
                pages_json TEXT NOT NULL DEFAULT '{}',
                teacher_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
                FOREIGN KEY (batch_id) REFERENCES batches(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_submissions_exam ON submissions(exam_id);
            CREATE INDEX IF NOT EXISTS idx_submissions_batch ON submissions(batch_id);
            CREATE INDEX IF NOT EXISTS idx_batches_exam ON batches(exam_id);
            """
        )
        defaults = {
            "gemini_api_key": DEFAULT_GEMINI_API_KEY,
            "gemini_model": DEFAULT_GEMINI_MODEL,
            "scan_inbox_dir": str(SCAN_INBOX_DIR),
            "auto_watch_enabled": "true",
            "active_watch_exam_id": "",
            "school_name_default": "TRƯỜNG TRUNG CẤP PHỔ THÔNG",
            "omr_fill_threshold": "0.34",
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (k, v),
            )


def _deserialize_exam(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "subject": row["subject"],
        "school_name": row["school_name"],
        "grade_class": row["grade_class"],
        "mode": row["mode"],
        "pages_per_paper": row["pages_per_paper"],
        "config": json.loads(row["config_json"] or "{}"),
        "answer_keys": json.loads(row["answer_keys_json"] or "{}"),
        "students": json.loads(row["students_json"] or "{}"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _deserialize_submission(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "exam_id": row["exam_id"],
        "batch_id": row["batch_id"],
        "paper_index": row["paper_index"],
        "sbd": row["sbd"],
        "student_name": row["student_name"],
        "student_class": row["student_class"],
        "exam_code": row["exam_code"],
        "status": row["status"],
        "review_reasons": json.loads(row["review_reasons_json"] or "[]"),
        "mcq_score": row["mcq_score"],
        "tf_score": row["tf_score"],
        "short_score": row["short_score"],
        "essay_score": row["essay_score"],
        "total_score": row["total_score"],
        "max_score": row["max_score"],
        "details": json.loads(row["details_json"] or "{}"),
        "pages": json.loads(row["pages_json"] or "{}"),
        "teacher_note": row["teacher_note"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_exams(db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT e.*,
                   (SELECT COUNT(*) FROM submissions s WHERE s.exam_id = e.id) AS submission_count,
                   (SELECT COUNT(*) FROM submissions s WHERE s.exam_id = e.id AND s.status = 'needs_review') AS needs_review_count
            FROM exams e
            ORDER BY e.updated_at DESC
            """
        ).fetchall()
        result = []
        for row in rows:
            item = _deserialize_exam(row)
            item["submission_count"] = row["submission_count"]
            item["needs_review_count"] = row["needs_review_count"]
            result.append(item)
        return result


def get_exam(exam_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()
        if not row:
            return None
        return _deserialize_exam(row)


def create_exam(data: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    exam_id = data.get("id") or short_id("EX")
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO exams (
                id, name, subject, school_name, grade_class, mode,
                pages_per_paper, config_json, answer_keys_json, students_json,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exam_id,
                data["name"],
                data.get("subject", "Toán học"),
                data.get("school_name", "TRƯỜNG TRUNG CẤP PHỔ THÔNG"),
                data.get("grade_class", ""),
                data.get("mode", "standard_sheet"),
                int(data.get("pages_per_paper", 2)),
                json.dumps(data.get("config", {}), ensure_ascii=False),
                json.dumps(data.get("answer_keys", {}), ensure_ascii=False),
                json.dumps(data.get("students", {}), ensure_ascii=False),
                now,
                now,
            ),
        )
    return get_exam(exam_id, db_path)  # type: ignore[return-value]


def update_exam(exam_id: str, patch: dict[str, Any], db_path: Path | None = None) -> dict[str, Any] | None:
    existing = get_exam(exam_id, db_path)
    if not existing:
        return None
    merged = {**existing, **{k: v for k, v in patch.items() if v is not None}}
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE exams
            SET name = ?, subject = ?, school_name = ?, grade_class = ?,
                mode = ?, pages_per_paper = ?, config_json = ?,
                answer_keys_json = ?, students_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                merged["name"],
                merged["subject"],
                merged["school_name"],
                merged["grade_class"],
                merged["mode"],
                int(merged["pages_per_paper"]),
                json.dumps(merged["config"], ensure_ascii=False),
                json.dumps(merged["answer_keys"], ensure_ascii=False),
                json.dumps(merged["students"], ensure_ascii=False),
                now,
                exam_id,
            ),
        )
    return get_exam(exam_id, db_path)


def delete_exam(exam_id: str, db_path: Path | None = None) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM exams WHERE id = ?", (exam_id,))
        return cur.rowcount > 0


def create_batch(
    exam_id: str,
    filename: str,
    source: str = "upload",
    db_path: Path | None = None,
) -> dict[str, Any]:
    batch_id = short_id("BT")
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO batches (id, exam_id, source, filename, status, created_at)
            VALUES (?, ?, ?, ?, 'queued', ?)
            """,
            (batch_id, exam_id, source, filename, now),
        )
    return get_batch(batch_id, db_path)  # type: ignore[return-value]


def update_batch(batch_id: str, patch: dict[str, Any], db_path: Path | None = None) -> dict[str, Any] | None:
    allowed = {
        "status",
        "total_pages",
        "total_papers",
        "processed_papers",
        "error_message",
        "completed_at",
    }
    fields = {k: v for k, v in patch.items() if k in allowed}
    if not fields:
        return get_batch(batch_id, db_path)
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [batch_id]
    with get_conn(db_path) as conn:
        conn.execute(f"UPDATE batches SET {set_clause} WHERE id = ?", values)
    return get_batch(batch_id, db_path)


def get_batch(batch_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        return dict(row) if row else None


def list_batches(exam_id: str | None = None, db_path: Path | None = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        if exam_id:
            rows = conn.execute(
                "SELECT * FROM batches WHERE exam_id = ? ORDER BY created_at DESC LIMIT 50",
                (exam_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM batches ORDER BY created_at DESC LIMIT 50"
            ).fetchall()
        return [dict(r) for r in rows]


def create_submission(data: dict[str, Any], db_path: Path | None = None) -> dict[str, Any]:
    sub_id = data.get("id") or short_id("SB")
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO submissions (
                id, exam_id, batch_id, paper_index, sbd, student_name, student_class,
                exam_code, status, review_reasons_json, mcq_score, tf_score,
                short_score, essay_score, total_score, max_score, details_json,
                pages_json, teacher_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sub_id,
                data["exam_id"],
                data["batch_id"],
                int(data.get("paper_index", 1)),
                data.get("sbd", ""),
                data.get("student_name", ""),
                data.get("student_class", ""),
                data.get("exam_code", ""),
                data.get("status", "graded"),
                json.dumps(data.get("review_reasons", []), ensure_ascii=False),
                float(data.get("mcq_score", 0.0)),
                float(data.get("tf_score", 0.0)),
                float(data.get("short_score", 0.0)),
                float(data.get("essay_score", 0.0)),
                float(data.get("total_score", 0.0)),
                float(data.get("max_score", 10.0)),
                json.dumps(data.get("details", {}), ensure_ascii=False),
                json.dumps(data.get("pages", {}), ensure_ascii=False),
                data.get("teacher_note", ""),
                now,
                now,
            ),
        )
    return get_submission(sub_id, db_path)  # type: ignore[return-value]


def get_submission(sub_id: str, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM submissions WHERE id = ?", (sub_id,)).fetchone()
        return _deserialize_submission(row) if row else None


def list_submissions(
    exam_id: str | None = None,
    status: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    query = "SELECT * FROM submissions WHERE 1=1"
    params: list[Any] = []
    if exam_id:
        query += " AND exam_id = ?"
        params.append(exam_id)
    if status:
        query += " AND status = ?"
        params.append(status)
    query += " ORDER BY paper_index ASC, created_at DESC"
    with get_conn(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [_deserialize_submission(r) for r in rows]


def update_submission(
    sub_id: str, patch: dict[str, Any], db_path: Path | None = None
) -> dict[str, Any] | None:
    existing = get_submission(sub_id, db_path)
    if not existing:
        return None
    merged = {**existing, **{k: v for k, v in patch.items() if v is not None}}
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            UPDATE submissions
            SET sbd = ?, student_name = ?, student_class = ?, exam_code = ?,
                status = ?, review_reasons_json = ?, mcq_score = ?, tf_score = ?,
                short_score = ?, essay_score = ?, total_score = ?, max_score = ?,
                details_json = ?, pages_json = ?, teacher_note = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                merged["sbd"],
                merged["student_name"],
                merged["student_class"],
                merged["exam_code"],
                merged["status"],
                json.dumps(merged["review_reasons"], ensure_ascii=False),
                float(merged["mcq_score"]),
                float(merged["tf_score"]),
                float(merged["short_score"]),
                float(merged["essay_score"]),
                float(merged["total_score"]),
                float(merged["max_score"]),
                json.dumps(merged["details"], ensure_ascii=False),
                json.dumps(merged["pages"], ensure_ascii=False),
                merged["teacher_note"],
                now,
                sub_id,
            ),
        )
    return get_submission(sub_id, db_path)


def delete_submission(sub_id: str, db_path: Path | None = None) -> bool:
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM submissions WHERE id = ?", (sub_id,))
        return cur.rowcount > 0


def get_settings(db_path: Path | None = None) -> dict[str, str]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}


def update_settings(patch: dict[str, Any], db_path: Path | None = None) -> dict[str, str]:
    with get_conn(db_path) as conn:
        for k, v in patch.items():
            if v is None:
                continue
            val = "true" if v is True else "false" if v is False else str(v)
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (k, val),
            )
    return get_settings(db_path)
