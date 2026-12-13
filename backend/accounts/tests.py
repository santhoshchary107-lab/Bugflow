from django.db import connection
from django.test import TransactionTestCase
from rest_framework.test import APIClient


class AuthenticationAndRoleTests(TransactionTestCase):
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

    @classmethod
    def tearDownClass(cls):
        with connection.cursor() as cursor:
            cursor.execute("DROP TABLE IF EXISTS users")
        super().tearDownClass()

    def setUp(self):
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM users")
        self.client = APIClient()

    def register(self, email, name="Test User"):
        return self.client.post("/api/auth/register/", {
            "name": name,
            "email": email,
            "password": "SafePass123!",
        }, format="json")

    def login_as(self, email):
        response = self.client.post("/api/auth/login/", {
            "email": email,
            "password": "SafePass123!",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return response

    def test_registration_defaults_to_tester_and_jwt_authenticates_user(self):
        response = self.register("tester@example.com", "Taylor Tester")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["user"]["role"], "Tester")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        current = self.client.get("/api/auth/me/")
        self.assertEqual(current.status_code, 200)
        self.assertEqual(current.data["email"], "tester@example.com")

    def test_login_rejects_wrong_password(self):
        self.register("tester@example.com")
        response = self.client.post("/api/auth/login/", {
            "email": "tester@example.com",
            "password": "wrong-password",
        }, format="json")
        self.assertEqual(response.status_code, 401)

    def test_duplicate_email_is_rejected_case_insensitively(self):
        self.register("tester@example.com")
        response = self.register("TESTER@example.com")
        self.assertEqual(response.status_code, 409)

    def test_admin_can_assign_all_supported_roles_and_tester_cannot(self):
        tester = self.register("tester@example.com", "Taylor Tester")
        self.assertEqual(tester.status_code, 201)
        target_id = tester.data["user"]["id"]

        self.register("manager@example.com", "Morgan Manager")
        with connection.cursor() as cursor:
            cursor.execute("UPDATE users SET role = 'Admin' WHERE email = %s", ["manager@example.com"])

        self.login_as("tester@example.com")
        denied = self.client.patch(f"/api/users/{target_id}/role/", {"role": "Developer"}, format="json")
        self.assertEqual(denied.status_code, 403)

        self.client.credentials()
        self.login_as("manager@example.com")
        for role in ("Developer", "Tester", "Admin", "Project Manager"):
            changed = self.client.patch(f"/api/users/{target_id}/role/", {"role": role}, format="json")
            self.assertEqual(changed.status_code, 200)
            self.assertEqual(changed.data["role"], role)

