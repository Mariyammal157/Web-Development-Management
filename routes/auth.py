from datetime import datetime, timezone

from flask import Blueprint, current_app, session
from mysql.connector import Error as MySQLError
from werkzeug.security import check_password_hash

from database import fetch_one
from routes.common import APIError, csrf_protected, csrf_token, email_value, error, protected, request_data, success


auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.get("/csrf")
def get_csrf_token():
    response, status = success({"csrf_token": csrf_token()})
    response.headers["Cache-Control"] = "no-store"
    return response, status


@auth_bp.post("/login")
@csrf_protected
def login():
    data = request_data()
    email = email_value(data)
    password = data.get("password")
    if not isinstance(password, str) or not password:
        raise APIError("Password is required.")
    if len(password) > 1024:
        raise APIError("Password is too long.")
    remember = data.get("remember", False)
    if not isinstance(remember, bool):
        raise APIError("Remember me must be true or false.")

    try:
        admin = fetch_one(
            "SELECT id, name, email, password_hash, role FROM admins WHERE email = %s AND is_active = 1",
            (email,),
        )
    except MySQLError:
        current_app.logger.exception("Database error during admin sign-in")
        return error("The database is temporarily unavailable. Please try again.", 503)

    if not admin or not check_password_hash(admin["password_hash"], password):
        return error("The email or password is incorrect.", 401)

    session.clear()
    session.permanent = remember
    session["admin_id"] = admin["id"]
    session["admin_email"] = admin["email"]
    session["_csrf_token"] = csrf_token()
    session["authenticated_at"] = datetime.now(timezone.utc).isoformat()
    return success(
        {
            "admin": {
                "id": admin["id"],
                "name": admin["name"],
                "email": admin["email"],
                "role": admin["role"],
            },
            "csrf_token": session["_csrf_token"],
        },
        "Signed in successfully.",
    )


@auth_bp.get("/me")
def current_admin():
    admin_id = session.get("admin_id")
    if not admin_id:
        return error("Authentication is required.", 401)
    admin = fetch_one(
        "SELECT id, name, email, role FROM admins WHERE id = %s AND is_active = 1",
        (admin_id,),
    )
    if not admin:
        session.clear()
        return error("Your admin account is unavailable. Sign in again.", 401)
    return success({"admin": admin, "csrf_token": csrf_token()})


@auth_bp.post("/logout")
@protected
def logout():
    session.clear()
    return success(message="Signed out successfully.")
