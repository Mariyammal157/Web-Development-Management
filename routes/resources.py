from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, current_app, request
from mysql.connector import IntegrityError

from database import execute, execute_returning, fetch_all, fetch_one
from routes.common import (
    APIError,
    email_value,
    enum_value,
    error,
    positive_id,
    protected,
    request_data,
    required_text,
    success,
)


users_bp = Blueprint("users", __name__, url_prefix="/api/users")
employees_bp = Blueprint("employees", __name__, url_prefix="/api/employees")
services_bp = Blueprint("services", __name__, url_prefix="/api/services")
tasks_bp = Blueprint("tasks", __name__, url_prefix="/api/tasks")

STATUSES = ("Active", "Inactive")
USER_ROLES = ("Administrator", "Manager", "Editor", "Viewer")
PRIORITIES = ("High", "Medium", "Low")
TASK_STATUSES = ("Pending", "In progress", "Completed")
DEPARTMENTS = ("Operations", "Technology", "Finance", "Customer Success", "People", "Marketing")
CATEGORIES = ("Operations", "Technology", "Finance", "Customer Success", "Consulting", "People", "Marketing")


def _email_check_unique(table, email, record_id=None):
    query = f"SELECT id FROM {table} WHERE email = %s"
    params = [email]
    if record_id is not None:
        query += " AND id <> %s"
        params.append(record_id)
    if fetch_one(query, tuple(params)):
        raise APIError("An account with that email address already exists.", 409)


def _date_value(value):
    if not isinstance(value, str):
        raise APIError("Due date must be a valid date.")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise APIError("Due date must be a valid date.")


def _money_value(value):
    if isinstance(value, bool):
        raise APIError("Price must be a number greater than or equal to zero.")
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise APIError("Price must be a number greater than or equal to zero.")
    if not amount.is_finite() or amount < 0 or amount > Decimal("99999999.99"):
        raise APIError("Price must be between 0 and 99,999,999.99.")
    return amount


def _data_for(kind, data, record_id=None):
    if kind == "users":
        result = {
            "name": required_text(data, "name", "Full name", 120),
            "email": email_value(data),
            "role": enum_value(data, "role", "Role", USER_ROLES),
            "status": enum_value(data, "status", "Status", STATUSES),
        }
        _email_check_unique("users", result["email"], record_id)
        return result
    if kind == "employees":
        result = {
            "name": required_text(data, "name", "Full name", 120),
            "department": enum_value(data, "department", "Department", DEPARTMENTS),
            "email": email_value(data),
            "phone": required_text(data, "phone", "Contact number", 40),
            "status": enum_value(data, "status", "Status", STATUSES),
        }
        _email_check_unique("employees", result["email"], record_id)
        return result
    if kind == "services":
        return {
            "name": required_text(data, "name", "Service name", 140),
            "category": enum_value(data, "category", "Category", CATEGORIES),
            "description": required_text(data, "description", "Description", 1000),
            "price": _money_value(data.get("price")),
            "status": enum_value(data, "status", "Status", STATUSES),
        }
    if kind == "tasks":
        employee_id = positive_id(data.get("employee_id"), "Assigned employee")
        employee = fetch_one("SELECT id FROM employees WHERE id = %s", (employee_id,))
        if not employee:
            raise APIError("The selected employee does not exist.", 400)
        return {
            "title": required_text(data, "title", "Task title", 240),
            "employee_id": employee_id,
            "priority": enum_value(data, "priority", "Priority", PRIORITIES),
            "due_date": _date_value(data.get("due_date")),
            "status": enum_value(data, "status", "Status", TASK_STATUSES),
        }
    raise APIError("Unknown resource.", 404)


def _serialize(kind, row):
    result = dict(row)
    if kind == "employees":
        result["employee_code"] = f"EMP-{result['id']:04d}"
    if kind == "services" and isinstance(result.get("price"), Decimal):
        result["price"] = float(result["price"])
    return result


