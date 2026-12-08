import unittest
from contextlib import nullcontext
from decimal import Decimal
from unittest.mock import MagicMock, patch

from app import create_app


class APIEndpointTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-key-not-for-production",
                "MYSQL_PASSWORD": "test-password",
                "DEBUG": True,
                "SESSION_COOKIE_SECURE": False,
            }
        )
        self.client = self.app.test_client()
        self.csrf = "test-csrf-token"

    def authenticate(self):
        with self.client.session_transaction() as browser_session:
            browser_session["admin_id"] = 1
            browser_session["_csrf_token"] = self.csrf
            browser_session["admin_email"] = "admin@example.com"

    def headers(self):
        return {"X-CSRF-Token": self.csrf}

    def test_private_api_and_pages_require_a_session(self):
        self.assertEqual(self.client.get("/api/users").status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        response = self.client.get("/dashboard.html")
        self.assertEqual(response.status_code, 302)
        self.assertIn("login.html", response.location)

    def test_mutations_require_csrf_token(self):
        self.authenticate()
        response = self.client.post(
            "/api/users",
            json={"name": "User", "email": "user@example.com", "role": "Editor", "status": "Active"},
        )
        self.assertEqual(response.status_code, 403)

    def test_login_validates_credentials_and_sets_session(self):
        from werkzeug.security import generate_password_hash

        csrf = self.client.get("/api/auth/csrf").get_json()["data"]["csrf_token"]
        admin = {
            "id": 9,
            "name": "Admin User",
            "email": "admin@example.com",
            "password_hash": generate_password_hash("test-password-123", method="scrypt"),
            "role": "Administrator",
        }
        with patch("routes.auth.fetch_one", return_value=admin):
            response = self.client.post(
                "/api/auth/login",
                json={"email": "admin@example.com", "password": "test-password-123"},
                headers={"X-CSRF-Token": csrf},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"]["admin"]["id"], 9)
        self.assertTrue(response.get_json()["data"]["csrf_token"])

    def test_invalid_login_does_not_create_a_session(self):
        csrf = self.client.get("/api/auth/csrf").get_json()["data"]["csrf_token"]
        with patch("routes.auth.fetch_one", return_value=None):
            response = self.client.post(
                "/api/auth/login",
                json={"email": "admin@example.com", "password": "incorrect"},
                headers={"X-CSRF-Token": csrf},
            )
        self.assertEqual(response.status_code, 401)

    def test_logout_clears_the_admin_session(self):
        self.authenticate()
        response = self.client.post("/api/auth/logout", json={}, headers=self.headers())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_resource_crud_endpoints_for_every_resource(self):
        self.authenticate()
        cases = [
            (
                "users",
                "/api/users",
                {"name": "User One", "email": "user.one@example.com", "role": "Editor", "status": "Active"},
                {"id": 3, "name": "User One", "email": "user.one@example.com", "role": "Editor", "status": "Active"},
                (None,),
                (None,),
            ),
            (
                "employees",
                "/api/employees",
                {"name": "Employee One", "department": "Operations", "email": "employee.one@example.com", "phone": "+1 555 0100", "status": "Active"},
                {"id": 3, "name": "Employee One", "department": "Operations", "email": "employee.one@example.com", "phone": "+1 555 0100", "status": "Active"},
                (None,),
                (None,),
            ),
            (
                "services",
                "/api/services",
                {"name": "Service One", "category": "Technology", "description": "A test service", "price": 12.5, "status": "Active"},
                {"id": 3, "name": "Service One", "category": "Technology", "description": "A test service", "price": Decimal("12.50"), "status": "Active"},
                (),
                (),
            ),
            (
                "tasks",
                "/api/tasks",
                {"title": "Task One", "employee_id": 7, "priority": "High", "due_date": "2026-12-30", "status": "Pending"},
                {"id": 3, "title": "Task One", "employee_id": 7, "employee_name": "Employee One", "priority": "High", "due_date": "2026-12-30", "status": "Pending"},
                ({"id": 7},),
                ({"id": 7},),
            ),
        ]

        for kind, endpoint, payload, record, create_prefix, update_prefix in cases:
            with self.subTest(resource=kind):
                with patch("routes.resources.fetch_all", return_value=[record]):
                    listed = self.client.get(endpoint)
                self.assertEqual(listed.status_code, 200)
                self.assertEqual(len(listed.get_json()["data"]), 1)

                with patch("routes.resources.fetch_one", return_value=record):
                    fetched = self.client.get(endpoint + "/3")
                self.assertEqual(fetched.status_code, 200)

                create_results = list(create_prefix) + [record]
                with (
                    patch("routes.resources.fetch_one", side_effect=create_results),
                    patch("routes.resources.execute_returning", return_value=(3, 1)),
                ):
                    created = self.client.post(endpoint, json=payload, headers=self.headers())
                self.assertEqual(created.status_code, 201)

                updated_record = dict(record)
                updated_record["name" if kind != "tasks" else "title"] = "Updated record"
                update_results = [record] + list(update_prefix) + [updated_record]
                with (
                    patch("routes.resources.fetch_one", side_effect=update_results),
                    patch("routes.resources.execute"),
                ):
                    updated = self.client.put(endpoint + "/3", json=payload, headers=self.headers())
                self.assertEqual(updated.status_code, 200)

                with (
                    patch("routes.resources.fetch_one", return_value=record),
                    patch("routes.resources.execute", return_value={"rowcount": 1}),
                ):
                    deleted = self.client.delete(endpoint + "/3", headers=self.headers())
                self.assertEqual(deleted.status_code, 200)

    def test_search_is_forwarded_to_parameterized_resource_query(self):
        self.authenticate()
        with patch("routes.resources.fetch_all", return_value=[]) as fetch_all:
            response = self.client.get("/api/users?q=alex&status=Active")
        self.assertEqual(response.status_code, 200)
        sql, params = fetch_all.call_args.args
        self.assertIn("LIKE %s", sql)
        self.assertIn("status = %s", sql)
        self.assertIn("%alex%", params)
        self.assertIn("Active", params)

    def test_invalid_user_payload_returns_validation_error(self):
        self.authenticate()
        response = self.client.post(
            "/api/users",
            json={"name": "", "email": "bad", "role": "Unknown", "status": "Active"},
            headers=self.headers(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("required", response.get_json()["error"].lower())

    def test_dashboard_and_reports_return_mysql_aggregate_shapes(self):
        self.authenticate()
        dashboard_stats = {
            "total_users": 2,
            "active_users": 2,
            "total_employees": 1,
            "active_employees": 1,
            "departments": 1,
            "total_services": 2,
            "active_services": 1,
            "service_categories": 2,
            "pending_tasks": 1,
            "completed_tasks": 1,
            "in_progress_tasks": 1,
            "high_priority_tasks": 0,
        }
        with (
            patch("routes.dashboard.fetch_one", return_value=dashboard_stats),
            patch("routes.dashboard.fetch_all", return_value=[]),
        ):
            dashboard = self.client.get("/api/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.get_json()["data"]["stats"]["total_users"], 2)

        with patch("routes.reports.fetch_one", return_value={"users": 2}), patch(
            "routes.reports.fetch_all", return_value=[]
        ):
            reports = self.client.get("/api/reports")
        self.assertEqual(reports.status_code, 200)
        self.assertIn("services", reports.get_json()["data"])
        self.assertIn("daily", reports.get_json()["data"])

    def test_health_endpoint_checks_the_mysql_connection(self):
        with patch("app.fetch_one", return_value={"database_connected": 1}):
            response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["database"], "connected")

    def test_settings_read_and_update_use_admin_session(self):
        self.authenticate()
        settings_payload = {
            "profile": {"id": 1, "name": "Admin User", "email": "admin@example.com", "role": "Administrator"},
            "preferences": {
                "timezone": "UTC",
                "email_notifications": False,
                "task_notifications": True,
                "activity_notifications": False,
                "compact_mode": False,
            },
        }
        with patch("routes.settings._settings", return_value=settings_payload):
            fetched = self.client.get("/api/settings")
        self.assertEqual(fetched.status_code, 200)

        conn = MagicMock()
        with (
            patch("routes.settings.connection", return_value=nullcontext(conn)),
            patch("routes.settings._settings", return_value=settings_payload),
        ):
            updated = self.client.put(
                "/api/settings",
                json={"email_notifications": False, "timezone": "UTC"},
                headers=self.headers(),
            )
        self.assertEqual(updated.status_code, 200)
        self.assertGreaterEqual(conn.cursor.return_value.execute.call_count, 2)


if __name__ == "__main__":
    unittest.main()
