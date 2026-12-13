# BugFlow · Milestone 1

BugFlow is an issue-tracking demo built for the Python Full Stack Development internship.

## Technology

- **Backend:** Python, Django, Django REST Framework
- **Authentication:** short-lived JWT access tokens with refresh tokens
- **Database:** PostgreSQL; the backend maps to the existing `users`, `projects`, `issues`, and `workflow_states` tables
- **Frontend:** React with Vite

## Features

- Registration and login with email and password
- New accounts are assigned the **Tester** role automatically
- Four supported roles: **Developer**, **Tester**, **Admin**, and **Project Manager**
- Admin-only role changes from the Users screen
- JWT-protected issue, project, user, workflow, and database APIs
- Dashboard cards, status summary, recent tickets, and project list

## Requirements

- Python 3.10 or later
- Node.js 20 or later with npm
- PostgreSQL with the BugFlow tables already created

## Run the project in VS Code on Windows

Open this folder in VS Code, then open **Terminal → New Terminal**. Run backend and frontend in two separate terminals.

### 1. Install and start the Django API

```powershell
cd "C:\Users\ADMIN\Downloads\bugflow (1)\bugflow"
py -3 -m venv .venv-fullstack
.\.venv-fullstack\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Enter the PostgreSQL password into this terminal without saving it in a source file:

```powershell
$secure = Read-Host "PostgreSQL password" -AsSecureString
$env:BUGFLOW_DB_PASSWORD = [System.Net.NetworkCredential]::new("", $secure).Password
$env:DJANGO_SECRET_KEY = python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Run Django’s built-in migrations, then start the API:

```powershell
python backend\manage.py migrate
python backend\manage.py runserver 127.0.0.1:8000
```

Keep this terminal running. The existing BugFlow issue tables are not recreated or cleared; Django’s `LegacyUser` model maps to the existing `users` table without managing its schema. Core Django auth/admin tables are created by `migrate`.

### 2. Install and start the React frontend

Open a second VS Code terminal:

```powershell
cd "C:\Users\ADMIN\Downloads\bugflow (1)\bugflow\frontend"
npm install
npm run dev
```

Open the Vite address printed in that terminal, normally **http://127.0.0.1:5173**. Keep both terminals running. Vite forwards `/api` requests to Django on port 8000.

## PostgreSQL setup and first Admin

The backend expects a database named `bugflow_db` on `localhost:5432`, using PostgreSQL user `postgres`. If yours differs, set `BUGFLOW_DB_NAME`, `BUGFLOW_DB_HOST`, `BUGFLOW_DB_PORT`, and `BUGFLOW_DB_USER` in the backend terminal before starting Django.

In pgAdmin, select `bugflow_db`, open **Tools → Query Tool**, and run [`sql/user_roles.sql`](sql/user_roles.sql) once to make PostgreSQL default new `role` values to Tester. Registration also explicitly assigns Tester.

To bootstrap the first Admin:

1. Register your account in BugFlow. It starts with role Tester.
2. In pgAdmin’s Query Tool, promote that registered email:

   ```sql
   UPDATE users SET role = 'Admin' WHERE email = 'your-email@example.com';
   ```

3. Log out and log in again. The Users screen will then show role selectors. Changing a role takes effect on the next API request.

## API routes

| Method | Route | Access | Purpose |
|---|---|---|---|
| POST | `/api/auth/register/` | Public | Create a Tester account and return JWTs |
| POST | `/api/auth/login/` | Public | Verify credentials and return JWTs |
| POST | `/api/auth/refresh/` | Refresh token | Issue a new access token |
| GET | `/api/auth/me/` | Access token | Return the signed-in account |
| GET | `/api/auth/roles/` | Access token | List the supported roles |
| GET | `/api/users/` | Access token | List team members |
| PATCH | `/api/users/<id>/role/` | Admin access token | Change a user role |
| GET | `/api/issues/` | Access token | List issue tickets |
| GET | `/api/projects/` | Access token | List projects |
| GET | `/api/workflow-states/` | Access token | List workflow states |
| GET | `/api/database/` | Access token | Report PostgreSQL connection details |

JWT access tokens expire after 30 minutes; refresh tokens expire after one day. The React app stores them in browser local storage for this local internship demo.

## Tests and checks

From the project root, after installing dependencies:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) "backend")
$env:BUGFLOW_TEST_SQLITE = "1"
python backend\manage.py check
python backend\manage.py test accounts
```

These tests use a temporary SQLite `users` table so registration, password validation, JWT authentication, duplicate-email handling, and role permissions can be checked without altering PostgreSQL data. The running app itself uses PostgreSQL.

Build the frontend with:

```powershell
cd frontend
npm run build
```

## Documentation and evaluation

- [Demo walkthrough](docs/DEMO_SCRIPT.md)
- [Screenshot checklist](docs/SCREENSHOTS.md)
- [Screenshot output folder](docs/screenshots/)

This is an educational local demo. It is not hardened for public deployment.
