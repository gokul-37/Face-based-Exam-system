"""Tests for server-side exam timer enforcement and automatic submission."""

import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from werkzeug.security import generate_password_hash

from app import create_app
from config import TestConfig
from student import compute_remaining_seconds, is_attempt_expired


def extract_csrf(response) -> str:
    match = re.search(r'name="csrf-token" content="([^"]+)"', response.get_data(as_text=True))
    assert match
    return match.group(1)


def test_timer_helpers():
    now = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
    ends = (now + timedelta(minutes=5)).isoformat()
    assert compute_remaining_seconds(ends, now_dt=now) == 300
    assert not is_attempt_expired(ends, now_dt=now, grace_seconds=3)
    assert not is_attempt_expired(ends, now_dt=now + timedelta(minutes=5, seconds=1), grace_seconds=3)
    assert is_attempt_expired(ends, now_dt=now + timedelta(minutes=5, seconds=4), grace_seconds=3)


def test_expired_attempt_auto_submits_and_rejects_late_answer(tmp_path):
    db_file = tmp_path / "timer.db"

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = db_file

    app = create_app(LocalTestConfig)
    client = app.test_client()

    past_start = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()
    past_end = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat()

    conn = sqlite3.connect(str(db_file))
    admin_id = conn.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES ('Admin', 'a@t.local', ?, 'admin')",
        (generate_password_hash("Admin@123"),),
    ).lastrowid
    student_id = conn.execute(
        "INSERT INTO users (name, email, password_hash, role, webcam_consent) VALUES ('Stu', 's@t.local', ?, 'student', 1)",
        (generate_password_hash("Student@123"),),
    ).lastrowid
    exam_id = conn.execute(
        "INSERT INTO exams (title, duration_minutes, is_active, created_by) VALUES ('Timer Exam', 5, 1, ?)",
        (admin_id,),
    ).lastrowid
    qid = conn.execute(
        "INSERT INTO questions (exam_id, question_text, option_a, option_b, option_c, option_d, correct_option, marks) VALUES (?, 'Q1?', 'A', 'B', 'C', 'D', 'A', 5)",
        (exam_id,),
    ).lastrowid
    attempt_id = conn.execute(
        "INSERT INTO attempts (exam_id, student_id, started_at, ends_at, status) VALUES (?, ?, ?, ?, 'in_progress')",
        (exam_id, student_id, past_start, past_end),
    ).lastrowid
    conn.execute(
        "INSERT INTO answers (attempt_id, question_id, selected_option) VALUES (?, ?, 'A')",
        (attempt_id, qid),
    )
    conn.commit()
    conn.close()

    tok = extract_csrf(client.get("/login"))
    client.post("/login", data={"csrf_token": tok, "email": "s@t.local", "password": "Student@123"})
    # Refresh CSRF token after login (session.clear() rotates the session).
    tok = extract_csrf(client.get("/student/dashboard"))

    # Attempting to save after expiry triggers auto_submitted and returns 409
    late = client.post(
        f"/student/api/attempts/{attempt_id}/answer",
        json={"question_id": qid, "selected_option": "B"},
        headers={"X-CSRFToken": tok},
    )
    assert late.status_code == 409
    assert late.get_json()["expired"] is True

    conn = sqlite3.connect(str(db_file))
    status, score, total = conn.execute(
        "SELECT status, score, total_marks FROM attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    conn.close()
    assert status == "auto_submitted"
    assert score == 5
    assert total == 5
