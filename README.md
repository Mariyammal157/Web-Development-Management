# Web Management Environment with Integrated Management Services

This project keeps the existing Bootstrap frontend and adds a Flask REST API backed by MySQL. The frontend is served by Flask by default; records are not stored in browser `localStorage`.

## Requirements

- Python 3.10 or later
- MySQL 8.0 or a compatible MySQL server
- VS Code (optional)

## 1. Create the database

Start MySQL, then run `management.sql` from a MySQL client:

```sql
SOURCE C:/path/to/Management-Environment/management.sql;
```

Create a dedicated database account and grant it access. Replace the example password with your own:

```sql
CREATE USER IF NOT EXISTS 'management_app'@'127.0.0.1' IDENTIFIED BY 'REPLACE_WITH_A_STRONG_PASSWORD';
GRANT SELECT, INSERT, UPDATE, DELETE ON management_db.* TO 'management_app'@'127.0.0.1';
FLUSH PRIVILEGES;
```

The schema creates `admins`, `users`, `employees`, `services`, `tasks`, and `admin_settings`. It does not insert sample records.

## 2. Configure and install

Copy `.env.example` to `.env`, then set `SECRET_KEY`, `MYSQL_PASSWORD`, and any MySQL connection values. Generate a unique session key with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Do not commit `.env`; it is in `.gitignore`. For production, turn off debug mode and set `SESSION_COOKIE_SECURE=true` when serving over HTTPS.

In the VS Code terminal (PowerShell):

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell prevents environment activation, run the environment's Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For frontend files opened with Live Server, configure `FRONTEND_ORIGINS` in `.env` to the exact origin shown in the browser. The defaults include `localhost` and `127.0.0.1` on ports 5500 and 5501. If Live Server picks another port, add that origin. Keep the frontend and API on the same host (`localhost` with `localhost`, or `127.0.0.1` with `127.0.0.1`) so the session cookie works.

## 3. Create the first admin

From the project directory:

```powershell
python -m flask --app app create-admin
```

Enter an admin name and email when prompted, then choose a password of at least 12 characters. Passwords are stored as Werkzeug `scrypt` hashes.

## 4. Run

Start the application:

```powershell
python app.py
```

Open `http://127.0.0.1:5000/` in your browser. Flask serves the existing HTML pages and static assets, and protects management pages until an admin signs in. You may instead run Live Server for the frontend after adding its origin to `.env`; the API remains at port 5000.

Check the API and database connection at `http://127.0.0.1:5000/api/health`.

## API overview

All management APIs require an admin session. Mutating requests also require the CSRF token returned by `/api/auth/csrf` or `/api/auth/login`.

| Area | Endpoints |
| --- | --- |
| Auth | `GET /api/auth/csrf`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout` |
| Users | `GET/POST /api/users`, `GET/PUT/DELETE /api/users/<id>` |
| Employees | `GET/POST /api/employees`, `GET/PUT/DELETE /api/employees/<id>` |
| Services | `GET/POST /api/services`, `GET/PUT/DELETE /api/services/<id>` |
| Tasks | `GET/POST /api/tasks`, `GET/PUT/DELETE /api/tasks/<id>` |
| Dashboard | `GET /api/dashboard` |
| Reports | `GET /api/reports` |
| Settings | `GET/PUT /api/settings` |

List endpoints accept `q` for search and relevant filters such as `status`, `department`, `category`, and `priority`.

## Tests

Run the API unit tests from VS Code's Testing view or with:

```powershell
python -m unittest discover -s tests -v
```

Route tests mock database access so they do not modify real records. To verify the live MySQL connection after setup, use `/api/health`.
