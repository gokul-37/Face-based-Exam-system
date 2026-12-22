"""Unit tests for proctoring flag thresholds, incident deduplication, and ONNX checks."""

import re
import sqlite3
import sys
from pathlib import Path

import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from werkzeug.security import generate_password_hash

from app import create_app
from config import TestConfig
from db import init_db
from proctor import (
    FlagTracker,
    average_embeddings,
    check_face_quality,
    estimate_head_pose,
    estimate_head_yaw,
)
from scripts.download_models import is_valid_onnx


def test_face_absent_logs_once_after_threshold():
    tracker = FlagTracker(absent_seconds=5, multiple_faces_threshold=2, mismatch_limit=3)

    # First frame absent at t=0 -> starts timer, no flag yet
    assert tracker.evaluate_frame(1, now_ts=0.0, face_count=0) == []
    # t=3s -> still under 5s
    assert tracker.evaluate_frame(1, now_ts=3.0, face_count=0) == []
    # t=5s -> opens one face_absent event
    actions = tracker.evaluate_frame(1, now_ts=5.0, face_count=0)
    assert len(actions) == 1 and actions[0]["action"] == "open" and actions[0]["event_type"] == "face_absent"

    # Simulate DB open_events tracking
    tracker.get_state(1).open_events["face_absent"] = 101
    # Subsequent absent frames must NOT duplicate the event
    assert tracker.evaluate_frame(1, now_ts=7.0, face_count=0) == []
    # Face returns -> closes the incident
    close = tracker.evaluate_frame(1, now_ts=9.0, face_count=1)
    assert close == [{"action": "close", "event_type": "face_absent"}]


def test_multiple_faces_and_mismatch_deduplication():
    tracker = FlagTracker(absent_seconds=5, multiple_faces_threshold=2, mismatch_limit=3)

    # Multiple faces
    open_multi = tracker.evaluate_frame(2, now_ts=1.0, face_count=2)
    assert open_multi[0]["event_type"] == "multiple_faces"
    tracker.get_state(2).open_events["multiple_faces"] = 201
    assert tracker.evaluate_frame(2, now_ts=3.0, face_count=3) == []
    close_multi = tracker.evaluate_frame(2, now_ts=5.0, face_count=1)
    assert close_multi == [{"action": "close", "event_type": "multiple_faces"}]
    tracker.get_state(2).open_events.pop("multiple_faces")

    # Consecutive mismatches
    assert tracker.evaluate_frame(2, now_ts=7.0, face_count=1, matched=False, similarity=0.12) == []
    assert tracker.evaluate_frame(2, now_ts=9.0, face_count=1, matched=False, similarity=0.18) == []
    open_mm = tracker.evaluate_frame(2, now_ts=11.0, face_count=1, matched=False, similarity=0.15)
    assert open_mm[0]["event_type"] == "face_mismatch"
    tracker.get_state(2).open_events["face_mismatch"] = 202
    assert tracker.evaluate_frame(2, now_ts=13.0, face_count=1, matched=False, similarity=0.11) == []
    close_mm = tracker.evaluate_frame(2, now_ts=15.0, face_count=1, matched=True, similarity=0.74)
    assert close_mm == [{"action": "close", "event_type": "face_mismatch"}]


def test_camera_off_event_persisted_and_closed_in_db(tmp_path):
    db_file = tmp_path / "flags.db"
    init_db(db_file)
    conn = sqlite3.connect(str(db_file))
    conn.row_factory = sqlite3.Row
    uid = conn.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES ('S', 's@x.local', 'h', 'student')"
    ).lastrowid
    eid = conn.execute(
        "INSERT INTO exams (title, duration_minutes, created_by) VALUES ('E', 10, ?)", (uid,)
    ).lastrowid
    aid = conn.execute(
        "INSERT INTO attempts (exam_id, student_id, started_at, ends_at) VALUES (?, ?, '2026-01-01T00:00:00+00:00', '2026-01-01T00:10:00+00:00')",
        (eid, uid),
    ).lastrowid

    tracker = FlagTracker()
    actions1 = tracker.evaluate_camera_off(aid, "Permission revoked")
    tracker.apply_actions_to_db(conn, aid, actions1)
    # Second camera-off while already open must be ignored
    assert tracker.evaluate_camera_off(aid, "Still off") == []

    # When frame arrives again, camera_off closes
    actions2 = tracker.evaluate_frame(aid, now_ts=10.0, face_count=1)
    tracker.apply_actions_to_db(conn, aid, actions2)

    rows = conn.execute("SELECT event_type, ended_at FROM proctor_events WHERE attempt_id = ?", (aid,)).fetchall()
    conn.close()
    assert len(rows) == 1
    assert rows[0]["event_type"] == "camera_off"
    assert rows[0]["ended_at"] is not None


