from datetime import date

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TransactionTestCase
from rest_framework.test import APIClient


class Milestone2ApiTests(TransactionTestCase):
    """Integration coverage for the M2 APIs using an isolated SQLite test DB."""
    reset_sequences = False

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with connection.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_date DATE NOT NULL,
                    email VARCHAR(255) NOT NULL,
                    name VARCHAR(100) NOT NULL,
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(50) NOT NULL DEFAULT 'Tester'
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    description TEXT,
                    created_date DATE,
                    project_manager_id INTEGER
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS workflow_states (
                    id INTEGER PRIMARY KEY,
                    state_name VARCHAR(80) NOT NULL,
                    sequence_number INTEGER NOT NULL
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS issues (
                    id INTEGER PRIMARY KEY,
                    issue_key VARCHAR(30) NOT NULL UNIQUE,
                    title VARCHAR(255) NOT NULL,
                    description TEXT NOT NULL,
                    issue_type VARCHAR(80), severity VARCHAR(30), priority VARCHAR(20),
                    status_id INTEGER NOT NULL, project_id INTEGER NOT NULL,
                    assigned_to INTEGER, created_by INTEGER NOT NULL, component VARCHAR(120),
                    environment TEXT, steps_to_reproduce TEXT, expected_result TEXT,
                    actual_result TEXT, resolution_summary TEXT, root_cause TEXT,
                    resolution_time_hours REAL, reopen_count INTEGER DEFAULT 0,
                    is_duplicate BOOLEAN DEFAULT FALSE, created_date DATE,
                    updated_date DATE, resolved_date DATE
                )
            """)

    @classmethod
    def tearDownClass(cls):
        with connection.cursor() as cursor:
            cursor.execute("DROP TABLE IF EXISTS issues")
            cursor.execute("DROP TABLE IF EXISTS workflow_states")
            cursor.execute("DROP TABLE IF EXISTS projects")
            cursor.execute("DROP TABLE IF EXISTS users")
        super().tearDownClass()

    def setUp(self):
        self.client = APIClient()
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM issues")
            cursor.execute("DELETE FROM workflow_states")
            cursor.execute("DELETE FROM projects")
            cursor.execute("DELETE FROM users")
            cursor.executemany(
                "INSERT INTO workflow_states (id, state_name, sequence_number) VALUES (%s, %s, %s)",
                [(1, "Open", 1), (2, "In Progress", 2), (3, "Testing", 3), (4, "Resolved", 4), (5, "Closed", 5)],
            )
            cursor.execute(
                "INSERT INTO projects (id, name, description, created_date, project_manager_id) VALUES (1, 'Demo project', 'Test project', %s, NULL)",
                [date.today()],
            )
        response = self.client.post("/api/auth/register/", {
            "name": "Milestone Tester", "email": "m2-tester@example.com", "password": "SafePass123!",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.user_id = response.data["user"]["id"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        self.media_root = settings.MEDIA_ROOT

    def set_role(self, role):
        """Promote the logged-in test user's role directly in the DB (role is re-read on every request)."""
        with connection.cursor() as cursor:
            cursor.execute("UPDATE users SET role = %s WHERE id = %s", [role, self.user_id])



    def add_issue(self, status_id=1, issue_id=1):
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO issues (
                    id, issue_key, title, description, issue_type, severity, priority,
                    status_id, project_id, assigned_to, created_by, component, environment,
                    steps_to_reproduce, expected_result, actual_result, reopen_count,
                    is_duplicate, created_date, updated_date
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,1,NULL,%s,%s,'Test env','','','','0',FALSE,%s,%s)
            """, [issue_id, f"BUG-{issue_id:04d}", "Test issue", "A test issue", "Bug", "Medium", "P3",
                  status_id, self.user_id, "Login", date.today(), date.today()])

    def test_issue_classification_and_business_impact_are_saved(self):
        response = self.client.post("/api/issues/", {
            "title": "Payment validation enhancement", "description": "A classification test",
            "project_id": 1, "issue_type": "Enhancement", "severity": "High", "priority": "P1",
            "affected_module": "Payments", "business_impact": "Checkout conversion is affected.",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["issue_type"], "Enhancement")
        self.assertEqual(response.data["priority"], "P1")
        self.assertEqual(response.data["affected_module"], "Payments")
        self.assertEqual(response.data["business_impact"], "Checkout conversion is affected.")
        listing = self.client.get("/api/issues/")
        self.assertEqual(listing.status_code, 200)
        listed = next(item for item in listing.data if item["id"] == response.data["id"])
        self.assertEqual(listed["issue_type"], "Enhancement")
        self.assertEqual(listed["severity"], "High")
        self.assertEqual(listed["priority"], "P1")
        self.assertEqual(listed["affected_module"], "Payments")

    def test_comments_attachments_and_activity_are_recorded(self):
        self.add_issue()
        comment_response = self.client.post("/api/issues/1/comments/", {"body": "I reproduced the issue."}, format="json")
        self.assertEqual(comment_response.status_code, 201)
        self.assertEqual(comment_response.data["author"], "Milestone Tester")
        self.assertTrue(comment_response.data["created_at"])

        file = SimpleUploadedFile("screen.png", b"fake-png-content", content_type="image/png")
        upload_response = self.client.post("/api/issues/1/attachments/", {"file": file}, format="multipart")
        self.assertEqual(upload_response.status_code, 201, upload_response.data)
        self.assertEqual(upload_response.data["name"], "screen.png")
        download_response = self.client.get(f"/api/attachments/{upload_response.data['id']}/download/")
        self.assertEqual(download_response.status_code, 200)
        self.assertEqual(b"".join(download_response.streaming_content), b"fake-png-content")

        activity_response = self.client.get("/api/issues/1/activities/")
        actions = [item["action"] for item in activity_response.data]
        self.assertIn("comment", actions)
        self.assertIn("attachment", actions)
        # Remove the uploaded test file from local storage.
        from accounts.models import IssueAttachment
        for item in IssueAttachment.objects.all():
            item.file.delete(save=False)

    def test_sprint_creation_backlog_assignment_and_board(self):
        self.add_issue()
        self.set_role("Project Manager")
        sprint_response = self.client.post("/api/sprints/", {
            "name": "Sprint 1", "goal": "Stabilize login", "start_date": "2026-11-20", "end_date": "2026-12-04",
        }, format="json")
        self.assertEqual(sprint_response.status_code, 201, sprint_response.data)
        sprint_id = sprint_response.data["id"]
        backlog = self.client.get("/api/backlog/")
        self.assertEqual([item["id"] for item in backlog.data], [1])
        assigned = self.client.post(f"/api/sprints/{sprint_id}/issues/", {"issue_id": 1}, format="json")
        self.assertEqual(assigned.status_code, 201)
        board = self.client.get(f"/api/sprints/{sprint_id}/")
        self.assertEqual(len(board.data["board"]["To Do"]), 1)
        self.assertEqual(len(self.client.get("/api/backlog/").data), 0)
        self.client.post("/api/issues/1/transition/", {"status": "In Progress"}, format="json")
        board = self.client.get(f"/api/sprints/{sprint_id}/")
        self.assertEqual(len(board.data["board"]["To Do"]), 0)
        self.assertEqual(len(board.data["board"]["In Progress"]), 1)
        self.client.post("/api/issues/1/transition/", {"status": "Testing"}, format="json")
        self.client.post("/api/issues/1/transition/", {"status": "Resolved"}, format="json")
        board = self.client.get(f"/api/sprints/{sprint_id}/")
        self.assertEqual(len(board.data["board"]["Done"]), 1)

    def test_issue_detail_updates_classification_assignment_and_business_impact(self):
        self.add_issue()
        self.set_role("Admin")
        response = self.client.patch("/api/issues/1/", {
            "issue_type": "Technical Debt", "severity": "Critical", "priority": "P1",
            "affected_module": "Authentication", "business_impact": "Sign-in is blocked.",
            "assigned_to": self.user_id,
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["issue_type"], "Technical Debt")
        self.assertEqual(response.data["severity"], "Critical")
        self.assertEqual(response.data["priority"], "P1")
        self.assertEqual(response.data["affected_module"], "Authentication")
        self.assertEqual(response.data["business_impact"], "Sign-in is blocked.")
        self.assertEqual(response.data["assigned_to_id"], self.user_id)
        activities = self.client.get("/api/issues/1/activities/").data
        self.assertGreaterEqual(len(activities), 5)

    def test_valid_and_invalid_workflow_transitions(self):
        self.add_issue()
        invalid = self.client.post("/api/issues/1/transition/", {"status": "Resolved"}, format="json")
        self.assertEqual(invalid.status_code, 400)
        for next_status in ("In Progress", "Testing", "Resolved", "Closed"):
            changed = self.client.post("/api/issues/1/transition/", {"status": next_status}, format="json")
            self.assertEqual(changed.status_code, 200, changed.data)
            self.assertEqual(changed.data["status"], next_status)
        blocked = self.client.post("/api/issues/1/transition/", {"status": "In Progress"}, format="json")
        self.assertEqual(blocked.status_code, 400)
        activities = self.client.get("/api/issues/1/activities/").data
        status_events = [item for item in activities if item["action"] == "status"]
        self.assertEqual(len(status_events), 4)
        self.assertEqual(status_events[0]["to_value"], "Closed")

    def test_developer_cannot_create_or_edit_issues(self):
        self.add_issue()
        self.set_role("Developer")
        create = self.client.post("/api/issues/", {
            "title": "Should be blocked", "description": "x", "project_id": 1,
        }, format="json")
        self.assertEqual(create.status_code, 403)
        edit = self.client.patch("/api/issues/1/", {"severity": "Critical"}, format="json")
        self.assertEqual(edit.status_code, 403)
        delete = self.client.delete("/api/issues/1/")
        self.assertEqual(delete.status_code, 403)

    def test_developer_can_only_transition_their_own_assigned_issues(self):
        self.add_issue()
        self.set_role("Developer")
        unassigned = self.client.post("/api/issues/1/transition/", {"status": "In Progress"}, format="json")
        self.assertEqual(unassigned.status_code, 403)
        with connection.cursor() as cursor:
            cursor.execute("UPDATE issues SET assigned_to = %s WHERE id = 1", [self.user_id])
        assigned = self.client.post("/api/issues/1/transition/", {"status": "In Progress"}, format="json")
        self.assertEqual(assigned.status_code, 200, assigned.data)

    def test_only_manager_can_create_sprint_or_assign_issues(self):
        self.add_issue()
        self.set_role("Tester")
        blocked = self.client.post("/api/sprints/", {
            "name": "Sprint X", "start_date": "2026-11-20", "end_date": "2026-12-04",
        }, format="json")
        self.assertEqual(blocked.status_code, 403)

    def test_manager_can_delete_issue_and_related_records_are_removed(self):
        self.add_issue()
        self.client.post("/api/issues/1/comments/", {"body": "note"}, format="json")
        self.set_role("Admin")
        delete = self.client.delete("/api/issues/1/")
        self.assertEqual(delete.status_code, 204)
        self.assertFalse(self.client.get("/api/issues/1/").status_code == 200)
        from accounts.models import IssueComment
        self.assertEqual(IssueComment.objects.filter(issue_id=1).count(), 0)
