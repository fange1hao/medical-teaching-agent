from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from app_config import DB_PATH, ensure_directories


def get_connection() -> sqlite3.Connection:
    ensure_directories()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_connection()
    with conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                student_no TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(name, student_no)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                case_id TEXT NOT NULL,
                case_title TEXT NOT NULL,
                chat_model TEXT NOT NULL,
                speech_model TEXT NOT NULL,
                total_score INTEGER NOT NULL,
                score_payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                FOREIGN KEY(student_id) REFERENCES students(id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                question_id TEXT NOT NULL,
                question_label TEXT NOT NULL,
                transcript TEXT NOT NULL,
                audio_path TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(session_id) REFERENCES sessions(id)
            )
            """
        )
    conn.close()


def upsert_student(name: str, student_no: str) -> int:
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_connection()
    with conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO students (name, student_no, created_at)
            VALUES (?, ?, ?)
            """,
            (name, student_no, now),
        )
        row = conn.execute(
            "SELECT id FROM students WHERE name = ? AND student_no = ?",
            (name, student_no),
        ).fetchone()
    conn.close()
    return int(row["id"])


def save_session_result(
    student_name: str,
    student_no: str,
    case_id: str,
    case_title: str,
    chat_model: str,
    speech_model: str,
    answers: list[dict[str, Any]],
    score_payload: dict[str, Any],
) -> int:
    student_id = upsert_student(student_name, student_no)
    created_at = datetime.now().isoformat(timespec="seconds")
    conn = get_connection()
    with conn:
        cursor = conn.execute(
            """
            INSERT INTO sessions (
                student_id, case_id, case_title, chat_model, speech_model,
                total_score, score_payload, created_at, completed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                student_id,
                case_id,
                case_title,
                chat_model,
                speech_model,
                int(score_payload["total_score"]),
                json.dumps(score_payload, ensure_ascii=False),
                created_at,
                created_at,
            ),
        )
        session_id = int(cursor.lastrowid)
        conn.executemany(
            """
            INSERT INTO answers (
                session_id, question_id, question_label, transcript, audio_path, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    session_id,
                    item["question_id"],
                    item["question_label"],
                    item["transcript"],
                    item["audio_path"],
                    created_at,
                )
                for item in answers
            ],
        )
    conn.close()
    return session_id


def list_session_results(limit: int = 200) -> list[dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT
            s.id AS session_id,
            s.completed_at,
            s.case_title,
            s.total_score,
            s.score_payload,
            stu.name AS student_name,
            stu.student_no
        FROM sessions s
        JOIN students stu ON stu.id = s.student_id
        ORDER BY s.completed_at DESC, s.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    conn.close()

    results: list[dict[str, Any]] = []
    for row in rows:
        payload_text = row["score_payload"] or "{}"
        try:
            payload = json.loads(payload_text)
        except json.JSONDecodeError:
            payload = {}

        suggestions = payload.get("suggestions") or []
        summary = str(payload.get("summary") or "")
        results.append(
            {
                "session_id": int(row["session_id"]),
                "completed_at": row["completed_at"],
                "student_name": row["student_name"],
                "student_no": row["student_no"],
                "case_title": row["case_title"],
                "total_score": int(row["total_score"]),
                "summary": summary,
                "suggestions": "；".join(str(item) for item in suggestions[:2]),
            }
        )
    return results


def update_session_result(
    session_id: int,
    *,
    completed_at: str,
    student_name: str,
    student_no: str,
    case_title: str,
    total_score: int,
    summary: str,
    suggestions_text: str,
) -> None:
    student_id = upsert_student(student_name, student_no)
    conn = get_connection()
    with conn:
        row = conn.execute(
            "SELECT score_payload FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"未找到记录 ID：{session_id}")

        payload_text = row["score_payload"] or "{}"
        try:
            payload = json.loads(payload_text)
        except json.JSONDecodeError:
            payload = {}

        suggestions = [
            item.strip()
            for item in str(suggestions_text).replace("\n", "；").split("；")
            if item.strip()
        ]

        payload["summary"] = str(summary).strip()
        payload["suggestions"] = suggestions
        payload["total_score"] = int(total_score)

        conn.execute(
            """
            UPDATE sessions
            SET student_id = ?, case_title = ?, total_score = ?, score_payload = ?, completed_at = ?
            WHERE id = ?
            """,
            (
                student_id,
                str(case_title).strip(),
                int(total_score),
                json.dumps(payload, ensure_ascii=False),
                str(completed_at).strip(),
                int(session_id),
            ),
        )
    conn.close()


def delete_session_result(session_id: int) -> None:
    conn = get_connection()
    with conn:
        conn.execute("DELETE FROM answers WHERE session_id = ?", (int(session_id),))
        conn.execute("DELETE FROM sessions WHERE id = ?", (int(session_id),))
    conn.close()
