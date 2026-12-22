"""Phase 2 tests: admin exam & MCQ question CRUD, RBAC, and student exam listing."""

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


def extract_csrf(response) -> str:
    html = response.get_data(as_text=True)
    match = re.search(r'name="csrf-token" content="([^"]+)"', html)
    assert match, "CSRF token meta tag not found"
    return match.group(1)


@pytest.fixture
def app(tmp_path):
    db_file = tmp_path / "test_phase2.db"

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = db_file

    application = create_app(LocalTestConfig)

    conn = sqlite3.connect(str(db_file))
    conn.executemany(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
        [
            ("Admin", "admin@test.local", generate_password_hash("Admin@123"), "admin"),
            ("Student", "student@test.local", generate_password_hash("Student@123"), "student"),
        ],
    )
    conn.commit()
    conn.close()
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, email, password):
    token = extract_csrf(client.get("/login"))
    resp = client.post(
        "/login",
        data={"csrf_token": token, "email": email, "password": password},
        follow_redirects=False,
    )
    assert resp.status_code == 302


def test_admin_exam_and_question_crud(app, client):
    login(client, "admin@test.local", "Admin@123")

    # Create exam
    token = extract_csrf(client.get("/admin/exams/new"))
    resp = client.post(
        "/admin/exams/new",
        data={
            "csrf_token": token,
            "title": "DBMS Quiz",
            "description": "Normalization and SQL",
            "duration_minutes": "20",
            "is_active": "1",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "DBMS Quiz" in resp.get_data(as_text=True)

    conn = sqlite3.connect(str(app.config["DATABASE_PATH"]))
    exam_id = conn.execute("SELECT id FROM exams WHERE title = 'DBMS Quiz'").fetchone()[0]
    conn.close()

    # Add question
    token = extract_csrf(client.get(f"/admin/exams/{exam_id}/questions"))
    add_q = client.post(
        f"/admin/exams/{exam_id}/questions",
        data={
            "csrf_token": token,
            "question_text": "What does SQL stand for?",
            "option_a": "Structured Query Language",
            "option_b": "Simple Quick Logic",
            "option_c": "Sequential Queue List",
            "option_d": "Standard Quality Link",
            "correct_option": "A",
            "marks": "2",
        },
        follow_redirects=True,
    )
    assert add_q.status_code == 200
    assert "What does SQL stand for?" in add_q.get_data(as_text=True)

    conn = sqlite3.connect(str(app.config["DATABASE_PATH"]))
    qid = conn.execute("SELECT id FROM questions WHERE exam_id = ?", (exam_id,)).fetchone()[0]
    conn.close()

    # Invalid correct_option rejected
    bad_q = client.post(
        f"/admin/exams/{exam_id}/questions",
        data={
            "csrf_token": token,
            "question_text": "Invalid option test?",
            "option_a": "1",
            "option_b": "2",
            "option_c": "3",
            "option_d": "4",
            "correct_option": "Z",
            "marks": "1",
        },
    )
    assert bad_q.status_code == 400

    # Edit question
    edit_page = client.get(f"/admin/exams/{exam_id}/questions/{qid}/edit")
    token = extract_csrf(edit_page)
    edit_resp = client.post(
        f"/admin/exams/{exam_id}/questions/{qid}/edit",
        data={
            "csrf_token": token,
            "question_text": "What does SQL stand for in databases?",
            "option_a": "Structured Query Language",
            "option_b": "Simple Quick Logic",
            "option_c": "Sequential Queue List",
            "option_d": "Standard Quality Link",
            "correct_option": "A",
            "marks": "3",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert "What does SQL stand for in databases?" in edit_resp.get_data(as_text=True)

    # Delete question
    token = extract_csrf(edit_resp)
    del_q = client.post(
        f"/admin/exams/{exam_id}/questions/{qid}/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert del_q.status_code == 200
    assert "What does SQL stand for in databases?" not in del_q.get_data(as_text=True)

    # Edit exam and hide it, then delete it
    token = extract_csrf(client.get(f"/admin/exams/{exam_id}/edit"))
    upd = client.post(
        f"/admin/exams/{exam_id}/edit",
        data={
            "csrf_token": token,
            "title": "DBMS Final",
            "description": "Updated",
            "duration_minutes": "30",
            "is_active": "0",
        },
        follow_redirects=True,
    )
    assert "DBMS Final" in upd.get_data(as_text=True)
    assert "Hidden" in upd.get_data(as_text=True)

    token = extract_csrf(upd)
    del_e = client.post(
        f"/admin/exams/{exam_id}/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert del_e.status_code == 200
    assert "Deleted exam" in del_e.get_data(as_text=True)
    assert "No exams created yet." in del_e.get_data(as_text=True)
    conn = sqlite3.connect(str(app.config["DATABASE_PATH"]))
    remaining = conn.execute("SELECT COUNT(*) FROM exams WHERE id = ?", (exam_id,)).fetchone()[0]
    conn.close()
    assert remaining == 0


def test_student_sees_active_exams_only_and_cannot_access_admin(app, client):
    conn = sqlite3.connect(str(app.config["DATABASE_PATH"]))
    admin_id = conn.execute("SELECT id FROM users WHERE role = 'admin'").fetchone()[0]
    cur1 = conn.execute(
        "INSERT INTO exams (title, duration_minutes, is_active, created_by) VALUES ('Active Exam', 15, 1, ?)",
        (admin_id,),
    )
    active_id = cur1.lastrowid
    cur2 = conn.execute(
        "INSERT INTO exams (title, duration_minutes, is_active, created_by) VALUES ('Draft Exam', 10, 0, ?)",
        (admin_id,),
    )
    draft_id = cur2.lastrowid
    conn.executemany(
        """
        INSERT INTO questions (exam_id, question_text, option_a, option_b, option_c, option_d, correct_option, marks)
        VALUES (?, 'Q?', 'A', 'B', 'C', 'D', 'B', 2)
        """,
        [(active_id,), (draft_id,)],
    )
    conn.commit()
    conn.close()

    login(client, "student@test.local", "Student@123")
    dash = client.get("/student/dashboard")
    html = dash.get_data(as_text=True)
    assert dash.status_code == 200
    assert "Active Exam" in html
    assert "Draft Exam" not in html
    assert "correct_option" not in html

    assert client.get("/admin/exams/new").status_code == 403
    assert client.get(f"/admin/exams/{active_id}/questions").status_code == 403
