from functools import wraps
import hmac
import re
import secrets

from flask import jsonify, request, session


class APIError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def success(data=None, message=None, status=200):
    payload = {"success": True}
    if data is not None:
        payload["data"] = data
    if message:
        payload["message"] = message
    return jsonify(payload), status


def error(message, status=400):
    return jsonify({"success": False, "error": message}), status


def request_data():
    data = request.get_json(silent=False)
    if not isinstance(data, dict):
        raise APIError("Request body must be a JSON object.")
    return data


def required_text(data, key, label, max_length=255):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise APIError(f"{label} is required.")
    value = value.strip()
    if len(value) > max_length:
        raise APIError(f"{label} must be {max_length} characters or fewer.")
    return value


def email_value(data, key="email"):
    value = required_text(data, key, "Email address", 254).lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise APIError("Enter a valid email address.")
    return value


def enum_value(data, key, label, choices):
    value = required_text(data, key, label, 40)
    if value not in choices:
        raise APIError(f"{label} must be one of: {', '.join(choices)}.")
    return value


def positive_id(value, label="ID"):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise APIError(f"{label} must be a positive integer.")
    if parsed < 1:
        raise APIError(f"{label} must be a positive integer.")
    return parsed


def csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def csrf_protected(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        expected = session.get("_csrf_token", "")
        supplied = request.headers.get("X-CSRF-Token", "")
        if not expected or not supplied or not hmac.compare_digest(expected, supplied):
            return error("Your session security token is missing or expired. Refresh and try again.", 403)
        return view(*args, **kwargs)

    return wrapped


def protected(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            return error("Authentication is required.", 401)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            expected = session.get("_csrf_token", "")
            supplied = request.headers.get("X-CSRF-Token", "")
            if not expected or not supplied or not hmac.compare_digest(expected, supplied):
                return error("Your session security token is missing or expired. Refresh and try again.", 403)
        return view(*args, **kwargs)

    return wrapped
