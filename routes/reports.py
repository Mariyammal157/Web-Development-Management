
from flask import Blueprint

from database import fetch_all, fetch_one
from routes.common import protected, success


reports_bp = Blueprint("reports", __name__, url_prefix="/api/reports")


@reports_bp.get("")
@protected
def report_summary():
    totals = fetch_one(
        """
        SELECT
          (SELECT COUNT(*) FROM users) AS users,
          (SELECT COUNT(*) FROM users WHERE status = 'Active') AS active_users,
          (SELECT COUNT(*) FROM users WHERE status = 'Inactive') AS inactive_users,
          (SELECT COUNT(*) FROM employees) AS employees,
          (SELECT COUNT(*) FROM services) AS services,
          (SELECT COUNT(*) FROM services WHERE status = 'Active') AS active_services,
          (SELECT COUNT(*) FROM tasks) AS tasks,
          (SELECT COUNT(*) FROM tasks WHERE status = 'Completed') AS completed_tasks,
          (SELECT COUNT(*) FROM tasks WHERE status <> 'Completed') AS open_tasks
        """
    )

    employee_departments = fetch_all(
        "SELECT department AS label, COUNT(*) AS value FROM employees GROUP BY department ORDER BY value DESC, label"
    )

    service_categories = fetch_all(
        "SELECT category AS label, COUNT(*) AS value FROM services GROUP BY category ORDER BY value DESC, label"
    )

    service_status = fetch_all(
        "SELECT status AS label, COUNT(*) AS value FROM services GROUP BY status ORDER BY status"
    )

    task_statuses = fetch_all(
        "SELECT status AS label, COUNT(*) AS value FROM tasks GROUP BY status ORDER BY status"
    )

    task_priorities = fetch_all(
        "SELECT priority AS label, COUNT(*) AS value FROM tasks GROUP BY priority ORDER BY FIELD(priority, 'High', 'Medium', 'Low')"
    )

    user_status = fetch_all(
        "SELECT status AS label, COUNT(*) AS value FROM users GROUP BY status ORDER BY status"
    )

    monthly_users = fetch_all(
        """
        SELECT DATE_FORMAT(created_at, '%Y-%m') AS period, COUNT(*) AS value
        FROM users
        WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 6 MONTH)
        GROUP BY DATE_FORMAT(created_at, '%Y-%m')
        ORDER BY period
        """
    )

    monthly_completed_tasks = fetch_all(
        """
        SELECT DATE_FORMAT(updated_at, '%Y-%m') AS period, COUNT(*) AS value
        FROM tasks
        WHERE status = 'Completed'
          AND updated_at >= DATE_SUB(CURDATE(), INTERVAL 6 MONTH)
        GROUP BY DATE_FORMAT(updated_at, '%Y-%m')
        ORDER BY period
        """
    )

    daily_users = fetch_all(
        """
        SELECT DATE(created_at) AS period, COUNT(*) AS value
        FROM users
        WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)
        GROUP BY DATE(created_at)
        ORDER BY period
        """
    )

    daily_completed_tasks = fetch_all(
        """
        SELECT DATE(updated_at) AS period, COUNT(*) AS value
        FROM tasks
        WHERE status = 'Completed'
          AND updated_at >= DATE_SUB(CURDATE(), INTERVAL 29 DAY)
        GROUP BY DATE(updated_at)
        ORDER BY period
        """
    )

    return success(
        {
            "totals": totals,
            "users": {"by_status": user_status},
            "monthly": {
                "users": monthly_users,
                "completed_tasks": monthly_completed_tasks,
            },
            "daily": {
                "users": daily_users,
                "completed_tasks": daily_completed_tasks,
            },
            "employees": {"by_department": employee_departments},
            "services": {
                "by_category": service_categories,
                "by_status": service_status,
            },
            "tasks": {
                "by_status": task_statuses,
                "by_priority": task_priorities,
            },
        }
    )
