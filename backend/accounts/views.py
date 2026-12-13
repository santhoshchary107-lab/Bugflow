
import os

from django.contrib.auth.hashers import check_password, make_password
from django.db import IntegrityError, connection, transaction
from django.http import FileResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import (
    IssueActivity,
    IssueAttachment,
    IssueComment,
    IssueMetadata,
    LegacyUser,
    ROLE_CHOICES,
    Sprint,
    SprintIssue,
)
from .permissions import IsBugFlowAdmin


ISSUE_TYPES = {"Bug", "Feature Request", "Enhancement", "Technical Debt", "Feature", "Task"}
SEVERITIES = {"Critical", "High", "Medium", "Low"}
PRIORITIES = {"P1", "P2", "P3", "P4"}
LEGACY_PRIORITY_MAP = {
    "Critical": "P1",
    "High": "P2",
    "Medium": "P3",
    "Low": "P4",
}
WORKFLOW = ["Open", "In Progress", "Testing", "Resolved", "Closed"]

ALLOWED_TRANSITIONS = {
    "Open": {"In Progress"},
    "In Progress": {"Testing"},
    "Testing": {"In Progress", "Resolved"},
    "Resolved": {"Closed", "In Progress"},
    "Closed": set(),
}

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp",
    ".pdf", ".txt", ".log", ".csv", ".json", ".zip"
}

MANAGER_ROLES = {"Admin", "Project Manager"}


def forbidden(message):
    return Response(
        {"detail": message},
        status=status.HTTP_403_FORBIDDEN
    )


def user_payload(user):
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "created_date": user.created_date,
    }


def token_payload(user):
    refresh = RefreshToken.for_user(user)
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
        "user": user_payload(user),
    }


def verify_password(raw_password, encoded_password):
    try:
        return check_password(raw_password, encoded_password)
    except (TypeError, ValueError):
        return False


def fetch_rows(sql, params=None):
    with connection.cursor() as cursor:
        cursor.execute(sql, params or [])
        columns = [column[0] for column in cursor.description]
        return [
            dict(zip(columns, row))
            for row in cursor.fetchall()
        ]


def issue_exists(issue_id):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT id FROM issues WHERE id = %s",
            [issue_id]
        )
        return cursor.fetchone() is not None


def normalize_issue(row):
    if not row:
        return row

    row["priority"] = LEGACY_PRIORITY_MAP.get(
        row.get("priority"),
        row.get("priority")
    )
    row["affected_module"] = row.get("component") or ""
    row["business_impact"] = row.get("business_impact") or ""

    return row


def issue_select_sql():
    return """
        SELECT i.id, i.issue_key, i.title, i.description,
               i.issue_type, i.severity, i.priority, i.component,
               i.environment, i.steps_to_reproduce,
               i.expected_result, i.actual_result,
               i.is_duplicate, i.reopen_count,
               i.resolution_summary, i.root_cause,
               i.resolution_time_hours, i.created_date,
               i.updated_date, i.resolved_date,
               ws.state_name AS status,
               p.name AS project,
               COALESCE(a.name, 'Unassigned') AS assigned_to,
               i.assigned_to AS assigned_to_id,
               creator.name AS created_by,
               COALESCE(im.business_impact, '') AS business_impact,
               (
                   SELECT si.sprint_id
                   FROM sprint_issues si
                   WHERE si.issue_id = i.id
                   ORDER BY si.id DESC
                   LIMIT 1
               ) AS sprint_id
        FROM issues i
        LEFT JOIN workflow_states ws ON ws.id = i.status_id
        LEFT JOIN projects p ON p.id = i.project_id
        LEFT JOIN users a ON a.id = i.assigned_to
        LEFT JOIN users creator ON creator.id = i.created_by
        LEFT JOIN issue_metadata im ON im.issue_id = i.id
    """


def get_issue(issue_id):
    rows = fetch_rows(
        issue_select_sql() + " WHERE i.id = %s",
        [issue_id]
    )
    return normalize_issue(rows[0]) if rows else None


def get_issues(
    where_sql="",
    params=None,
    order="i.created_date DESC, i.id DESC"
):
    sql = issue_select_sql()

    if where_sql:
        sql += " WHERE " + where_sql

    sql += " ORDER BY " + order

    return [
        normalize_issue(row)
        for row in fetch_rows(sql, params or [])
    ]


def log_activity(
    issue_id,
    actor_id,
    action,
    message="",
    from_value="",
    to_value=""
):
    IssueActivity.objects.create(
        issue_id=issue_id,
        actor_id=actor_id,
        action=action,
        message=message,
        from_value=str(from_value or ""),
        to_value=str(to_value or ""),
    )