def _list_query(kind, search, filters):
    query_map = {
        "users": (
            "SELECT id, name, email, role, status, created_at, updated_at FROM users",
            ("name", "email", "role"),
            ("status",),
        ),
        "employees": (
            "SELECT id, name, department, email, phone, status, created_at, updated_at FROM employees",
            ("name", "department", "email", "phone"),
            ("status", "department"),
        ),
        "services": (
            "SELECT id, name, category, description, price, status, created_at, updated_at FROM services",
            ("name", "category", "description"),
            ("status", "category"),
        ),
        "tasks": (
            "SELECT t.id, t.title, t.employee_id, e.name AS employee_name, t.priority, t.due_date, t.status, t.created_at, t.updated_at FROM tasks t LEFT JOIN employees e ON e.id = t.employee_id",
            ("t.title", "e.name"),
            ("t.status", "t.priority", "t.employee_id"),
        ),
    }
    base, searchable, filterable = query_map[kind]
    clauses = []
    params = []
    if search:
        clauses.append("(" + " OR ".join(f"{column} LIKE %s" for column in searchable) + ")")
        params.extend([f"%{search}%"] * len(searchable))
    for key in filterable:
        column = key
        parameter = key.split(".")[-1]
        value = filters.get(parameter)
        if value:
            clauses.append(f"{column} = %s")
            params.append(value)
    query = base
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY " + ("t.due_date ASC, t.id DESC" if kind == "tasks" else "created_at DESC, id DESC")
    return query, tuple(params)


def _list_items(kind):
    search = request.args.get("q", "").strip()[:100]
    filters = request.args
    query, params = _list_query(kind, search, filters)
    return [_serialize(kind, row) for row in fetch_all(query, params)]


def _get_item(kind, item_id):
    queries = {
        "users": "SELECT id, name, email, role, status, created_at, updated_at FROM users WHERE id = %s",
        "employees": "SELECT id, name, department, email, phone, status, created_at, updated_at FROM employees WHERE id = %s",
        "services": "SELECT id, name, category, description, price, status, created_at, updated_at FROM services WHERE id = %s",
        "tasks": "SELECT t.id, t.title, t.employee_id, e.name AS employee_name, t.priority, t.due_date, t.status, t.created_at, t.updated_at FROM tasks t LEFT JOIN employees e ON e.id = t.employee_id WHERE t.id = %s",
    }
    row = fetch_one(queries[kind], (item_id,))
    return _serialize(kind, row) if row else None


def _resource_routes(blueprint, kind, table):
    @blueprint.get("")
    @protected
    def list_resource():
        return success(_list_items(kind))

    @blueprint.get("/<int:item_id>")
    @protected
    def get_resource(item_id):
        item = _get_item(kind, positive_id(item_id))
        if not item:
            return error(f"{kind[:-1].capitalize()} not found.", 404)
        return success(item)

    @blueprint.post("")
    @protected
    def create_resource():
        values = _data_for(kind, request_data())
        names = list(values)
        placeholders = ", ".join(["%s"] * len(names))
        sql = f"INSERT INTO {table} ({', '.join(names)}) VALUES ({placeholders})"
        item_id, _ = execute_returning(sql, tuple(values[name] for name in names))
        return success(_get_item(kind, item_id), f"{kind[:-1].capitalize()} created.", 201)

    @blueprint.put("/<int:item_id>")
    @protected
    def update_resource(item_id):
        item_id = positive_id(item_id)
        if not _get_item(kind, item_id):
            return error(f"{kind[:-1].capitalize()} not found.", 404)
        values = _data_for(kind, request_data(), item_id)
        assignments = ", ".join(f"{name} = %s" for name in values)
        execute(
            f"UPDATE {table} SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE id = %s",
            tuple(values.values()) + (item_id,),
        )
        return success(_get_item(kind, item_id), f"{kind[:-1].capitalize()} updated.")

    @blueprint.delete("/<int:item_id>")
    @protected
    def delete_resource(item_id):
        item_id = positive_id(item_id)
        existing = _get_item(kind, item_id)
        if not existing:
            return error(f"{kind[:-1].capitalize()} not found.", 404)
        try:
            result = execute(f"DELETE FROM {table} WHERE id = %s", (item_id,))
        except IntegrityError:
            current_app.logger.exception("Cannot delete referenced %s record %s", kind, item_id)
            return error("This record is still referenced by another item and cannot be deleted.", 409)
        return success({"id": item_id}, f"{kind[:-1].capitalize()} deleted.")


_resource_routes(users_bp, "users", "users")
_resource_routes(
    employees_bp,
    "employees",
    "employees",
)
_resource_routes(
    services_bp,
    "services",
    "services",
)
_resource_routes(
    tasks_bp,
    "tasks",
    "tasks",
)
