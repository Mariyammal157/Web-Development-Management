
import logging
import re
from pathlib import Path
from getpass import getpass

import click
from flask import (
    Flask, abort, redirect, request,
    send_from_directory, session, url_for
)
from flask_cors import CORS
from mysql.connector import IntegrityError
from mysql.connector import Error as MySQLError
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash

from config import BASE_DIR, Config, validate_config
from database import execute, fetch_one
from routes.auth import auth_bp
from routes.customer import customer_bp
from routes.common import APIError, error
from routes.dashboard import dashboard_bp
from routes.reports import reports_bp
from routes.resources import employees_bp, services_bp, tasks_bp, users_bp
from routes.settings import settings_bp


PROTECTED_PAGES = {
    "dashboard.html",
    "users.html",
    "employees.html",
    "services.html",
    "tasks.html",
    "reports.html",
    "settings.html",
}

CUSTOMER_PAGES = {
    "user-dashboard.html",
}

PUBLIC_PAGES = {
    "index.html",
    "login.html",
    "user-login.html",
    "user-register.html",
}

ASSET_PREFIXES = ("css/", "js/", "images/")


def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    validate_config(app)

    CORS(
        app,
        resources={r"/api/*": {"origins": app.config["FRONTEND_ORIGINS"]}},
        supports_credentials=True,
        allow_headers=["Content-Type", "X-CSRF-Token"],
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        max_age=600,
    )

    for blueprint in (
        auth_bp,
        customer_bp,
        users_bp,
        employees_bp,
        services_bp,
        tasks_bp,
        dashboard_bp,
        reports_bp,
        settings_bp,
    ):
        app.register_blueprint(blueprint)

    # Home Page
    @app.get("/")
    def home():
        return redirect(url_for("frontend", filename="index.html"))

    # Frontend Pages
    @app.get("/<path:filename>")
    def frontend(filename):
        base_dir = Path(BASE_DIR).resolve()
        requested_file = (base_dir / filename).resolve()

        # Allow only files inside the project folder
        if not requested_file.is_relative_to(base_dir):
            abort(404)

        safe_asset = any(
            filename.startswith(prefix)
            for prefix in ASSET_PREFIXES
        )

        is_admin = bool(session.get("admin_id"))
        is_customer = bool(session.get("customer_id"))

        # Admin pages
        if filename in PROTECTED_PAGES and not is_admin:
            if is_customer:
                return redirect(
                    url_for("frontend", filename="user-dashboard.html")
                )
            return redirect(url_for("frontend", filename="login.html"))

        # Customer pages
        if filename in CUSTOMER_PAGES and not is_customer:
            if is_admin:
                return redirect(
                    url_for("frontend", filename="dashboard.html")
                )
            return redirect(url_for("frontend", filename="user-login.html"))

        # Login page protection
        if filename == "login.html" and is_customer:
            return redirect(
                url_for("frontend", filename="user-dashboard.html")
            )

        if filename in {"user-login.html", "user-register.html"}:
            if is_customer:
                return redirect(
                    url_for("frontend", filename="user-dashboard.html")
                )
            if is_admin:
                return redirect(
                    url_for("frontend", filename="dashboard.html")
                )

        # Allow only valid frontend files and assets
        if (
            filename not in PUBLIC_PAGES
            and filename not in PROTECTED_PAGES
            and filename not in CUSTOMER_PAGES
            and not safe_asset
        ):
            abort(404)

        if not requested_file.is_file():
            abort(404)

        return send_from_directory(str(base_dir), filename)

    # Database Health Check
    @app.get("/api/health")
    def health():
        try:
            fetch_one("SELECT 1 AS database_connected")
        except MySQLError:
            app.logger.exception("Health check could not reach MySQL")
            return error("MySQL is unavailable.", 503)

        return {
            "success": True,
            "status": "ok",
            "database": "connected",
        }

    # API Error Handler
    @app.errorhandler(APIError)
    def handle_api_error(exc):
        return error(exc.message, exc.status_code)

    @app.errorhandler(IntegrityError)
    def handle_integrity_error(exc):
        app.logger.info("Database constraint conflict: %s", exc)
        return error(
            "That change conflicts with an existing record.", 409
        )

    @app.errorhandler(MySQLError)
    def handle_database_error(exc):
        app.logger.exception("MySQL operation failed")
        return error("A database operation failed.", 503)

    @app.errorhandler(HTTPException)
    def handle_http_error(exc):
        if request.path.startswith("/api/"):
            return error(exc.description, exc.code or 500)
        return exc

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc):
        app.logger.exception("Unhandled application error")
        if request.path.startswith("/api/"):
            return error(
                "An unexpected server error occurred.", 500
            )
        return "An unexpected server error occurred.", 500

    # Security Headers
    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault(
            "X-Content-Type-Options", "nosniff"
        )
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Cache-Control",
            "no-store" if request.path.startswith("/api/") else "no-cache",
        )
        return response

    # Create Admin Command
    @app.cli.command("create-admin")
    @click.option("--email", prompt=True, help="Admin email address")
    @click.option("--name", prompt=True, help="Admin display name")
    def create_admin(email, name):
        email = email.strip().lower()
        name = name.strip()

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise click.BadParameter("Enter a valid email address.")

        if not name or len(name) > 120:
            raise click.BadParameter(
                "Name must contain 1 to 120 characters."
            )

        if fetch_one(
            "SELECT id FROM admins WHERE email = %s", (email,)
        ):
            raise click.ClickException(
                "This admin email already exists."
            )

        password = getpass("Password (at least 12 characters): ")
        confirmation = getpass("Confirm password: ")

        if len(password) < 12:
            raise click.ClickException(
                "Password must contain at least 12 characters."
            )

        if password != confirmation:
            raise click.ClickException("Passwords do not match.")

        password_hash = generate_password_hash(
            password, method="scrypt"
        )

        execute(
            """
            INSERT INTO admins (name, email, password_hash, role)
            VALUES (%s, %s, %s, %s)
            """,
            (name, email, password_hash, "Administrator"),
        )

        click.echo(f"Admin account created for {email}.")

    if not app.debug:
        logging.basicConfig(level=logging.INFO)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host=app.config.get("FLASK_HOST", "127.0.0.1"),
        port=app.config.get("FLASK_PORT", 5000),
        debug=app.config["DEBUG"],
    )
