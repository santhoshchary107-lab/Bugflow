# BugFlow Milestone 2 – Update Package

This package patches the existing BugFlow project. It is not a replacement application. It preserves Milestone 1 login/register, JWT authentication, PostgreSQL users/projects/issues, role management and dashboard features.

## Apply the patch

1. Stop the current Django and Vite servers with `Ctrl+C` in their respective terminal windows.
2. Extract the contents of this ZIP into the existing BugFlow project root folder:
   `C:\Users\ADMIN\Downloads\bugflow (1)\bugflow`
3. Allow Windows to replace files with matching names.
4. Do not delete or replace `frontend/src/styles.css`, `frontend/package.json`, your `.venv`, or your PostgreSQL database.
5. Open a PowerShell terminal at the project root and run:

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\launch_bugflow.ps1"
   ```

   The updated launcher applies the Django migration before starting the backend. It prompts for your existing PostgreSQL password if it is not already set in that process.
6. Open `http://127.0.0.1:5182/`.

The launcher leaves an already-running server alone. Stop both existing servers before the first start after applying this patch so the migration runs and the updated Python code is loaded.

## Database impact

Migration `accounts.0002_milestone2` adds:

- `issue_metadata` – business impact for each existing issue
- `issue_comments` – issue discussion, author and timestamp
- `issue_attachments` – uploaded file metadata and storage path
- `issue_activities` – activity/audit timeline
- `sprints` – sprint name, goal and dates
- `sprint_issues` – issue-to-sprint assignments

It also adds the `Testing` and `Closed` workflow states and sets the intended order: `Open → In Progress → Testing → Resolved → Closed`.

The migration does not delete, recreate, or clear the existing `users`, `projects`, or `issues` tables. The existing `issues.component` field is presented as “Affected module”. Existing legacy priority values are returned as P1–P4 in the API without rewriting original rows. New issues save P1–P4. Business impact is saved in the separate `issue_metadata` table.

Uploaded files are stored locally under `backend/media/issue_attachments/` and can be downloaded through the authenticated API.

Do not rerun the synthetic dataset SQL just to enable Milestone 2. The migration does not need the CSV files or dataset SQL.

## Implemented Milestone 2 features

### Day 1 – Issue classification and prioritization
- Issue type: Bug, Feature Request, Enhancement, Technical Debt
- Severity: Critical, High, Medium, Low
- Priority: P1, P2, P3, P4
- Affected module and business impact
- Classifications shown in the issue list and issue details and persisted to PostgreSQL

### Day 2 – Collaboration
- Issue comments with author and timestamp
- Attachment upload and authenticated download (10 MB maximum; image, PDF, text/log, CSV, JSON and ZIP extensions)
- Activity history for issue creation, edits, assignment, comments, attachments, sprint assignment and status changes
- Issue details screen with comments, attachments and activity timeline

### Day 3 – Sprint planning
- Create sprints with name, goal, start date and end date
- Unassigned issues appear in the backlog
- Select issues and add them to a sprint
- Sprint board with To Do, In Progress and Done columns
- Board updates after workflow transitions; sprint and issue assignment data are persisted

### Day 4 – Workflow
- Validated transitions: Open → In Progress → Testing → Resolved → Closed
- Testing can return to In Progress; Resolved can be reopened to In Progress
- Invalid transitions are rejected by the API
- Status changes are recorded with the actor and timestamp

### Day 5 – Integration and tests
- New screens use the existing JWT-protected Django API
- Milestone 1 features remain in the existing app
- Integration tests cover classification, detail edits, comments, attachment upload/download, activity history, sprint creation/backlog/assignment/board, valid and invalid transitions

## Verification

The supplied source was checked with:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) "backend")
$env:BUGFLOW_TEST_SQLITE = "1"
python backend\manage.py check
python backend\manage.py test accounts
python backend\manage.py makemigrations --check --dry-run
```

The verification run passes 9 tests and reports no model/migration drift. These checks use an isolated in-memory SQLite test database and do not modify the live PostgreSQL database.

For the local app, the launcher applies `python manage.py migrate` to your configured PostgreSQL `bugflow_db` before starting Django.