def user_name(user_id):
    if not user_id:
        return "System"

    user = LegacyUser.objects.filter(pk=user_id).only("name").first()

    return user.name if user else "Former user"


def comment_payload(comment):
    return {
        "id": comment.id,
        "issue_id": comment.issue_id,
        "author_id": comment.author_id,
        "author": user_name(comment.author_id),
        "body": comment.body,
        "created_at": comment.created_at,
        "updated_at": comment.updated_at,
    }


def attachment_payload(attachment, request):
    return {
        "id": attachment.id,
        "issue_id": attachment.issue_id,
        "uploaded_by_id": attachment.uploaded_by_id,
        "uploaded_by": user_name(attachment.uploaded_by_id),
        "name": attachment.original_name,
        "content_type": attachment.content_type,
        "file_size": attachment.file_size,
        "created_at": attachment.created_at,
        "download_url": request.build_absolute_uri(
            f"/api/attachments/{attachment.id}/download/"
        ),
    }


# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------

class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        name = str(request.data.get("name", "")).strip()
        email = str(request.data.get("email", "")).strip().lower()
        password = str(request.data.get("password", ""))

        if (
            not name or len(name) > 100
            or not email or len(email) > 255
            or "@" not in email
        ):
            return Response(
                {"detail": "Enter a name and a valid email address."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(password) < 8:
            return Response(
                {"detail": "Password must be at least 8 characters."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if LegacyUser.objects.filter(email__iexact=email).exists():
            return Response(
                {"detail": "An account with this email already exists. Please log in."},
                status=status.HTTP_409_CONFLICT
            )

        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO users
                        (created_date, email, name, password_hash, role)
                        VALUES (%s, %s, %s, %s, %s)
                        RETURNING id
                        """,
                        [
                            timezone.localdate(),
                            email,
                            name,
                            make_password(password),
                            "Tester",
                        ],
                    )
                    user_id = cursor.fetchone()[0]

                user = LegacyUser.objects.get(pk=user_id)

        except IntegrityError:
            return Response(
                {"detail": "An account with this email already exists."},
                status=status.HTTP_409_CONFLICT
            )

        return Response(
            token_payload(user),
            status=status.HTTP_201_CREATED
        )


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = str(request.data.get("email", "")).strip()
        password = str(request.data.get("password", ""))

        user = LegacyUser.objects.filter(
            email__iexact=email
        ).first()

        if not user or not verify_password(
            password,
            user.password_hash
        ):
            return Response(
                {"detail": "Email or password is incorrect."},
                status=status.HTTP_401_UNAUTHORIZED
            )

        return Response(token_payload(user))


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(user_payload(request.user))


class RoleOptionsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response([
            {"value": role[0], "label": role[1]}
            for role in ROLE_CHOICES
        ])


class UserListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        users = LegacyUser.objects.all().order_by("name")

        return Response([
            user_payload(user)
            for user in users
        ])


class RoleChangeView(APIView):
    permission_classes = [IsBugFlowAdmin]

    def patch(self, request, user_id):
        role = request.data.get("role")

        if role not in [choice[0] for choice in ROLE_CHOICES]:
            return Response(
                {"detail": "Invalid role."},
                status=status.HTTP_400_BAD_REQUEST
            )

        user = LegacyUser.objects.filter(pk=user_id).first()

        if not user:
            return Response(
                {"detail": "User not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        user.role = role
        user.save(update_fields=["role"])

        return Response({
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
        })


class DatabaseView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            connection.ensure_connection()
            cfg = connection.settings_dict

            return Response({
                "status": "connected",
                "database": connection.vendor,
                "name": cfg.get("NAME"),
                "host": cfg.get("HOST"),
                "port": cfg.get("PORT"),
            })

        except Exception:
            return Response(
                {"status": "disconnected"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE
            )


# --------------------------------------------------
# PROJECTS
# --------------------------------------------------

class ProjectsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        projects = fetch_rows("""
            SELECT p.id, p.name, p.description, p.created_date,
                   p.project_manager_id, u.name AS project_manager
            FROM projects p
            LEFT JOIN users u ON u.id = p.project_manager_id
            ORDER BY p.created_date DESC, p.id DESC
        """)

        return Response(projects)


# --------------------------------------------------
# WORKFLOW STATES
# --------------------------------------------------

class WorkflowStatesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(fetch_rows(
            """
            SELECT id, state_name, sequence_number
            FROM workflow_states
            ORDER BY sequence_number, id
            """
        ))


# --------------------------------------------------
# ISSUES
# --------------------------------------------------

class IssuesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        clauses = []
        params = []

        for key, column in (
            ("project_id", "i.project_id"),
            ("status", "ws.state_name"),
            ("severity", "i.severity"),
            ("issue_type", "i.issue_type"),
        ):
            value = request.query_params.get(key)

            if value:
                clauses.append(f"{column} = %s")
                params.append(value)

        priority = request.query_params.get("priority")

        if priority:
            legacy_values = [
                key for key, value in LEGACY_PRIORITY_MAP.items()
                if value == priority
            ]

            if priority in PRIORITIES and legacy_values:
                placeholders = ",".join(
                    ["%s"] * len(legacy_values)
                )
                clauses.append(
                    f"(i.priority = %s OR i.priority IN ({placeholders}))"
                )
                params.extend([priority] + legacy_values)

            else:
                clauses.append("i.priority = %s")
                params.append(priority)

        search = request.query_params.get("search")

        if search:
            clauses.append("""
                (
                    LOWER(i.issue_key) LIKE LOWER(%s)
                    OR LOWER(i.title) LIKE LOWER(%s)
                    OR LOWER(i.description) LIKE LOWER(%s)
                    OR LOWER(i.component) LIKE LOWER(%s)
                )
            """)
            params.extend([f"%{search}%"] * 4)

        where_sql = " AND ".join(clauses)

        return Response(get_issues(where_sql, params))

    def post(self, request):
        if request.user.role == "Developer":
            return forbidden(
                "Developers cannot report new issues. Ask a Tester, Project Manager, or Admin to create it."
            )

        title = str(request.data.get("title", "")).strip()
        description = str(request.data.get("description", "")).strip()
        issue_type = str(request.data.get("issue_type", "Bug")).strip()
        severity = str(request.data.get("severity", "Medium")).strip()
        priority = str(request.data.get("priority", "P3")).strip()

        component = str(
            request.data.get(
                "affected_module",
                request.data.get("component", "")
            )
        ).strip()

        business_impact = str(
            request.data.get("business_impact", "")
        ).strip()

        environment = str(
            request.data.get("environment", "")
        ).strip()

        steps = str(
            request.data.get("steps_to_reproduce", "")
        ).strip()

        expected = str(
            request.data.get("expected_result", "")
        ).strip()

        actual = str(
            request.data.get("actual_result", "")
        ).strip()

        try:
            project_id = int(request.data.get("project_id"))
        except (TypeError, ValueError):
            return Response(
                {"detail": "Please select a valid project."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not title or not description or not component:
            return Response(
                {"detail": "Title, description, and affected module are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(title) > 255:
            return Response(
                {"detail": "Title must be 255 characters or fewer."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(component) > 120:
            return Response(
                {"detail": "Affected module must be 120 characters or fewer."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if issue_type not in ISSUE_TYPES:
            return Response(
                {"detail": "Select a valid issue type."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if severity not in SEVERITIES:
            return Response(
                {"detail": "Select a valid severity."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if priority not in PRIORITIES:
            return Response(
                {"detail": "Priority must be P1, P2, P3, or P4."},
                status=status.HTTP_400_BAD_REQUEST
            )

        assigned_to = request.data.get("assigned_to") or None

        if assigned_to:
            try:
                assigned_to = int(assigned_to)
            except (TypeError, ValueError):
                return Response(
                    {"detail": "Select a valid assignee."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        try:
            with transaction.atomic():
                with connection.cursor() as cursor:

                    if connection.vendor == "postgresql":
                        cursor.execute(
                            "LOCK TABLE issues IN EXCLUSIVE MODE"
                        )

                    cursor.execute(
                        "SELECT id FROM projects WHERE id = %s",
                        [project_id]
                    )

                    if not cursor.fetchone():
                        return Response(
                            {"detail": "Selected project was not found."},
                            status=status.HTTP_404_NOT_FOUND
                        )

                    if assigned_to:
                        cursor.execute(
                            "SELECT id FROM users WHERE id = %s",
                            [assigned_to]
                        )

                        if not cursor.fetchone():
                            return Response(
                                {"detail": "Selected assignee was not found."},
                                status=status.HTTP_404_NOT_FOUND
                            )

                    cursor.execute("""
                        SELECT id
                        FROM workflow_states
                        WHERE state_name = 'Open'
                        ORDER BY sequence_number
                        LIMIT 1
                    """)

                    open_state = cursor.fetchone()

                    if not open_state:
                        return Response(
                            {"detail": "The Open workflow status is missing. Run migrations first."},
                            status=status.HTTP_400_BAD_REQUEST
                        )

                    cursor.execute(
                        "SELECT COALESCE(MAX(id), 0) + 1 FROM issues"
                    )

                    issue_id = cursor.fetchone()[0]
                    issue_key = f"BUG-{issue_id:04d}"
                    today = timezone.localdate()

                    cursor.execute("""
                        INSERT INTO issues (
                            id, created_date, updated_date,
                            is_duplicate, issue_key, issue_type,
                            priority, reopen_count, severity,
                            title, created_by, project_id,
                            status_id, description, assigned_to,
                            component, environment,
                            steps_to_reproduce,
                            expected_result, actual_result
                        )
                        VALUES (
                            %s,%s,%s,FALSE,%s,%s,%s,0,%s,%s,
                            %s,%s,%s,%s,%s,%s,%s,%s,%s,%s
                        )
                    """, [
                        issue_id, today, today, issue_key,
                        issue_type, priority, severity, title,
                        request.user.id, project_id, open_state[0],
                        description, assigned_to, component,
                        environment, steps, expected, actual,
                    ])

                IssueMetadata.objects.update_or_create(
                    issue_id=issue_id,
                    defaults={"business_impact": business_impact}
                )

                log_activity(
                    issue_id,
                    request.user.id,
                    "created",
                    "Issue created",
                    to_value=issue_key
                )

                if assigned_to:
                    log_activity(
                        issue_id,
                        request.user.id,
                        "assignment",
                        "Issue assigned",
                        to_value=user_name(assigned_to)
                    )

        except IntegrityError:
            return Response(
                {"detail": "Could not create the issue. Please try again."},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            get_issue(issue_id),
            status=status.HTTP_201_CREATED
        )


class IssueDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, issue_id):
        issue = get_issue(issue_id)

        if not issue:
            return Response(
                {"detail": "Issue not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        return Response(issue)

    @transaction.atomic
    def patch(self, request, issue_id):
        if request.user.role not in MANAGER_ROLES:
            return forbidden(
                "Only an Admin or Project Manager can edit issue classification and assignment."
            )

        if not issue_exists(issue_id):
            return Response(
                {"detail": "Issue not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        before = get_issue(issue_id)

        mapping = {
            "title": "title",
            "description": "description",
            "issue_type": "issue_type",
            "severity": "severity",
            "priority": "priority",
            "environment": "environment",
            "steps_to_reproduce": "steps_to_reproduce",
            "expected_result": "expected_result",
            "actual_result": "actual_result",
        }

        updates = {}

        for api_field, db_field in mapping.items():
            if api_field in request.data:
                value = str(request.data.get(api_field) or "").strip()

                if api_field == "issue_type" and value not in ISSUE_TYPES:
                    return Response(
                        {"detail": "Select a valid issue type."},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                if api_field == "severity" and value not in SEVERITIES:
                    return Response(
                        {"detail": "Select a valid severity."},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                if api_field == "priority" and value not in PRIORITIES:
                    return Response(
                        {"detail": "Priority must be P1, P2, P3, or P4."},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                if api_field == "title" and not value:
                    return Response(
                        {"detail": "Issue title cannot be empty."},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                updates[db_field] = value

        if "affected_module" in request.data or "component" in request.data:
            component = str(
                request.data.get(
                    "affected_module",
                    request.data.get("component", "")
                )
            ).strip()

            if len(component) > 120:
                return Response(
                    {"detail": "Affected module must be 120 characters or fewer."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            updates["component"] = component

        assigned_to = None

        if "assigned_to_id" in request.data or "assigned_to" in request.data:
            assigned_to = request.data.get(
                "assigned_to_id",
                request.data.get("assigned_to")
            ) or None

            if assigned_to:
                try:
                    assigned_to = int(assigned_to)
                except (TypeError, ValueError):
                    return Response(
                        {"detail": "Select a valid assignee."},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                if not LegacyUser.objects.filter(pk=assigned_to).exists():
                    return Response(
                        {"detail": "Selected assignee was not found."},
                        status=status.HTTP_404_NOT_FOUND
                    )

            updates["assigned_to"] = assigned_to

        if "business_impact" in request.data:
            new_impact = str(
                request.data.get("business_impact") or ""
            ).strip()

            old_impact = before.get("business_impact") or ""

            IssueMetadata.objects.update_or_create(
                issue_id=issue_id,
                defaults={"business_impact": new_impact}
            )

            if old_impact != new_impact:
                log_activity(
                    issue_id,
                    request.user.id,
                    "updated",
                    "Updated business impact",
                    old_impact,
                    new_impact
                )

        if updates:
            updates["updated_date"] = timezone.localdate()

            set_clause = ", ".join(
                f"{column} = %s"
                for column in updates
            )

            with connection.cursor() as cursor:
                cursor.execute(
                    f"UPDATE issues SET {set_clause} WHERE id = %s",
                    list(updates.values()) + [issue_id]
                )

            for field, new_value in updates.items():
                old_value = (
                    before.get("affected_module")
                    if field == "component"
                    else before.get(field)
                )

                if field == "assigned_to":
                    old_value = before.get("assigned_to") or "Unassigned"
                    new_value = (
                        user_name(new_value)
                        if new_value else "Unassigned"
                    )

                if (
                    str(old_value or "") != str(new_value or "")
                    and field != "updated_date"
                ):
                    label = (
                        "affected module"
                        if field == "component"
                        else field.replace("_", " ")
                    )

                    log_activity(
                        issue_id,
                        request.user.id,
                        "updated",
                        f"Updated {label}",
                        old_value,
                        new_value
                    )

        return Response(get_issue(issue_id))

    def delete(self, request, issue_id):
        if request.user.role not in MANAGER_ROLES:
            return forbidden(
                "Only an Admin or Project Manager can delete issues."
            )

        issue = get_issue(issue_id)

        if not issue:
            return Response(
                {"detail": "Issue not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        with transaction.atomic():
            for attachment in IssueAttachment.objects.filter(
                issue_id=issue_id
            ):
                attachment.file.delete(save=False)

            IssueAttachment.objects.filter(issue_id=issue_id).delete()
            IssueComment.objects.filter(issue_id=issue_id).delete()
            IssueActivity.objects.filter(issue_id=issue_id).delete()
            SprintIssue.objects.filter(issue_id=issue_id).delete()
            IssueMetadata.objects.filter(issue_id=issue_id).delete()

            with connection.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM issues WHERE id = %s",
                    [issue_id]
                )

        return Response(status=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------
# COMMENTS
# --------------------------------------------------

class IssueCommentsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, issue_id):
        if not issue_exists(issue_id):
            return Response(
                {"detail": "Issue not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        comments = IssueComment.objects.filter(issue_id=issue_id)

        return Response([
            comment_payload(comment)
            for comment in comments
        ])

    def post(self, request, issue_id):
        if not issue_exists(issue_id):
            return Response(
                {"detail": "Issue not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        body = str(
            request.data.get(
                "body",
                request.data.get("comment", "")
            )
        ).strip()

        if not body:
            return Response(
                {"detail": "Comment cannot be empty."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(body) > 10000:
            return Response(
                {"detail": "Comment must be 10,000 characters or fewer."},
                status=status.HTTP_400_BAD_REQUEST
            )

        comment = IssueComment.objects.create(
            issue_id=issue_id,
            author_id=request.user.id,
            body=body
        )

        log_activity(
            issue_id,
            request.user.id,
            "comment",
            "Comment added"
        )

        return Response(
            comment_payload(comment),
            status=status.HTTP_201_CREATED
        )


# --------------------------------------------------
# ATTACHMENTS
# --------------------------------------------------

class IssueAttachmentsView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, issue_id):
        if not issue_exists(issue_id):
            return Response(
                {"detail": "Issue not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        attachments = IssueAttachment.objects.filter(
            issue_id=issue_id
        )

        return Response([
            attachment_payload(item, request)
            for item in attachments
        ])

    def post(self, request, issue_id):
        if not issue_exists(issue_id):
            return Response(
                {"detail": "Issue not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        uploaded = request.FILES.get("file")

        if not uploaded:
            return Response(
                {"detail": "Choose a file to upload."},
                status=status.HTTP_400_BAD_REQUEST
            )

        original_name = os.path.basename(
            uploaded.name.replace("\\", "/")
        )[:255]

        extension = os.path.splitext(original_name)[1].lower()

        if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
            return Response(
                {"detail": "Unsupported file type. Upload an image, PDF, text/log, CSV, JSON, or ZIP file."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if uploaded.size > MAX_ATTACHMENT_BYTES:
            return Response(
                {"detail": "File size must be 10 MB or smaller."},
                status=status.HTTP_400_BAD_REQUEST
            )

        attachment = IssueAttachment.objects.create(
            issue_id=issue_id,
            uploaded_by_id=request.user.id,
            file=uploaded,
            original_name=original_name,
            content_type=getattr(uploaded, "content_type", "") or "",
            file_size=uploaded.size,
        )

        log_activity(
            issue_id,
            request.user.id,
            "attachment",
            f"Attachment uploaded: {original_name}"
        )

        return Response(
            attachment_payload(attachment, request),
            status=status.HTTP_201_CREATED
        )


class AttachmentDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, attachment_id):
        attachment = IssueAttachment.objects.filter(
            pk=attachment_id
        ).first()

        if not attachment or not attachment.file:
            return Response(
                {"detail": "Attachment not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        try:
            handle = attachment.file.open("rb")
        except (FileNotFoundError, OSError):
            return Response(
                {"detail": "Stored attachment file is unavailable."},
                status=status.HTTP_404_NOT_FOUND
            )

        response = FileResponse(
            handle,
            as_attachment=True,
            filename=attachment.original_name
        )

        response["X-Content-Type-Options"] = "nosniff"

        return response


# --------------------------------------------------
# ISSUE ACTIVITY
# --------------------------------------------------

class IssueActivitiesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, issue_id):
        if not issue_exists(issue_id):
            return Response(
                {"detail": "Issue not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        activities = IssueActivity.objects.filter(
            issue_id=issue_id
        )

        return Response([
            {
                "id": item.id,
                "issue_id": item.issue_id,
                "actor_id": item.actor_id,
                "actor": user_name(item.actor_id),
                "action": item.action,
                "from_value": item.from_value,
                "to_value": item.to_value,
                "message": item.message,
                "created_at": item.created_at,
            }
            for item in activities
        ])


# --------------------------------------------------
# ISSUE WORKFLOW
# --------------------------------------------------

class IssueTransitionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, issue_id):
        new_status = str(
            request.data.get("status", "")
        ).strip()

        if new_status not in WORKFLOW:
            return Response(
                {"detail": f"Status must be one of: {', '.join(WORKFLOW)}."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if request.user.role == "Developer":
            current = get_issue(issue_id)

            if not current:
                return Response(
                    {"detail": "Issue not found."},
                    status=status.HTTP_404_NOT_FOUND
                )

            if current.get("assigned_to_id") != request.user.id:
                return forbidden(
                    "Developers can only update the status of issues assigned to them."
                )

        with transaction.atomic():

            if connection.vendor == "postgresql":
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT id FROM issues WHERE id = %s FOR UPDATE",
                        [issue_id]
                    )

                    if not cursor.fetchone():
                        return Response(
                            {"detail": "Issue not found."},
                            status=status.HTTP_404_NOT_FOUND
                        )

            issue = get_issue(issue_id)

            if not issue:
                return Response(
                    {"detail": "Issue not found."},
                    status=status.HTTP_404_NOT_FOUND
                )

            old_status = issue.get("status") or "Open"

            if new_status not in ALLOWED_TRANSITIONS.get(old_status, set()):
                allowed = sorted(
                    ALLOWED_TRANSITIONS.get(old_status, set())
                )

                allowed_text = (
                    ", ".join(allowed)
                    if allowed else "no further status"
                )

                return Response(
                    {
                        "detail": f"Invalid transition from {old_status}. Allowed next status: {allowed_text}."
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id FROM workflow_states WHERE state_name = %s",
                    [new_status]
                )

                state_row = cursor.fetchone()

                if not state_row:
                    return Response(
                        {"detail": "Workflow states are not fully installed. Run backend migrations."},
                        status=status.HTTP_409_CONFLICT
                    )

                if old_status == "Resolved" and new_status == "In Progress":
                    cursor.execute("""
                        UPDATE issues
                        SET status_id = %s,
                            updated_date = %s,
                            resolved_date = NULL,
                            reopen_count = reopen_count + 1
                        WHERE id = %s
                    """, [
                        state_row[0],
                        timezone.localdate(),
                        issue_id
                    ])

                elif new_status == "Resolved":
                    cursor.execute("""
                        UPDATE issues
                        SET status_id = %s,
                            updated_date = %s,
                            resolved_date = %s
                        WHERE id = %s
                    """, [
                        state_row[0],
                        timezone.localdate(),
                        timezone.localdate(),
                        issue_id
                    ])

                else:
                    cursor.execute("""
                        UPDATE issues
                        SET status_id = %s,
                            updated_date = %s
                        WHERE id = %s
                    """, [
                        state_row[0],
                        timezone.localdate(),
                        issue_id
                    ])

            log_activity(
                issue_id,
                request.user.id,
                "status",
                "Status changed",
                old_status,
                new_status
            )

        return Response(get_issue(issue_id))


# --------------------------------------------------
# BACKLOG
# --------------------------------------------------

class BacklogView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(get_issues(
            """
            NOT EXISTS (
                SELECT 1
                FROM sprint_issues si
                WHERE si.issue_id = i.id
            )
            """,
            order="i.created_date ASC, i.id ASC"
        ))


# --------------------------------------------------
# SPRINT MANAGEMENT
# --------------------------------------------------

class SprintsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = fetch_rows("""
            SELECT s.id, s.name, s.goal, s.start_date,
                   s.end_date, s.status, s.created_by_id,
                   s.created_at, s.updated_at,
                   COUNT(si.id) AS issue_count
            FROM sprints s
            LEFT JOIN sprint_issues si ON si.sprint_id = s.id
            GROUP BY s.id
            ORDER BY s.start_date DESC, s.id DESC
        """)

        return Response(rows)

    def post(self, request):
        if request.user.role not in MANAGER_ROLES:
            return forbidden(
                "Only an Admin or Project Manager can create sprints."
            )

        name = str(request.data.get("name", "")).strip()
        goal = str(request.data.get("goal", "")).strip()

        start_date = parse_date(
            str(request.data.get("start_date", ""))
        )

        end_date = parse_date(
            str(request.data.get("end_date", ""))
        )

        if not name or len(name) > 120:
            return Response(
                {"detail": "Sprint name is required and must be 120 characters or fewer."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not start_date or not end_date:
            return Response(
                {"detail": "Enter valid sprint start and end dates."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if end_date < start_date:
            return Response(
                {"detail": "Sprint end date cannot be earlier than its start date."},
                status=status.HTTP_400_BAD_REQUEST
            )

        sprint = Sprint.objects.create(
            name=name,
            goal=goal,
            start_date=start_date,
            end_date=end_date,
            created_by_id=request.user.id
        )

        return Response({
            "id": sprint.id,
            "name": sprint.name,
            "goal": sprint.goal,
            "start_date": sprint.start_date,
            "end_date": sprint.end_date,
            "status": sprint.status,
            "created_by_id": sprint.created_by_id,
            "issue_count": 0,
        }, status=status.HTTP_201_CREATED)


class SprintDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, sprint_id):
        sprint = Sprint.objects.filter(pk=sprint_id).first()

        if not sprint:
            return Response(
                {"detail": "Sprint not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        issue_ids = list(
            SprintIssue.objects.filter(sprint=sprint)
            .values_list("issue_id", flat=True)
        )

        if issue_ids:
            placeholders = ",".join(["%s"] * len(issue_ids))
            issues = get_issues(
                f"i.id IN ({placeholders})",
                issue_ids
            )
        else:
            issues = []

        board = {
            "To Do": [
                item for item in issues
                if item.get("status") == "Open"
            ],
            "In Progress": [
                item for item in issues
                if item.get("status") in {"In Progress", "Testing"}
            ],
            "Done": [
                item for item in issues
                if item.get("status") in {"Resolved", "Closed"}
            ],
        }

        return Response({
            "id": sprint.id,
            "name": sprint.name,
            "goal": sprint.goal,
            "start_date": sprint.start_date,
            "end_date": sprint.end_date,
            "status": sprint.status,
            "created_by_id": sprint.created_by_id,
            "issues": issues,
            "board": board,
        })

    def patch(self, request, sprint_id):
        if request.user.role not in MANAGER_ROLES:
            return forbidden(
                "Only an Admin or Project Manager can manage sprints."
            )

        sprint = Sprint.objects.filter(pk=sprint_id).first()

        if not sprint:
            return Response(
                {"detail": "Sprint not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        name = str(
            request.data.get("name", sprint.name)
        ).strip()

        goal = str(
            request.data.get("goal", sprint.goal)
        ).strip()

        start_date = parse_date(
            str(request.data.get("start_date", sprint.start_date))
        )

        end_date = parse_date(
            str(request.data.get("end_date", sprint.end_date))
        )

        sprint_status = request.data.get(
            "status",
            sprint.status
        )

        valid_statuses = {
            "Planned",
            "Active",
            "Completed"
        }

        if not name or len(name) > 120:
            return Response(
                {"detail": "Sprint name is required and must be 120 characters or fewer."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if (
            not start_date
            or not end_date
            or end_date < start_date
        ):
            return Response(
                {"detail": "Enter valid sprint dates. End date cannot precede start date."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if sprint_status not in valid_statuses:
            return Response(
                {"detail": "Invalid sprint status."},
                status=status.HTTP_400_BAD_REQUEST
            )

        sprint.name = name
        sprint.goal = goal
        sprint.start_date = start_date
        sprint.end_date = end_date
        sprint.status = sprint_status
        sprint.save()

        return Response({
            "id": sprint.id,
            "name": sprint.name,
            "goal": sprint.goal,
            "start_date": sprint.start_date,
            "end_date": sprint.end_date,
            "status": sprint.status,
        })

    def delete(self, request, sprint_id):
        if request.user.role not in MANAGER_ROLES:
            return forbidden(
                "Only an Admin or Project Manager can delete sprints."
            )

        sprint = Sprint.objects.filter(pk=sprint_id).first()

        if not sprint:
            return Response(
                {"detail": "Sprint not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        sprint.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)


class SprintIssuesView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, sprint_id):
        if request.user.role not in MANAGER_ROLES:
            return forbidden(
                "Only an Admin or Project Manager can add issues to a sprint."
            )

        sprint = Sprint.objects.filter(pk=sprint_id).first()

        if not sprint:
            return Response(
                {"detail": "Sprint not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        try:
            issue_id = int(request.data.get("issue_id"))
        except (TypeError, ValueError):
            return Response(
                {"detail": "Select a valid issue."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not issue_exists(issue_id):
            return Response(
                {"detail": "Issue not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        try:
            with transaction.atomic():
                if SprintIssue.objects.filter(
                    issue_id=issue_id
                ).exists():
                    return Response(
                        {"detail": "This issue is already assigned to a sprint."},
                        status=status.HTTP_409_CONFLICT
                    )

                SprintIssue.objects.create(
                    sprint=sprint,
                    issue_id=issue_id,
                    added_by_id=request.user.id
                )

                log_activity(
                    issue_id,
                    request.user.id,
                    "sprint",
                    f"Issue added to sprint {sprint.name}"
                )

        except IntegrityError:
            return Response(
                {"detail": "This issue is already assigned to a sprint."},
                status=status.HTTP_409_CONFLICT
            )

        return Response({
            "detail": "Issue assigned to sprint.",
            "sprint_id": sprint.id,
            "issue_id": issue_id,
        }, status=status.HTTP_201_CREATED)


class SprintIssueRemoveView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, sprint_id, issue_id):
        if request.user.role not in MANAGER_ROLES:
            return forbidden(
                "Only an Admin or Project Manager can remove issues from a sprint."
            )

        sprint_issue = SprintIssue.objects.filter(
            sprint_id=sprint_id,
            issue_id=issue_id
        ).select_related("sprint").first()

        if not sprint_issue:
            return Response(
                {"detail": "Sprint assignment not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        sprint_name = sprint_issue.sprint.name
        sprint_issue.delete()

        log_activity(
            issue_id,
            request.user.id,
            "sprint",
            f"Issue removed from sprint {sprint_name}"
        )

        return Response(status=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------
# GLOBAL ACTIVITY FEED
# --------------------------------------------------

class GlobalActivitiesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            limit = int(
                request.query_params.get("limit", 100)
            )
            limit = min(max(limit, 1), 500)
        except (TypeError, ValueError):
            limit = 100

        activities = IssueActivity.objects.all().order_by(
            "-created_at",
            "-id"
        )[:limit]

        issue_ids = list({
            item.issue_id
            for item in activities
        })

        issue_map = {}

        if issue_ids:
            placeholders = ",".join(
                ["%s"] * len(issue_ids)
            )

            rows = fetch_rows(
                f"""
                SELECT id, issue_key, title
                FROM issues
                WHERE id IN ({placeholders})
                """,
                issue_ids
            )

            issue_map = {
                row["id"]: row
                for row in rows
            }

        result = []

        for item in activities:
            issue = issue_map.get(
                item.issue_id,
                {}
            )

            result.append({
                "id": item.id,
                "issue_id": item.issue_id,
                "issue_key": issue.get("issue_key", ""),
                "issue_title": issue.get("title", ""),
                "actor_id": item.actor_id,
                "actor": user_name(item.actor_id),
                "action": item.action,
                "message": item.message,
                "from_value": item.from_value,
                "to_value": item.to_value,
                "created_at": item.created_at,
            })

        return Response(result)


# --------------------------------------------------
# REPORTS AND ANALYTICS
# --------------------------------------------------

class ReportsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        total = fetch_rows("""
            SELECT COUNT(*) AS total
            FROM issues
        """)[0]["total"]

        status_summary = fetch_rows("""
            SELECT ws.state_name AS status,
                   COUNT(i.id) AS count
            FROM workflow_states ws
            LEFT JOIN issues i ON i.status_id = ws.id
            GROUP BY ws.id, ws.state_name, ws.sequence_number
            ORDER BY ws.sequence_number
        """)

        severity_summary = fetch_rows("""
            SELECT severity, COUNT(*) AS count
            FROM issues
            GROUP BY severity
            ORDER BY severity
        """)

        priority_summary = fetch_rows("""
            SELECT priority, COUNT(*) AS count
            FROM issues
            GROUP BY priority
            ORDER BY priority
        """)

        project_summary = fetch_rows("""
            SELECT p.id AS project_id,
                   p.name AS project,
                   COUNT(i.id) AS issue_count
            FROM projects p
            LEFT JOIN issues i ON i.project_id = p.id
            GROUP BY p.id, p.name
            ORDER BY issue_count DESC, p.name
        """)

        resolved = fetch_rows("""
            SELECT COUNT(*) AS resolved
            FROM issues i
            JOIN workflow_states ws ON ws.id = i.status_id
            WHERE ws.state_name IN ('Resolved', 'Closed')
        """)[0]["resolved"]

        resolution_rate = (
            round((resolved / total) * 100, 2)
            if total else 0
        )

        return Response({
            "total_issues": total,
            "resolved_issues": resolved,
            "open_issues": total - resolved,
            "resolution_rate": resolution_rate,
            "status_summary": status_summary,
            "severity_summary": severity_summary,
            "priority_summary": priority_summary,
            "project_summary": project_summary,
        })
