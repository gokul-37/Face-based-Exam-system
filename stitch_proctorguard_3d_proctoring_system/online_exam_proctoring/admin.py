"""Admin blueprint: exam management and MCQ question CRUD.

All routes in this blueprint require the 'admin' role.
"""

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from auth import role_required
from db import get_db

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

VALID_OPTIONS = ("A", "B", "C", "D")


def _get_exam_or_404(exam_id: int):
    db = get_db()
    exam = db.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()
    if exam is None:
        abort(404)
    return exam


def _parse_exam_form(form):
    title = form.get("title", "").strip()
    description = form.get("description", "").strip()
    raw_duration = form.get("duration_minutes", "").strip()
    is_active = 1 if form.get("is_active") == "1" else 0

    errors = []
    if len(title) < 3:
        errors.append("Exam title must be at least 3 characters.")

    try:
        duration_minutes = int(raw_duration)
        if duration_minutes < 1 or duration_minutes > 300:
            errors.append("Duration must be between 1 and 300 minutes.")
    except ValueError:
        duration_minutes = 0
        errors.append("Duration must be a whole number of minutes.")

    return {
        "title": title,
        "description": description,
        "duration_minutes": duration_minutes,
        "is_active": is_active,
    }, errors


def _parse_question_form(form):
    question_text = form.get("question_text", "").strip()
    option_a = form.get("option_a", "").strip()
    option_b = form.get("option_b", "").strip()
    option_c = form.get("option_c", "").strip()
    option_d = form.get("option_d", "").strip()
    correct_option = form.get("correct_option", "").strip().upper()
    raw_marks = form.get("marks", "1").strip()

    errors = []
    if len(question_text) < 5:
        errors.append("Question text must be at least 5 characters.")
    if not all([option_a, option_b, option_c, option_d]):
        errors.append("All four options (A, B, C, D) are required.")
    if correct_option not in VALID_OPTIONS:
        errors.append("Correct option must be A, B, C, or D.")

    try:
        marks = int(raw_marks)
        if marks < 1 or marks > 100:
            errors.append("Marks must be between 1 and 100.")
    except ValueError:
        marks = 1
        errors.append("Marks must be a whole number.")

    return {
        "question_text": question_text,
        "option_a": option_a,
        "option_b": option_b,
        "option_c": option_c,
        "option_d": option_d,
        "correct_option": correct_option,
        "marks": marks,
    }, errors


@admin_bp.route("/dashboard")
@role_required("admin")
def dashboard():
    db = get_db()
    stats = {
        "students": db.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'student'"
        ).fetchone()[0],
        "exams": db.execute("SELECT COUNT(*) FROM exams").fetchone()[0],
        "questions": db.execute("SELECT COUNT(*) FROM questions").fetchone()[0],
        "attempts": db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0],
        "flags": db.execute("SELECT COUNT(*) FROM proctor_events").fetchone()[0],
    }

    exams = db.execute(
        """
        SELECT e.*,
               COUNT(q.id) AS question_count,
               COALESCE(SUM(q.marks), 0) AS total_marks
        FROM exams e
        LEFT JOIN questions q ON q.exam_id = e.id
        GROUP BY e.id
        ORDER BY e.created_at DESC, e.id DESC
        """
    ).fetchall()

    results = db.execute(
        """
        SELECT a.id, a.status, a.score, a.total_marks, a.started_at, a.submitted_at,
               u.name AS student_name, u.email AS student_email,
               e.title AS exam_title,
               (SELECT COUNT(*) FROM proctor_events pe WHERE pe.attempt_id = a.id) AS flag_count
        FROM attempts a
        JOIN users u ON u.id = a.student_id
        JOIN exams e ON e.id = a.exam_id
        ORDER BY a.id DESC
        """
    ).fetchall()

    students = db.execute(
        """
        SELECT u.id, u.name, u.email, u.webcam_consent, u.created_at,
               CASE WHEN f.id IS NOT NULL THEN 1 ELSE 0 END AS has_face,
               f.updated_at AS face_updated_at
        FROM users u
        LEFT JOIN face_embeddings f ON f.user_id = u.id
        WHERE u.role = 'student'
        ORDER BY u.id DESC
        """
    ).fetchall()

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        exams=exams,
        results=results,
        students=students,
    )


