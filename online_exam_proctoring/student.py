"""Student blueprint: consent, face registration/verification, exam engine, monitoring, and results.

Security guarantees:
- All routes require the 'student' role.
- Server enforces exam deadline and auto-submits when time runs out.
- correct_option is NEVER sent to the browser or exposed in JSON responses.
- Only numeric SFace embeddings and event logs are stored (never raw images or video).
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from auth import role_required
from config import Config
from db import get_db
from proctor import (
    average_embeddings,
    check_face_quality,
    decode_data_url_image,
    decode_image_bytes,
    deserialize_embedding,
    estimate_head_pose,
    face_engine,
    flag_tracker,
    serialize_embedding,
    utc_now_iso,
)

student_bp = Blueprint("student", __name__, url_prefix="/student")


# =====================================================================
# Pure scoring & timer helpers (easy to unit-test directly)
# =====================================================================
def parse_iso_utc(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def compute_remaining_seconds(ends_at_iso: str, now_dt: datetime | None = None) -> int:
    now_dt = now_dt or datetime.now(timezone.utc)
    ends_at = parse_iso_utc(ends_at_iso)
    return max(0, int((ends_at - now_dt).total_seconds()))


def is_attempt_expired(
    ends_at_iso: str,
    now_dt: datetime | None = None,
    grace_seconds: int = Config.TIMER_GRACE_SECONDS,
) -> bool:
    now_dt = now_dt or datetime.now(timezone.utc)
    ends_at = parse_iso_utc(ends_at_iso)
    return now_dt >= (ends_at + timedelta(seconds=grace_seconds))


def calculate_score(questions: list[dict], selected_by_qid: dict[int, str | None]) -> tuple[int, int]:
    """Compute (score, total_marks) strictly on the server."""
    score = 0
    total_marks = 0
    for q in questions:
        marks = int(q["marks"])
        total_marks += marks
        chosen = selected_by_qid.get(int(q["id"]))
        if chosen and chosen.upper() == str(q["correct_option"]).upper():
            score += marks
    return score, total_marks


def finalize_attempt(db, attempt_id: int, status: str = "submitted") -> dict:
    """Grade all saved answers for an attempt and close any open proctor incidents."""
    attempt = db.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
    if attempt is None:
        abort(404)
    if attempt["status"] != "in_progress":
        return dict(attempt)

    questions = db.execute(
        "SELECT id, correct_option, marks FROM questions WHERE exam_id = ?",
        (attempt["exam_id"],),
    ).fetchall()
    answer_rows = db.execute(
        "SELECT question_id, selected_option FROM answers WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchall()
    selected = {int(r["question_id"]): r["selected_option"] for r in answer_rows}
    score, total_marks = calculate_score([dict(q) for q in questions], selected)

    now = utc_now_iso()
    db.execute(
        """
        UPDATE attempts
        SET status = ?, submitted_at = ?, score = ?, total_marks = ?
        WHERE id = ?
        """,
        (status, now, score, total_marks, attempt_id),
    )
    # Close any lingering open proctor events for this attempt.
    db.execute(
        "UPDATE proctor_events SET ended_at = ? WHERE attempt_id = ? AND ended_at IS NULL",
        (now, attempt_id),
    )
    db.commit()
    flag_tracker.clear_attempt(attempt_id)

    updated = db.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
    return dict(updated)


def _get_student_attempt_or_404(attempt_id: int):
    db = get_db()
    attempt = db.execute(
        """
        SELECT a.*, e.title AS exam_title, e.description AS exam_description,
               e.duration_minutes
        FROM attempts a
        JOIN exams e ON e.id = a.exam_id
        WHERE a.id = ? AND a.student_id = ?
        """,
        (attempt_id, g.user["id"]),
    ).fetchone()
    if attempt is None:
        abort(404)
    return attempt


def _extract_frame_from_request():
    """Accept either multipart file upload ('image') or JSON/form data URL ('frame')."""
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        return decode_data_url_image(payload.get("frame", ""))
    if "image" in request.files and request.files["image"].filename:
        return decode_image_bytes(request.files["image"].read())
    return decode_data_url_image(request.form.get("frame", ""))


def _verified_exam_map() -> dict[str, str]:
    return session.get("verified_exams", {})


def _mark_exam_verified(exam_id: int) -> None:
    mapping = dict(_verified_exam_map())
    mapping[str(exam_id)] = utc_now_iso()
    session["verified_exams"] = mapping


def _is_exam_verified_recently(exam_id: int, max_age_minutes: int = 30) -> str | None:
    ts = _verified_exam_map().get(str(exam_id))
    if not ts:
        return None
    try:
        verified_dt = parse_iso_utc(ts)
    except ValueError:
        return None
    if datetime.now(timezone.utc) - verified_dt <= timedelta(minutes=max_age_minutes):
        return ts
    return None


# =====================================================================
# Student Dashboard
# =====================================================================
@student_bp.route("/dashboard")
@role_required("student")
def dashboard():
    db = get_db()
    has_face = (
        db.execute(
            "SELECT 1 FROM face_embeddings WHERE user_id = ?", (g.user["id"],)
        ).fetchone()
        is not None
    )

    # Never select correct_option on student pages.
    exams = db.execute(
        """
        SELECT e.id, e.title, e.description, e.duration_minutes,
               COUNT(q.id) AS question_count,
               COALESCE(SUM(q.marks), 0) AS total_marks
        FROM exams e
        LEFT JOIN questions q ON q.exam_id = e.id
        WHERE e.is_active = 1
        GROUP BY e.id
        HAVING COUNT(q.id) > 0
        ORDER BY e.created_at DESC, e.id DESC
        """
    ).fetchall()

    attempts = db.execute(
        """
        SELECT a.id, a.exam_id, a.status, a.score, a.total_marks, a.started_at, a.submitted_at,
               e.title AS exam_title
        FROM attempts a
        JOIN exams e ON e.id = a.exam_id
        WHERE a.student_id = ?
        ORDER BY a.id DESC
        """,
        (g.user["id"],),
    ).fetchall()

    in_progress_by_exam = {
        a["exam_id"]: a["id"] for a in attempts if a["status"] == "in_progress"
    }

    return render_template(
        "student/dashboard.html",
        has_face=has_face,
        exams=exams,
        attempts=attempts,
        in_progress_by_exam=in_progress_by_exam,
        models_ready=face_engine.models_available,
    )


# =====================================================================
# Consent & Face Registration / Pre-Exam Verification (Phase 4)
# =====================================================================
@student_bp.route("/face/enroll", methods=["GET"])
@role_required("student")
def face_enroll_page():
    db = get_db()
    has_face = (
        db.execute(
            "SELECT 1 FROM face_embeddings WHERE user_id = ?", (g.user["id"],)
        ).fetchone()
        is not None
    )
    return render_template(
        "student/consent_verify.html",
        mode="enroll",
        exam=None,
        has_face=has_face,
        models_ready=face_engine.models_available,
        next_exam_id=request.args.get("exam_id", type=int),
    )


@student_bp.route("/api/consent", methods=["POST"])
@role_required("student")
def save_consent():
    db = get_db()
    now = utc_now_iso()
    db.execute(
        "UPDATE users SET webcam_consent = 1, consent_at = ? WHERE id = ?",
        (now, g.user["id"]),
    )
    db.commit()
    return jsonify({"ok": True, "consent_at": now})


@student_bp.route("/api/face/check", methods=["POST"])
@role_required("student")
def check_face_frame():
    """Strict visibility + multi-face check used during the 3D Face ID enrollment ring."""
    if not face_engine.models_available:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "OpenCV ONNX models are missing. Run scripts/download_models.py.",
                }
            ),
            503,
        )

    frame = _extract_frame_from_request()
    if frame is None:
        return jsonify({"ok": False, "error": "Invalid image frame."}), 400

    # Use sensitive monitoring threshold (0.55) so background faces are never ignored.
    faces = face_engine.detect_faces(frame, score_threshold=Config.YUNET_MONITOR_SCORE_THRESHOLD)
    count = int(len(faces))
    if count == 0:
        return jsonify(
            {
                "ok": False,
                "face_count": 0,
                "message": "No clear face detected. Look into the ring with good lighting.",
            }
        )
    if count >= Config.MULTIPLE_FACES_THRESHOLD:
        return jsonify(
            {
                "ok": False,
                "face_count": count,
                "message": f"Detected {count} faces. Only the student should be inside the 3D scan ring.",
            }
        )

    # Enforce brightness, sharpness, face size, confidence & landmark visibility.
    q_ok, q_msg, metrics = check_face_quality(frame, faces[0])
    if not q_ok:
        return jsonify({"ok": False, "face_count": 1, "message": q_msg, "metrics": metrics})

    return jsonify(
        {
            "ok": True,
            "face_count": 1,
            "metrics": metrics,
            "message": "Clear single face centered.",
        }
    )


@student_bp.route("/api/face/register", methods=["POST"])
@role_required("student")
def register_face():
    """Accept 1 or more pose frames, require 1 sharp face each, and store the averaged SFace embedding."""
    db = get_db()
    payload = request.get_json(silent=True) or {}
    consent = bool(payload.get("consent")) or bool(g.user["webcam_consent"])
    if not consent:
        return jsonify({"ok": False, "error": "Please give webcam consent first."}), 400

    if not face_engine.models_available:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "OpenCV ONNX models are missing. Run: python scripts/download_models.py",
                }
            ),
            503,
        )

    raw_frames = []
    if isinstance(payload.get("frames"), list) and payload["frames"]:
        for data_url in payload["frames"][:5]:
            img = decode_data_url_image(data_url)
            if img is not None:
                raw_frames.append(img)
    else:
        single = _extract_frame_from_request()
        if single is not None:
            raw_frames.append(single)

    if not raw_frames:
        return jsonify({"ok": False, "error": "No valid camera frame received."}), 400

    embeddings = []
    last_error = "Could not extract a clear face embedding."
    for img in raw_frames:
        result = face_engine.analyze_single_face(img, check_quality=True)
        if result["ok"]:
            embeddings.append(result["embedding"])
        else:
            last_error = result["error"]

    if not embeddings:
        return jsonify({"ok": False, "face_count": 0, "error": last_error}), 400

    # Average & L2-normalize across all valid pose captures for higher accuracy.
    final_embedding = average_embeddings(embeddings)

    now = utc_now_iso()
    db.execute(
        "UPDATE users SET webcam_consent = 1, consent_at = ? WHERE id = ?",
        (now, g.user["id"]),
    )
    emb_blob = serialize_embedding(final_embedding)
    db.execute(
        """
        INSERT INTO face_embeddings (user_id, embedding, model_name, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            embedding = excluded.embedding,
            model_name = excluded.model_name,
            updated_at = excluded.updated_at
        """,
        (g.user["id"], emb_blob, Config.SFACE_MODEL_NAME, now, now),
    )
    db.commit()
    return jsonify(
        {
            "ok": True,
            "face_count": 1,
            "poses_used": len(embeddings),
            "message": f"Reference face embedding saved using {len(embeddings)} pose sample(s) (no video stored).",
        }
    )


@student_bp.route("/exams/<int:exam_id>/verify", methods=["GET"])
@role_required("student")
def verify_for_exam(exam_id: int):
    db = get_db()
    exam = db.execute(
        """
        SELECT e.id, e.title, e.description, e.duration_minutes,
               COUNT(q.id) AS question_count,
               COALESCE(SUM(q.marks), 0) AS total_marks
        FROM exams e
        LEFT JOIN questions q ON q.exam_id = e.id
        WHERE e.id = ? AND e.is_active = 1
        GROUP BY e.id
        """,
        (exam_id,),
    ).fetchone()
    if exam is None or exam["question_count"] == 0:
        abort(404)

    has_face = (
        db.execute(
            "SELECT 1 FROM face_embeddings WHERE user_id = ?", (g.user["id"],)
        ).fetchone()
        is not None
    )
    verified_at = _is_exam_verified_recently(exam_id)

    return render_template(
        "student/consent_verify.html",
        mode="verify",
        exam=exam,
        has_face=has_face,
        verified_at=verified_at,
        models_ready=face_engine.models_available,
        next_exam_id=exam_id,
    )


@student_bp.route("/api/exams/<int:exam_id>/verify-face", methods=["POST"])
@role_required("student")
def api_verify_face(exam_id: int):
    db = get_db()
    ref_row = db.execute(
        "SELECT embedding FROM face_embeddings WHERE user_id = ?", (g.user["id"],)
    ).fetchone()
    if ref_row is None:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "No reference face registered yet. Please enroll your face first.",
                }
            ),
            400,
        )

    if not face_engine.models_available:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "OpenCV ONNX models are missing. Run: python scripts/download_models.py",
                }
            ),
            503,
        )

    frame = _extract_frame_from_request()
    if frame is None:
        return jsonify({"ok": False, "error": "No valid image frame received."}), 400

    result = face_engine.analyze_single_face(frame)
    if not result["ok"]:
        return jsonify(result), 400

    ref_emb = deserialize_embedding(ref_row["embedding"])
    similarity = face_engine.verify_similarity(ref_emb, result["embedding"])
    matched = similarity >= Config.SFACE_COSINE_THRESHOLD

    if matched:
        _mark_exam_verified(exam_id)
        return jsonify(
            {
                "ok": True,
                "matched": True,
                "similarity": round(similarity, 3),
                "threshold": Config.SFACE_COSINE_THRESHOLD,
                "message": f"Face verified (similarity {similarity:.2f}). You may start the exam.",
            }
        )

    return (
        jsonify(
            {
                "ok": False,
                "matched": False,
                "similarity": round(similarity, 3),
                "threshold": Config.SFACE_COSINE_THRESHOLD,
                "error": f"Face did not match reference profile (similarity {similarity:.2f}). Please try again in good lighting.",
            }
        ),
        401,
    )


# =====================================================================
# Start Exam, Exam Screen, Auto-Save, Live Monitoring & Submit (Phases 3 & 5)
# =====================================================================
@student_bp.route("/exams/<int:exam_id>/start", methods=["POST"])
@role_required("student")
def start_exam(exam_id: int):
    db = get_db()
    exam = db.execute(
        """
        SELECT e.*, COUNT(q.id) AS question_count
        FROM exams e
        LEFT JOIN questions q ON q.exam_id = e.id
        WHERE e.id = ? AND e.is_active = 1
        GROUP BY e.id
        """,
        (exam_id,),
    ).fetchone()
    if exam is None or exam["question_count"] == 0:
        abort(404)

    # Resume existing in-progress attempt if not expired.
    existing = db.execute(
        """
        SELECT * FROM attempts
        WHERE exam_id = ? AND student_id = ? AND status = 'in_progress'
        ORDER BY id DESC LIMIT 1
        """,
        (exam_id, g.user["id"]),
    ).fetchone()
    if existing is not None:
        if is_attempt_expired(existing["ends_at"]):
            finalize_attempt(db, existing["id"], status="auto_submitted")
            flash("Your previous attempt expired and was auto-submitted.", "warning")
            return redirect(url_for("student.view_result", attempt_id=existing["id"]))
        return redirect(url_for("student.take_exam", attempt_id=existing["id"]))

    # Require webcam consent and recent face verification before launching a new attempt.
    consent_checked = request.form.get("consent") == "1"
    if consent_checked and not g.user["webcam_consent"]:
        db.execute(
            "UPDATE users SET webcam_consent = 1, consent_at = ? WHERE id = ?",
            (utc_now_iso(), g.user["id"]),
        )
        db.commit()
    elif not consent_checked and not g.user["webcam_consent"]:
        flash("Please accept the webcam proctoring consent before starting.", "warning")
        return redirect(url_for("student.verify_for_exam", exam_id=exam_id))

    verified_at = _is_exam_verified_recently(exam_id)
    if verified_at is None:
        flash("Please verify your registered face before starting the exam.", "warning")
        return redirect(url_for("student.verify_for_exam", exam_id=exam_id))

    started_dt = datetime.now(timezone.utc).replace(microsecond=0)
    ends_dt = started_dt + timedelta(minutes=int(exam["duration_minutes"]))
    cur = db.execute(
        """
        INSERT INTO attempts (exam_id, student_id, started_at, ends_at, status, verified_at)
        VALUES (?, ?, ?, ?, 'in_progress', ?)
        """,
        (exam_id, g.user["id"], started_dt.isoformat(), ends_dt.isoformat(), verified_at),
    )
    db.commit()
    return redirect(url_for("student.take_exam", attempt_id=cur.lastrowid))


@student_bp.route("/attempts/<int:attempt_id>", methods=["GET"])
@role_required("student")
def take_exam(attempt_id: int):
    db = get_db()
    attempt = _get_student_attempt_or_404(attempt_id)

    if attempt["status"] != "in_progress":
        return redirect(url_for("student.view_result", attempt_id=attempt_id))

    if is_attempt_expired(attempt["ends_at"]):
        finalize_attempt(db, attempt_id, status="auto_submitted")
        flash("Time expired — your exam was automatically submitted.", "warning")
        return redirect(url_for("student.view_result", attempt_id=attempt_id))

    # IMPORTANT: NEVER select correct_option here.
    questions = db.execute(
        """
        SELECT id, question_text, option_a, option_b, option_c, option_d, marks
        FROM questions
        WHERE exam_id = ?
        ORDER BY id ASC
        """,
        (attempt["exam_id"],),
    ).fetchall()

    saved_rows = db.execute(
        "SELECT question_id, selected_option FROM answers WHERE attempt_id = ?",
        (attempt_id,),
    ).fetchall()
    saved_answers = {str(r["question_id"]): r["selected_option"] for r in saved_rows}

    events = db.execute(
        """
        SELECT event_type, started_at, ended_at, details
        FROM proctor_events
        WHERE attempt_id = ?
        ORDER BY id DESC
        LIMIT 20
        """,
        (attempt_id,),
    ).fetchall()
    flag_count = db.execute(
        "SELECT COUNT(*) FROM proctor_events WHERE attempt_id = ?", (attempt_id,)
    ).fetchone()[0]

    remaining_seconds = compute_remaining_seconds(attempt["ends_at"])

    return render_template(
        "student/exam.html",
        attempt=attempt,
        questions=[dict(q) for q in questions],
        saved_answers=saved_answers,
        remaining_seconds=remaining_seconds,
        frame_interval_ms=Config.FRAME_INTERVAL_SECONDS * 1000,
        events=[dict(ev) for ev in events],
        flag_count=flag_count,
        max_flags=Config.MAX_FLAGS_BEFORE_TERMINATE,
        phone_detection_ready=face_engine.phone_model_available,
    )


@student_bp.route("/api/attempts/<int:attempt_id>/answer", methods=["POST"])
@role_required("student")
def save_answer(attempt_id: int):
    db = get_db()
    attempt = _get_student_attempt_or_404(attempt_id)

    if attempt["status"] != "in_progress":
        return jsonify({"ok": False, "error": "Attempt already submitted."}), 409

    if is_attempt_expired(attempt["ends_at"]):
        finalize_attempt(db, attempt_id, status="auto_submitted")
        return jsonify({"ok": False, "expired": True, "redirect": url_for("student.view_result", attempt_id=attempt_id)}), 409

    payload = request.get_json(silent=True) or {}
    question_id = payload.get("question_id")
    selected_option = payload.get("selected_option")
    if selected_option is not None:
        selected_option = str(selected_option).upper()
        if selected_option not in ("A", "B", "C", "D"):
            return jsonify({"ok": False, "error": "Invalid option."}), 400

    valid_q = db.execute(
        "SELECT 1 FROM questions WHERE id = ? AND exam_id = ?",
        (question_id, attempt["exam_id"]),
    ).fetchone()
    if valid_q is None:
        return jsonify({"ok": False, "error": "Question does not belong to this exam."}), 404

    db.execute(
        """
        INSERT INTO answers (attempt_id, question_id, selected_option, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(attempt_id, question_id) DO UPDATE SET
            selected_option = excluded.selected_option,
            updated_at = excluded.updated_at
        """,
        (attempt_id, question_id, selected_option, utc_now_iso()),
    )
    db.commit()

    return jsonify(
        {
            "ok": True,
            "remaining_seconds": compute_remaining_seconds(attempt["ends_at"]),
            "saved_at": utc_now_iso(),
        }
    )


@student_bp.route("/api/attempts/<int:attempt_id>/frame", methods=["POST"])
@role_required("student")
def monitor_frame(attempt_id: int):
    """Receive one webcam frame every ~2s: check face count, sideways gaze, SFace match, and mobile phone.

    Auto-stops (terminates) the exam once Config.MAX_FLAGS_BEFORE_TERMINATE flags are logged.
    """
    db = get_db()
    attempt = _get_student_attempt_or_404(attempt_id)

    if attempt["status"] != "in_progress":
        return (
            jsonify(
                {
                    "ok": False,
                    "finished": True,
                    "terminated": attempt["status"] == "terminated",
                    "redirect": url_for("student.view_result", attempt_id=attempt_id),
                }
            ),
            409,
        )

    if is_attempt_expired(attempt["ends_at"]):
        finalize_attempt(db, attempt_id, status="auto_submitted")
        return jsonify({"ok": False, "expired": True, "redirect": url_for("student.view_result", attempt_id=attempt_id)}), 409

    if not face_engine.models_available:
        return jsonify({"ok": False, "error": "Models not installed."}), 503

    frame = _extract_frame_from_request()
    if frame is None:
        return jsonify({"ok": False, "error": "Invalid frame."}), 400

    # Use sensitive threshold (0.55) so a 2nd person standing behind the student is detected.
    faces = face_engine.detect_faces(frame, score_threshold=Config.YUNET_MONITOR_SCORE_THRESHOLD)
    face_count = int(len(faces))

    st = flag_tracker.get_state(attempt_id)
    matched: bool | None = None
    similarity: float | None = None
    yaw_direction = "center"
    yaw_ratio = 0.0
    pitch_ratio = 0.5

    # Estimate sideways / up / down head turn from YuNet 5-point landmarks.
    if face_count == 1:
        yaw_direction, yaw_ratio, pitch_ratio = estimate_head_pose(faces[0])

    # Periodically verify identity when looking forward (avoids side-profile false mismatches).
    should_verify = (
        face_count == 1
        and yaw_direction == "center"
        and (st.frame_count % Config.VERIFY_EVERY_N_FRAMES == 0)
    )
    if should_verify:
        ref_row = db.execute(
            "SELECT embedding FROM face_embeddings WHERE user_id = ?", (g.user["id"],)
        ).fetchone()
        if ref_row is not None:
            ref_emb = deserialize_embedding(ref_row["embedding"])
            live_emb = face_engine.extract_embedding(frame, faces[0])
            similarity = face_engine.verify_similarity(ref_emb, live_emb)
            matched = similarity >= Config.SFACE_COSINE_THRESHOLD

    # Run mobile phone detection (COCO class 67) every monitored frame at 480px.
    phone_detected: bool | None = None
    phone_conf = 0.0
    if face_engine.phone_model_available and (st.frame_count % Config.PHONE_DETECT_EVERY_N_FRAMES == 0):
        phone_detected, phone_conf = face_engine.detect_mobile_phone(frame)

    actions = flag_tracker.evaluate_frame(
        attempt_id=attempt_id,
        now_ts=time.monotonic(),
        face_count=face_count,
        matched=matched,
        similarity=similarity,
        yaw_direction=yaw_direction,
        phone_detected=phone_detected,
        phone_conf=phone_conf,
    )
    logged = flag_tracker.apply_actions_to_db(db, attempt_id, actions)
    total_flags = db.execute(
        "SELECT COUNT(*) FROM proctor_events WHERE attempt_id = ?", (attempt_id,)
    ).fetchone()[0]

    # Auto-stop exam if maximum flags reached.
    if total_flags >= Config.MAX_FLAGS_BEFORE_TERMINATE:
        finalize_attempt(db, attempt_id, status="terminated")
        return jsonify(
            {
                "ok": True,
                "terminated": True,
                "flag_count": total_flags,
                "max_flags": Config.MAX_FLAGS_BEFORE_TERMINATE,
                "logged_events": logged,
                "warning": f"Exam stopped automatically: {total_flags} / {Config.MAX_FLAGS_BEFORE_TERMINATE} flags reached.",
                "redirect": url_for("student.view_result", attempt_id=attempt_id),
            }
        )

    # Warning banner text for student.
    warning = None
    if phone_detected:
        warning = f"Mobile phone detected (conf {phone_conf:.2f})! Please keep phones out of sight."
    elif face_count == 0:
        warning = "No face detected. Please stay clearly visible inside the camera frame."
    elif face_count >= Config.MULTIPLE_FACES_THRESHOLD:
        warning = f"Multiple faces detected ({face_count}). Event recorded for review."
    elif yaw_direction in ("left", "right"):
        warning = f"Distraction detected: looking sideways ({yaw_direction}). Keep your eyes on the screen."
    elif yaw_direction in ("down", "up"):
        warning = f"Distraction detected: looking {yaw_direction} away from the screen."
    elif matched is False:
        warning = "Face verification mismatch detected. Please face the camera clearly."

    if warning and total_flags == Config.MAX_FLAGS_BEFORE_TERMINATE - 1:
        warning += f" ({total_flags}/{Config.MAX_FLAGS_BEFORE_TERMINATE} flags — 1 more stops the exam!)"

    return jsonify(
        {
            "ok": True,
            "terminated": False,
            "face_count": face_count,
            "yaw_direction": yaw_direction,
            "yaw_ratio": round(yaw_ratio, 3),
            "pitch_ratio": round(pitch_ratio, 3),
            "phone_detected": bool(phone_detected),
            "phone_conf": round(phone_conf, 2),
            "matched": matched,
            "similarity": round(similarity, 3) if similarity is not None else None,
            "warning": warning,
            "logged_events": logged,
            "flag_count": total_flags,
            "max_flags": Config.MAX_FLAGS_BEFORE_TERMINATE,
            "remaining_seconds": compute_remaining_seconds(attempt["ends_at"]),
        }
    )


@student_bp.route("/api/attempts/<int:attempt_id>/distraction", methods=["POST"])
@role_required("student")
def report_distraction(attempt_id: int):
    """Log browser tab switch / window blur distraction event (auto-stops at max flags)."""
    db = get_db()
    attempt = _get_student_attempt_or_404(attempt_id)
    if attempt["status"] != "in_progress":
        return jsonify({"ok": False, "finished": True}), 409

    payload = request.get_json(silent=True) or {}
    reason = str(payload.get("reason") or "Switched tab or left exam window")[:160]
    event_state = payload.get("state", "away")

    st = flag_tracker.get_state(attempt_id)
    if event_state == "returned":
        actions = (
            [{"action": "close", "event_type": "tab_switch"}]
            if "tab_switch" in st.open_events
            else []
        )
    else:
        actions = flag_tracker.evaluate_distraction(attempt_id, reason=reason)

    logged = flag_tracker.apply_actions_to_db(db, attempt_id, actions)
    total_flags = db.execute(
        "SELECT COUNT(*) FROM proctor_events WHERE attempt_id = ?", (attempt_id,)
    ).fetchone()[0]

    terminated = False
    redirect_url = None
    if total_flags >= Config.MAX_FLAGS_BEFORE_TERMINATE:
        finalize_attempt(db, attempt_id, status="terminated")
        terminated = True
        redirect_url = url_for("student.view_result", attempt_id=attempt_id)

    return jsonify(
        {
            "ok": True,
            "terminated": terminated,
            "redirect": redirect_url,
            "logged_events": logged,
            "flag_count": total_flags,
            "max_flags": Config.MAX_FLAGS_BEFORE_TERMINATE,
        }
    )


@student_bp.route("/api/attempts/<int:attempt_id>/camera-off", methods=["POST"])
@role_required("student")
def report_camera_off(attempt_id: int):
    db = get_db()
    attempt = _get_student_attempt_or_404(attempt_id)
    if attempt["status"] != "in_progress":
        return jsonify({"ok": False, "finished": True}), 409

    payload = request.get_json(silent=True) or {}
    reason = str(payload.get("reason") or "Webcam stopped or permission revoked")[:160]
    actions = flag_tracker.evaluate_camera_off(attempt_id, reason=reason)
    logged = flag_tracker.apply_actions_to_db(db, attempt_id, actions)
    total_flags = db.execute(
        "SELECT COUNT(*) FROM proctor_events WHERE attempt_id = ?", (attempt_id,)
    ).fetchone()[0]

    terminated = False
    redirect_url = None
    if total_flags >= Config.MAX_FLAGS_BEFORE_TERMINATE:
        finalize_attempt(db, attempt_id, status="terminated")
        terminated = True
        redirect_url = url_for("student.view_result", attempt_id=attempt_id)

    return jsonify(
        {
            "ok": True,
            "terminated": terminated,
            "redirect": redirect_url,
            "logged_events": logged,
            "flag_count": total_flags,
            "max_flags": Config.MAX_FLAGS_BEFORE_TERMINATE,
        }
    )


@student_bp.route("/attempts/<int:attempt_id>/submit", methods=["POST"])
@role_required("student")
def submit_exam(attempt_id: int):
    db = get_db()
    attempt = _get_student_attempt_or_404(attempt_id)
    if attempt["status"] == "in_progress":
        final_status = "auto_submitted" if is_attempt_expired(attempt["ends_at"]) else "submitted"
        finalize_attempt(db, attempt_id, status=final_status)
        flash("Your exam has been submitted and evaluated.", "success")
    return redirect(url_for("student.view_result", attempt_id=attempt_id))


@student_bp.route("/attempts/<int:attempt_id>/result", methods=["GET"])
@role_required("student")
def view_result(attempt_id: int):
    db = get_db()
    attempt = _get_student_attempt_or_404(attempt_id)
    if attempt["status"] == "in_progress":
        return redirect(url_for("student.take_exam", attempt_id=attempt_id))

    total_questions = db.execute(
        "SELECT COUNT(*) FROM questions WHERE exam_id = ?", (attempt["exam_id"],)
    ).fetchone()[0]
    answered_count = db.execute(
        "SELECT COUNT(*) FROM answers WHERE attempt_id = ? AND selected_option IS NOT NULL",
        (attempt_id,),
    ).fetchone()[0]
    flag_count = db.execute(
        "SELECT COUNT(*) FROM proctor_events WHERE attempt_id = ?", (attempt_id,)
    ).fetchone()[0]

    return render_template(
        "student/result.html",
        attempt=attempt,
        total_questions=total_questions,
        answered_count=answered_count,
        flag_count=flag_count,
    )
