from flask import Blueprint

from database import fetch_all, fetch_one
from routes.common import protected, success


dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api")


@dashboard_bp.get("/dashboard")
@protected
def dashboard():
    counts = fetch_one(
        """
        SELECT
          (SELECT COUNT(*) FROM users) AS total_users,
          (SELECT COUNT(*) FROM users WHERE status = 'Active') AS active_users,
          (SELECT COUNT(*) FROM employees) AS total_employees,
          (SELECT COUNT(*) FROM employees WHERE status = 'Active') AS active_employees,
          (SELECT COUNT(DISTINCT department) FROM employees) AS departments,
          (SELECT COUNT(*) FROM services) AS total_services,
          (SELECT COUNT(*) FROM services WHERE status = 'Active') AS active_services,
          (SELECT COUNT(DISTINCT category) FROM services) AS service_categories,
          (SELECT COUNT(*) FROM tasks WHERE status <> 'Completed') AS pending_tasks,
          (SELECT COUNT(*) FROM tasks WHERE status = 'Completed') AS completed_tasks,
          (SELECT COUNT(*) FROM tasks WHERE status = 'In progress') AS in_progress_tasks,
          (SELECT COUNT(*) FROM tasks WHERE priority = 'High' AND status <> 'Completed') AS high_priority_tasks
        """
    )
    activities = fetch_all(
        """
        SELECT activity_type, record_name, action, created_at
        FROM (
          SELECT 'user' AS activity_type, name AS record_name, 'was added' AS action, created_at
          FROM users
          UNION ALL
          SELECT 'employee', name, 'joined the team', created_at FROM employees
          UNION ALL
          SELECT 'service', name, 'was added to services', created_at FROM services
          UNION ALL
          SELECT 'task', title, CONCAT('is ', LOWER(status)), created_at FROM tasks
        ) AS activity_log
        ORDER BY created_at DESC
        LIMIT 8
        """
    )
    for activity in activities:
        activity["icon"] = {
            "user": "bi-person-plus",
            "employee": "bi-person-badge",
            "service": "bi-box-seam",
            "task": "bi-check2-square",
        }[activity.pop("activity_type")]
    return success({"stats": counts, "activities": activities})