@admin_bp.route("/exams/new", methods=["GET", "POST"])
@role_required("admin")
def create_exam():
    if request.method == "POST":
        data, errors = _parse_exam_form(request.form)
        if errors:
            for err in errors:
                flash(err, "error")
            return render_template("admin/exam_form.html", mode="create", exam=data), 400

        db = get_db()
        cur = db.execute(
            """
            INSERT INTO exams (title, description, duration_minutes, is_active, created_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                data["title"],
                data["description"],
                data["duration_minutes"],
                data["is_active"],
                g.user["id"],
            ),
        )
        db.commit()
        flash("Exam created! Now add MCQ questions below.", "success")
        return redirect(url_for("admin.manage_questions", exam_id=cur.lastrowid))

    return render_template(
        "admin/exam_form.html",
        mode="create",
        exam={"title": "", "description": "", "duration_minutes": 15, "is_active": 1},
    )


@admin_bp.route("/exams/<int:exam_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_exam(exam_id: int):
    exam = _get_exam_or_404(exam_id)

    if request.method == "POST":
        data, errors = _parse_exam_form(request.form)
        if errors:
            for err in errors:
                flash(err, "error")
            data["id"] = exam_id
            return render_template("admin/exam_form.html", mode="edit", exam=data), 400

        db = get_db()
        db.execute(
            """
            UPDATE exams
            SET title = ?, description = ?, duration_minutes = ?, is_active = ?
            WHERE id = ?
            """,
            (
                data["title"],
                data["description"],
                data["duration_minutes"],
                data["is_active"],
                exam_id,
            ),
        )
        db.commit()
        flash("Exam updated successfully.", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin/exam_form.html", mode="edit", exam=exam)


@admin_bp.route("/exams/<int:exam_id>/delete", methods=["POST"])
@role_required("admin")
def delete_exam(exam_id: int):
    exam = _get_exam_or_404(exam_id)
    db = get_db()
    db.execute("DELETE FROM exams WHERE id = ?", (exam_id,))
    db.commit()
    flash(f"Deleted exam '{exam['title']}'.", "success")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/exams/<int:exam_id>/questions", methods=["GET", "POST"])
@role_required("admin")
def manage_questions(exam_id: int):
    exam = _get_exam_or_404(exam_id)
    db = get_db()
    form_data = {
        "question_text": "",
        "option_a": "",
        "option_b": "",
        "option_c": "",
        "option_d": "",
        "correct_option": "A",
        "marks": 1,
    }
    status_code = 200

    if request.method == "POST":
        data, errors = _parse_question_form(request.form)
        if errors:
            for err in errors:
                flash(err, "error")
            form_data = data
            status_code = 400
        else:
            db.execute(
                """
                INSERT INTO questions (
                    exam_id, question_text, option_a, option_b, option_c, option_d,
                    correct_option, marks
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    exam_id,
                    data["question_text"],
                    data["option_a"],
                    data["option_b"],
                    data["option_c"],
                    data["option_d"],
                    data["correct_option"],
                    data["marks"],
                ),
            )
            db.commit()
            flash("Question added.", "success")
            return redirect(url_for("admin.manage_questions", exam_id=exam_id))

    questions = db.execute(
        "SELECT * FROM questions WHERE exam_id = ? ORDER BY id ASC",
        (exam_id,),
    ).fetchall()
    total_marks = sum(q["marks"] for q in questions)

    return (
        render_template(
            "admin/questions.html",
            exam=exam,
            questions=questions,
            total_marks=total_marks,
            form_data=form_data,
        ),
        status_code,
    )


