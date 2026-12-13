# BugFlow Milestone 1 · Demo walkthrough

Estimated duration: 4–6 minutes.

## Before presenting

1. Start PostgreSQL and confirm `bugflow_db` contains `users`, `projects`, `issues`, and `workflow_states`.
2. Start Django in one VS Code terminal and Vite in another. Open the printed Vite URL.
3. If this is the first demo, register an account and promote it to Admin with the SQL in the README. Log out and back in.
4. Make sure the issue table contains the sample tickets from `sql/sample_tickets.sql`.

## Presentation sequence

1. **Registration:** show the Create account screen. Point out that a new account receives the Tester role automatically.
2. **Login and JWT:** register or sign in. Explain that successful login returns access and refresh JWTs and that protected API requests use the access token.
3. **Dashboard:** show issue counts, status summary, recent tickets, and project list populated from PostgreSQL.
4. **Issues and projects:** open Issues and Projects to show the stored milestone sample data.
5. **Roles:** as Admin, open Users and change one account among Developer, Tester, Admin, or Project Manager. Mention that non-admin users cannot change roles.
6. **Database:** open Database to show the active PostgreSQL database, host, and port.
7. **Close:** summarize the stack: React frontend, Django REST Framework API, JWT authentication, PostgreSQL storage.

## Demo recovery notes

- If an account cannot log in, use the email used at registration and the password entered then. Existing sample rows from pgAdmin do not automatically have a usable app password.
- If the API shows a database connection error, check the backend terminal’s database variables and confirm PostgreSQL is running.
- If an Admin role was just assigned in pgAdmin, sign out and sign back in to refresh the account role in the UI.
