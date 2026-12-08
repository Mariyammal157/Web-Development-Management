
from flask import Blueprint, session
from werkzeug.security import generate_password_hash, check_password_hash
from mysql.connector import IntegrityError

from database import fetch_one, fetch_all, execute
from routes.common import (
    APIError,
    csrf_protected,
    csrf_token,
    email_value,
    required_text,
    request_data,
    success,
    error,
)

customer_bp = Blueprint(
    "customer",
    __name__,
    url_prefix="/api/customer"
)


def customer_required(view):
    from functools import wraps

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("customer_id"):
            return error("Customer login required.", 401)

        return view(*args, **kwargs)

    return wrapped


@customer_bp.get("/csrf")
def customer_csrf():
    return success({"csrf_token": csrf_token()})


@customer_bp.post("/register")
@csrf_protected
def register_customer():
    data = request_data()

    name = required_text(data, "name", "Name", 100)
    email = email_value(data)

    password = required_text(data, "password", "Password", 128)

    if len(password) < 8:
        raise APIError("Password must contain at least 8 characters.")

    existing = fetch_one(
        "SELECT id FROM customer_accounts WHERE email = %s",
        (email,)
    )

    if existing:
        raise APIError("Email address is already registered.", 409)

    password_hash = generate_password_hash(password)

    try:
        result = execute(
            """
            INSERT INTO customer_accounts
                (name, email, password_hash)
            VALUES (%s, %s, %s)
            """,
            (name, email, password_hash)
        )
    except IntegrityError:
        raise APIError("Email address is already registered.", 409)

    return success(
        {"customer_id": result["lastrowid"]},
        "Registration successful. Please login.",
        201
    )


@customer_bp.post("/login")
@csrf_protected
def login_customer():
    data = request_data()

    email = email_value(data)
    password = required_text(data, "password", "Password", 128)

    customer = fetch_one(
        """
        SELECT id, name, email, password_hash
        FROM customer_accounts
        WHERE email = %s
        """,
        (email,)
    )

    if not customer or not check_password_hash(
        customer["password_hash"], password
    ):
        return error("Invalid email or password.", 401)

    session.clear()
    session["customer_id"] = customer["id"]
    session["customer_email"] = customer["email"]
    session["customer_name"] = customer["name"]

    token = csrf_token()

    return success(
        {
            "customer": {
                "id": customer["id"],
                "name": customer["name"],
                "email": customer["email"],
            },
            "csrf_token": token
        },
        "Login successful."
    )


@customer_bp.get("/me")
@customer_required
def customer_me():
    customer = fetch_one(
        """
        SELECT id, name, email, created_at
        FROM customer_accounts
        WHERE id = %s
        """,
        (session["customer_id"],)
    )

    if not customer:
        session.clear()
        return error("Customer account not found.", 404)

    return success({"customer": customer})


@customer_bp.post("/logout")
@customer_required
@csrf_protected
def logout_customer():
    session.clear()
    return success(message="Logged out successfully.")


@customer_bp.get("/services")
@customer_required
def available_services():
    services = fetch_all(
        """
        SELECT id, name, category, description, price
        FROM services
        WHERE status = 'Active'
        ORDER BY name
        """
    )

    return success({"services": services})


@customer_bp.post("/requests")
@customer_required
@csrf_protected
def create_service_request():
    data = request_data()

    service_id = data.get("service_id")

    try:
        service_id = int(service_id)
        if service_id < 1:
            raise ValueError
    except (TypeError, ValueError):
        raise APIError("Select a valid service.")

    message = data.get("message", "")

    if not isinstance(message, str):
        raise APIError("Request message must be text.")

    message = message.strip()

    if len(message) > 2000:
        raise APIError("Message must be 2000 characters or fewer.")

    service = fetch_one(
        """
        SELECT id
        FROM services
        WHERE id = %s AND status = 'Active'
        """,
        (service_id,)
    )

    if not service:
        raise APIError("Selected service is not available.", 404)

    result = execute(
        """
        INSERT INTO service_requests
            (customer_id, service_id, message)
        VALUES (%s, %s, %s)
        """,
        (session["customer_id"], service_id, message or None)
    )

    return success(
        {"request_id": result["lastrowid"]},
        "Service request submitted successfully.",
        201
    )


@customer_bp.get("/requests")
@customer_required
def my_service_requests():
    requests = fetch_all(
        """
        SELECT
            sr.id,
            sr.service_id,
            s.name AS service_name,
            s.category,
            sr.message,
            sr.status,
            sr.created_at,
            sr.updated_at
        FROM service_requests sr
        INNER JOIN services s
            ON s.id = sr.service_id
        WHERE sr.customer_id = %s
        ORDER BY sr.created_at DESC
        """,
        (session["customer_id"],)
    )

    return success({"requests": requests})