@admin_bp.route("/exams/<int:exam_id>/questions/<int:question_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_question(exam_id: int, question_id: int):
    exam = _get_exam_or_404(exam_id)
    db = get_db()
    question = db.execute(
        "SELECT * FROM questions WHERE id = ? AND exam_id = ?",
        (question_id, exam_id),
    ).fetchone()
    if question is None:
        abort(404)

    if request.method == "POST":
        data, errors = _parse_question_form(request.form)
        if errors:
            for err in errors:
                flash(err, "error")
            data["id"] = question_id
            return (
                render_template("admin/question_edit.html", exam=exam, question=data),
                400,
            )

        db.execute(
            """
            UPDATE questions
            SET question_text = ?, option_a = ?, option_b = ?, option_c = ?, option_d = ?,
                correct_option = ?, marks = ?
            WHERE id = ? AND exam_id = ?
            """,
            (
                data["question_text"],
                data["option_a"],
                data["option_b"],
                data["option_c"],
                data["option_d"],
                data["correct_option"],
                data["marks"],
                question_id,
                exam_id,
            ),
        )
        db.commit()
        flash("Question updated.", "success")
        return redirect(url_for("admin.manage_questions", exam_id=exam_id))

    return render_template("admin/question_edit.html", exam=exam, question=question)


@admin_bp.route("/exams/<int:exam_id>/questions/<int:question_id>/delete", methods=["POST"])
@role_required("admin")
def delete_question(exam_id: int, question_id: int):
    _get_exam_or_404(exam_id)
    db = get_db()
    deleted = db.execute(
        "DELETE FROM questions WHERE id = ? AND exam_id = ?",
        (question_id, exam_id),
    ).rowcount
    db.commit()
    if deleted:
        flash("Question deleted.", "success")
    else:
        abort(404)
    return redirect(url_for("admin.manage_questions", exam_id=exam_id))


@admin_bp.route("/attempts/<int:attempt_id>/flags")
@role_required("admin")
def flag_review(attempt_id: int):
    db = get_db()
    attempt = db.execute(
        """
        SELECT a.*, u.name AS student_name, u.email AS student_email,
               e.title AS exam_title, e.duration_minutes
        FROM attempts a
        JOIN users u ON u.id = a.student_id
        JOIN exams e ON e.id = a.exam_id
        WHERE a.id = ?
        """,
        (attempt_id,),
    ).fetchone()
    if attempt is None:
        abort(404)

    events = db.execute(
        """
        SELECT id, event_type, started_at, ended_at, details
        FROM proctor_events
        WHERE attempt_id = ?
        ORDER BY id ASC
        """,
        (attempt_id,),
    ).fetchall()

    counts = {
        "face_absent": 0,
        "multiple_faces": 0,
        "face_mismatch": 0,
        "looking_sideways": 0,
        "mobile_phone": 0,
        "tab_switch": 0,
        "camera_off": 0,
    }
    for ev in events:
        if ev["event_type"] in counts:
            counts[ev["event_type"]] += 1

    return render_template(
        "admin/flag_review.html",
        attempt=attempt,
        events=events,
        counts=counts,
    )


@admin_bp.route("/students/<int:student_id>/delete-face", methods=["POST"])
@role_required("admin")
def delete_student_face(student_id: int):
    db = get_db()
    student = db.execute(
        "SELECT id, name FROM users WHERE id = ? AND role = 'student'",
        (student_id,),
    ).fetchone()
    if student is None:
        abort(404)

    db.execute("DELETE FROM face_embeddings WHERE user_id = ?", (student_id,))
    db.execute(
        "UPDATE users SET webcam_consent = 0, consent_at = NULL WHERE id = ?",
        (student_id,),
    )
    db.commit()
    flash(f"Deleted stored face data and reset consent for {student['name']}.", "success")
    return redirect(url_for("admin.dashboard"))