def test_is_valid_onnx_rejects_lfs_pointer(tmp_path):
    fake_lfs = tmp_path / "model.onnx"
    fake_lfs.write_text(
        "version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 38000000\n",
        encoding="utf-8",
    )
    ok, msg = is_valid_onnx(fake_lfs, min_bytes=100_000)
    assert not ok
    assert "Git LFS pointer" in msg


def test_head_yaw_estimation():
    # Layout: [x, y, w, h, right_eye_x, right_eye_y, left_eye_x, left_eye_y, nose_x, nose_y]
    center_face = np.array([100, 100, 120, 150, 130, 150, 190, 150, 160, 180], dtype=np.float32)
    right_face = np.array([100, 100, 120, 150, 130, 150, 190, 150, 186, 180], dtype=np.float32)
    left_face = np.array([100, 100, 120, 150, 130, 150, 190, 150, 134, 180], dtype=np.float32)

    assert estimate_head_yaw(center_face)[0] == "center"
    assert estimate_head_yaw(right_face)[0] == "right"
    assert estimate_head_yaw(left_face)[0] == "left"


def test_average_embeddings_is_unit_normalized():
    e1 = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
    e2 = np.array([[0.8, 0.2, 0.0]], dtype=np.float32)
    avg = average_embeddings([e1, e2])
    assert avg.shape == (1, 3)
    assert abs(float(np.linalg.norm(avg)) - 1.0) < 1e-5


def test_looking_sideways_and_mobile_phone_flags():
    tracker = FlagTracker(sideways_limit=1)

    # Immediate flag on clear sideways frame (sideways_limit=1)
    acts = tracker.evaluate_frame(3, now_ts=1.0, face_count=1, yaw_direction="right", matched=False, similarity=0.1)
    assert len(acts) == 1 and acts[0]["event_type"] == "looking_sideways"
    assert tracker.get_state(3).consecutive_mismatches == 0  # skipped during sideways turn
    tracker.get_state(3).open_events["looking_sideways"] = 301

    # Return to center closes looking_sideways
    close_side = tracker.evaluate_frame(3, now_ts=5.0, face_count=1, yaw_direction="center")
    assert close_side == [{"action": "close", "event_type": "looking_sideways"}]
    tracker.get_state(3).open_events.pop("looking_sideways")

    # Mobile phone opens once and deduplicates while visible
    phone_open = tracker.evaluate_frame(3, now_ts=7.0, face_count=1, phone_detected=True, phone_conf=0.78)
    assert phone_open == [{"action": "open", "event_type": "mobile_phone", "details": "Mobile phone detected in frame (conf 0.78)"}]
    tracker.get_state(3).open_events["mobile_phone"] = 302
    assert tracker.evaluate_frame(3, now_ts=9.0, face_count=1, phone_detected=True, phone_conf=0.81) == []
    assert tracker.evaluate_frame(3, now_ts=11.0, face_count=1, phone_detected=False) == [{"action": "close", "event_type": "mobile_phone"}]


def test_face_quality_rejects_dark_and_blurry_faces():
    # Low-confidence face rejected
    dark = np.full((300, 400, 3), 20, dtype=np.uint8)
    face_row = np.array([100, 80, 140, 160, 140, 130, 200, 130, 170, 160, 145, 200, 195, 200, 0.92], dtype=np.float32)
    ok_dark, msg_dark, _ = check_face_quality(dark, face_row)
    assert not ok_dark and "dark" in msg_dark.lower()

    # Bright but flat/blurry face rejected
    blurry = np.full((300, 400, 3), 140, dtype=np.uint8)
    ok_blur, msg_blur, _ = check_face_quality(blurry, face_row)
    assert not ok_blur and "blurry" in msg_blur.lower()

    # Low YuNet confidence rejected
    low_conf = face_row.copy()
    low_conf[14] = 0.60
    ok_conf, msg_conf, _ = check_face_quality(blurry, low_conf)
    assert not ok_conf and "not clearly visible" in msg_conf.lower()


def test_head_pose_detects_down_and_up():
    # eyes y=120, mouth y=200 => eye_to_mouth=80
    down_face = np.array([100, 80, 120, 160, 130, 120, 190, 120, 160, 182, 135, 200, 185, 200, 0.9], dtype=np.float32)
    up_face = np.array([100, 80, 120, 160, 130, 120, 190, 120, 160, 135, 135, 200, 185, 200, 0.9], dtype=np.float32)
    assert estimate_head_pose(down_face)[0] == "down"
    assert estimate_head_pose(up_face)[0] == "up"


