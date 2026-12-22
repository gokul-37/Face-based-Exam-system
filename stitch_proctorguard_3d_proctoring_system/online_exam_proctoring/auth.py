"""Authentication blueprint and role-based access control (RBAC) helpers."""

from functools import wraps
from urllib.parse import urlparse

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db

auth_bp = Blueprint("auth", __name__)


def load_logged_in_user() -> None:
    """Attach the signed-in user row (without password hash) to flask.g."""
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return

    db = get_db()
    user = db.execute(
        """
        SELECT id, name, email, role, webcam_consent, consent_at, created_at
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    if user is None:
        session.clear()
        g.user = None
        return
    g.user = user


def login_required(view):
    """Redirect unauthenticated visitors to the login page."""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def role_required(*allowed_roles):
    """Allow access only to users whose role is in allowed_roles."""

    def decorator(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            if g.user is None:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login", next=request.path))
            if g.user["role"] not in allowed_roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped_view

    return decorator


def _is_safe_next_url(target: str | None) -> bool:
    """Prevent open redirects by allowing only relative paths."""
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


def _redirect_for_role(role: str):
    if role == "admin":
        return redirect(url_for("admin.dashboard"))
    return redirect(url_for("student.dashboard"))


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return _redirect_for_role(g.user["role"])

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        errors = []
        if len(name) < 2:
            errors.append("Please enter your full name (at least 2 characters).")
        if "@" not in email or "." not in email.split("@")[-1]:
            errors.append("Please enter a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if not errors:
            db = get_db()
            existing = db.execute(
                "SELECT id FROM users WHERE email = ?", (email,)
            ).fetchone()
            if existing is not None:
                errors.append("An account with this email already exists.")
            else:
                # Self-registration is strictly limited to the 'student' role.
                password_hash = generate_password_hash(password)
                db.execute(
                    """
                    INSERT INTO users (name, email, password_hash, role)
                    VALUES (?, ?, ?, 'student')
                    """,
                    (name, email, password_hash),
                )
                db.commit()
                flash("Account created successfully. Please log in.", "success")
                return redirect(url_for("auth.login"))

        for err in errors:
            flash(err, "error")

    return render_template("auth/register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return _redirect_for_role(g.user["role"])

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        next_url = request.form.get("next") or request.args.get("next")

        db = get_db()
        user = db.execute(
            "SELECT id, name, email, password_hash, role FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "error")
            return render_template("auth/login.html", email=email), 401

        # Reset session to avoid session fixation attacks.
        session.clear()
        session["user_id"] = user["id"]
        session["role"] = user["role"]

        flash(f"Welcome back, {user['name']}.", "success")
        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return _redirect_for_role(user["role"])

    return render_template("auth/login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))
