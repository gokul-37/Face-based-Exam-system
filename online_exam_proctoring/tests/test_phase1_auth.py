"""Phase 1 tests: database schema, password hashing, auth, CSRF, and RBAC."""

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


EXPECTED_TABLES = {
    "users",
    "face_embeddings",
    "exams",
    "questions",
    "attempts",
    "answers",
    "proctor_events",
}


def extract_csrf(response) -> str:
    html = response.get_data(as_text=True)
    match = re.search(r'name="csrf-token" content="([^"]+)"', html)
    assert match, "CSRF token meta tag not found in HTML response"
    return match.group(1)


@pytest.fixture
def app(tmp_path):
    db_file = tmp_path / "test_exam.db"

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = db_file

    application = create_app(LocalTestConfig)

    # Seed one admin account directly for RBAC testing.
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
        ("Test Admin", "admin@test.local", generate_password_hash("Admin@123")),
    )
    conn.commit()
    conn.close()

    return application


@pytest.fixture
def client(app):
    return app.test_client()


def register_student(client, name="Riya Sharma", email="riya@test.local", password="Password123"):
    token = extract_csrf(client.get("/register"))
    return client.post(
        "/register",
        data={
            "csrf_token": token,
            "name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
            "role": "admin",  # Attempted privilege escalation must be ignored
        },
        follow_redirects=False,
    )


def login_user(client, email, password):
    token = extract_csrf(client.get("/login"))
    return client.post(
        "/login",
        data={
            "csrf_token": token,
            "email": email,
            "password": password,
        },
        follow_redirects=False,
    )


def test_schema_has_all_seven_tables(app):
    conn = sqlite3.connect(str(app.config["DATABASE_PATH"]))
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    conn.close()
    assert EXPECTED_TABLES.issubset({row[0] for row in rows})


def test_register_hashes_password_and_forces_student_role(app, client):
    resp = register_student(client)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    conn = sqlite3.connect(str(app.config["DATABASE_PATH"]))
    row = conn.execute(
        "SELECT password_hash, role FROM users WHERE email = ?", ("riya@test.local",)
    ).fetchone()
    conn.close()
    assert row is not None
    assert row[0] != "Password123"
    assert row[1] == "student"


def test_duplicate_email_rejected(client):
    assert register_student(client).status_code == 302
    resp = register_student(client)
    assert resp.status_code == 200
    assert "already exists" in resp.get_data(as_text=True)


def test_invalid_login_rejected(client):
    register_student(client)
    resp = login_user(client, "riya@test.local", "WrongPassword")
    assert resp.status_code == 401
    assert "Invalid email or password" in resp.get_data(as_text=True)


def test_csrf_required_on_post(client):
    resp = client.post(
        "/login",
        data={"email": "admin@test.local", "password": "Admin@123"},
    )
    assert resp.status_code == 400


def test_rbac_student_cannot_access_admin(client):
    register_student(client)
    resp = login_user(client, "riya@test.local", "Password123")
    assert resp.status_code == 302
    assert "/student/dashboard" in resp.headers["Location"]

    assert client.get("/student/dashboard").status_code == 200
    assert client.get("/admin/dashboard").status_code == 403


def test_rbac_admin_and_logout(client):
    resp = login_user(client, "admin@test.local", "Admin@123")
    assert resp.status_code == 302
    assert "/admin/dashboard" in resp.headers["Location"]

    dash = client.get("/admin/dashboard")
    assert dash.status_code == 200
    assert client.get("/student/dashboard").status_code == 403

    token = extract_csrf(dash)
    logout_resp = client.post("/logout", data={"csrf_token": token}, follow_redirects=False)
    assert logout_resp.status_code == 302
    assert "/login" in logout_resp.headers["Location"]
    assert client.get("/admin/dashboard").status_code == 302
