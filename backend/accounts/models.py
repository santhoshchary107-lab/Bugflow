from django.db import models


ROLE_CHOICES = (
    ("Developer", "Developer"),
    ("Tester", "Tester"),
    ("Admin", "Admin"),
    ("Project Manager", "Project Manager"),
)


class LegacyUser(models.Model):
    """JWT identity mapped to BugFlow's pre-existing PostgreSQL users table."""

    id = models.BigAutoField(primary_key=True)
    created_date = models.DateField()
    email = models.EmailField(max_length=255)
    name = models.CharField(max_length=100)
    password_hash = models.CharField(max_length=255)
    role = models.CharField(max_length=50, choices=ROLE_CHOICES, default="Tester")

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False

    @property
    def is_active(self):
        return True

    def get_username(self):
        return self.email

    class Meta:
        managed = False
        db_table = "users"
        app_label = "accounts"


class IssueMetadata(models.Model):
    """Milestone 2 metadata that is kept outside the legacy issues table."""

    issue_id = models.BigIntegerField(primary_key=True)
    business_impact = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "issue_metadata"
        ordering = ["issue_id"]


class IssueComment(models.Model):
    issue_id = models.BigIntegerField(db_index=True)
    author_id = models.BigIntegerField(db_index=True)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "issue_comments"
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["issue_id", "created_at"], name="issue_comment_time_idx")]


class IssueAttachment(models.Model):
    issue_id = models.BigIntegerField(db_index=True)
    uploaded_by_id = models.BigIntegerField(db_index=True)
    file = models.FileField(upload_to="issue_attachments/%Y/%m")
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True, default="")
    file_size = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "issue_attachments"
        ordering = ["-created_at", "-id"]


class IssueActivity(models.Model):
    issue_id = models.BigIntegerField(db_index=True)
    actor_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    action = models.CharField(max_length=60)
    from_value = models.TextField(blank=True, default="")
    to_value = models.TextField(blank=True, default="")
    message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "issue_activities"
        ordering = ["-created_at", "-id"]


class Sprint(models.Model):
    STATUS_CHOICES = (("Planned", "Planned"), ("Active", "Active"), ("Completed", "Completed"))

    name = models.CharField(max_length=120)
    goal = models.TextField(blank=True, default="")
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Planned")
    created_by_id = models.BigIntegerField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sprints"
        ordering = ["-start_date", "-id"]

    def __str__(self):
        return self.name


class SprintIssue(models.Model):
    sprint = models.ForeignKey(Sprint, on_delete=models.CASCADE, related_name="sprint_issues")
    issue_id = models.BigIntegerField(db_index=True)
    added_by_id = models.BigIntegerField(db_index=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sprint_issues"
        constraints = [
            models.UniqueConstraint(fields=["issue_id"], name="uniq_issue_single_sprint"),
        ]
        ordering = ["added_at", "id"]