def test_four_flags_auto_terminates_exam(tmp_path):
    db_file = tmp_path / "terminate.db"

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
        "INSERT INTO exams (title, duration_minutes, is_active, created_by) VALUES ('Stop Test', 10, 1, ?)",
        (admin_id,),
    ).lastrowid
    qid = conn.execute(
        "INSERT INTO questions (exam_id, question_text, option_a, option_b, option_c, option_d, correct_option, marks) VALUES (?, 'Q?', 'A', 'B', 'C', 'D', 'A', 2)",
        (exam_id,),
    ).lastrowid
    attempt_id = conn.execute(
        "INSERT INTO attempts (exam_id, student_id, started_at, ends_at, status) VALUES (?, ?, '2026-01-01T00:00:00+00:00', '2099-01-01T00:10:00+00:00', 'in_progress')",
        (exam_id, student_id),
    ).lastrowid
    # Pre-seed 3 flags + 1 saved correct answer
    conn.executemany(
        "INSERT INTO proctor_events (attempt_id, event_type, started_at, ended_at, details) VALUES (?, ?, '2026-01-01T00:01:00+00:00', '2026-01-01T00:01:10+00:00', 'prior')",
        [
            (attempt_id, "face_absent"),
            (attempt_id, "looking_sideways"),
            (attempt_id, "mobile_phone"),
        ],
    )
    conn.execute(
        "INSERT INTO answers (attempt_id, question_id, selected_option) VALUES (?, ?, 'A')",
        (attempt_id, qid),
    )
    conn.commit()
    conn.close()

    login_html = client.get("/login").get_data(as_text=True)
    tok = re.search(r'name="csrf-token" content="([^"]+)"', login_html).group(1)
    client.post("/login", data={"csrf_token": tok, "email": "s@t.local", "password": "Student@123"})
    dash_html = client.get("/student/dashboard").get_data(as_text=True)
    tok = re.search(r'name="csrf-token" content="([^"]+)"', dash_html).group(1)

    # Trigger 4th flag via camera-off endpoint
    resp = client.post(
        f"/student/api/attempts/{attempt_id}/camera-off",
        json={"reason": "Webcam stopped"},
        headers={"X-CSRFToken": tok},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["terminated"] is True
    assert body["flag_count"] == 4
    assert f"/student/attempts/{attempt_id}/result" in body["redirect"]

    conn = sqlite3.connect(str(db_file))
    status, score, total = conn.execute(
        "SELECT status, score, total_marks FROM attempts WHERE id = ?", (attempt_id,)
    ).fetchone()
    conn.close()
    assert status == "terminated"
    assert score == 2
    assert total == 2


def test_migrate_db_upgrades_old_constraints_preserving_data(tmp_path):
    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_file))
    conn.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN ('student', 'admin')),
            webcam_consent INTEGER NOT NULL DEFAULT 0, consent_at TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE exams (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
            duration_minutes INTEGER NOT NULL, is_active INTEGER NOT NULL DEFAULT 1,
            created_by INTEGER NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id INTEGER NOT NULL, student_id INTEGER NOT NULL,
            started_at TEXT NOT NULL, ends_at TEXT NOT NULL, submitted_at TEXT,
            status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'submitted', 'auto_submitted')),
            score INTEGER, total_marks INTEGER, verified_at TEXT
        );
        CREATE TABLE proctor_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, attempt_id INTEGER NOT NULL,
            event_type TEXT NOT NULL CHECK (event_type IN ('face_absent', 'multiple_faces', 'face_mismatch', 'camera_off')),
            started_at TEXT NOT NULL, ended_at TEXT, details TEXT NOT NULL DEFAULT ''
        );
        INSERT INTO users (name, email, password_hash, role) VALUES ('Old', 'o@t.local', 'h', 'student');
        INSERT INTO exams (title, duration_minutes, created_by) VALUES ('Old Exam', 10, 1);
        INSERT INTO attempts (exam_id, student_id, started_at, ends_at, status) VALUES (1, 1, 't1', 't2', 'submitted');
        INSERT INTO proctor_events (attempt_id, event_type, started_at, details) VALUES (1, 'face_absent', 't1', 'old');
        """
    )
    conn.commit()
    conn.close()

    # Run init_db (which triggers migrate_db)
    init_db(db_file)
    conn = sqlite3.connect(str(db_file))
    # Existing rows preserved
    assert conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM proctor_events").fetchone()[0] == 1
    # New values now accepted by CHECK constraints
    conn.execute("INSERT INTO attempts (exam_id, student_id, started_at, ends_at, status) VALUES (1, 1, 't1', 't2', 'terminated')")
    conn.execute("INSERT INTO proctor_events (attempt_id, event_type, started_at, details) VALUES (1, 'looking_sideways', 't1', 'left')")
    conn.execute("INSERT INTO proctor_events (attempt_id, event_type, started_at, details) VALUES (1, 'mobile_phone', 't1', 'phone')")
    conn.execute("INSERT INTO proctor_events (attempt_id, event_type, started_at, details) VALUES (1, 'tab_switch', 't1', 'tab')")
    conn.commit()
    conn.close()
