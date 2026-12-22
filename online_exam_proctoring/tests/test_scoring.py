"""Unit and route tests for automatic scoring and answer secrecy."""

import re
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from werkzeug.security import generate_password_hash

from app import create_app
from config import TestConfig
from student import calculate_score


def extract_csrf(response) -> str:
    html = response.get_data(as_text=True)
    match = re.search(r'name="csrf-token" content="([^"]+)"', html)
    assert match
    return match.group(1)


def test_calculate_score_pure():
    questions = [
        {"id": 1, "correct_option": "B", "marks": 2},
        {"id": 2, "correct_option": "A", "marks": 3},
        {"id": 3, "correct_option": "D", "marks": 1},
    ]
    score, total = calculate_score(questions, {1: "b", 2: "C", 3: None})
    assert score == 2
    assert total == 6


def test_exam_autosave_scoring_and_no_answer_leak(tmp_path):
    db_file = tmp_path / "score.db"

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = db_file

    app = create_app(LocalTestConfig)
    client = app.test_client()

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
        "INSERT INTO exams (title, duration_minutes, is_active, created_by) VALUES ('Scoring Test', 10, 1, ?)",
        (admin_id,),
    ).lastrowid
    q1 = conn.execute(
        "INSERT INTO questions (exam_id, question_text, option_a, option_b, option_c, option_d, correct_option, marks) VALUES (?, 'Q1?', 'OptA', 'OptB', 'OptC', 'OptD', 'B', 2)",
        (exam_id,),
    ).lastrowid
    q2 = conn.execute(
        "INSERT INTO questions (exam_id, question_text, option_a, option_b, option_c, option_d, correct_option, marks) VALUES (?, 'Q2?', '1', '2', '3', '4', 'D', 3)",
        (exam_id,),
    ).lastrowid
    conn.commit()
    conn.close()

    # Login student and simulate verified face session
    tok = extract_csrf(client.get("/login"))
    client.post("/login", data={"csrf_token": tok, "email": "s@t.local", "password": "Student@123"})
    with client.session_transaction() as sess:
        sess["verified_exams"] = {str(exam_id): "2099-01-01T00:00:00+00:00"}

    # Start exam
    tok = extract_csrf(client.get(f"/student/exams/{exam_id}/verify"))
    start = client.post(
        f"/student/exams/{exam_id}/start",
        data={"csrf_token": tok, "consent": "1"},
        follow_redirects=False,
    )
    assert start.status_code == 302
    attempt_url = start.headers["Location"]

    # Exam page must NEVER expose correct_option
    exam_page = client.get(attempt_url)
    html = exam_page.get_data(as_text=True)
    assert exam_page.status_code == 200
    assert "correct_option" not in html
    tok = extract_csrf(exam_page)

    attempt_id = int(attempt_url.rstrip("/").split("/")[-1])

    # Auto-save Q1 right (2 marks), Q2 wrong (0 marks)
    r1 = client.post(
        f"/student/api/attempts/{attempt_id}/answer",
        json={"question_id": q1, "selected_option": "B"},
        headers={"X-CSRFToken": tok},
    )
    r2 = client.post(
        f"/student/api/attempts/{attempt_id}/answer",
        json={"question_id": q2, "selected_option": "A"},
        headers={"X-CSRFToken": tok},
    )
    assert r1.status_code == 200 and r1.get_json()["ok"] is True
    assert r2.status_code == 200 and r2.get_json()["ok"] is True

    # Refresh persists saved answer
    refreshed = client.get(attempt_url).get_data(as_text=True)
    assert f'"{q1}": "B"' in refreshed or f'"{q1}":"B"' in refreshed

    # Submit and verify score = 2 / 5
    res = client.post(
        f"/student/attempts/{attempt_id}/submit",
        data={"csrf_token": tok},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert "2 / 5" in res.get_data(as_text=True)
