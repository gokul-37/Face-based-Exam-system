"""Main Flask application factory for the Online Examination System."""

from flask import Flask, g, redirect, render_template, url_for
from flask_wtf import CSRFProtect
from flask_wtf.csrf import CSRFError

import db
from admin import admin_bp
from auth import auth_bp, load_logged_in_user
from config import Config
from student import student_bp

csrf = CSRFProtect()


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Enable global CSRF protection for all POST/PUT/PATCH/DELETE requests.
    csrf.init_app(app)

    # Initialize SQLite database schema and request teardown hook.
    db.init_app(app)

    # Load signed-in user before every request.
    app.before_request(load_logged_in_user)

    # Register blueprints.
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(student_bp)

    # Add lightweight security headers to every response.
    @app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        return (
            render_template(
                "error.html",
                code=400,
                title="Security Check Failed",
                message="Your session or CSRF token expired. Please refresh and try again.",
            ),
            400,
        )

    @app.errorhandler(403)
    def handle_forbidden(error):
        return (
            render_template(
                "error.html",
                code=403,
                title="Access Denied",
                message="You do not have permission to view this page.",
            ),
            403,
        )

    @app.errorhandler(404)
    def handle_not_found(error):
        return (
            render_template(
                "error.html",
                code=404,
                title="Page Not Found",
                message="The requested page could not be found.",
            ),
            404,
        )

    @app.route("/")
    def index():
        return render_template("home.html")

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
