from django.db import migrations, models
import django.db.models.deletion


def seed_full_workflow(apps, schema_editor):
    """Add Testing/Closed while retaining the original workflow state rows."""
    connection = schema_editor.connection
    if "workflow_states" not in connection.introspection.table_names():
        return
    with connection.cursor() as cursor:
        # Temporarily shift ordering values to avoid collisions on installations
        # that enforce a unique sequence_number constraint.
        cursor.execute("UPDATE workflow_states SET sequence_number = sequence_number + 100")
        cursor.execute("SELECT state_name FROM workflow_states")
        existing = {row[0] for row in cursor.fetchall()}
        desired = [("Open", 1), ("In Progress", 2), ("Testing", 3), ("Resolved", 4), ("Closed", 5)]
        for state_name, sequence in desired:
            if state_name in existing:
                cursor.execute(
                    "UPDATE workflow_states SET sequence_number = %s WHERE state_name = %s",
                    [sequence, state_name],
                )
            else:
                cursor.execute(
                    "INSERT INTO workflow_states (state_name, sequence_number) VALUES (%s, %s)",
                    [state_name, sequence],
                )


def keep_workflow(apps, schema_editor):
    # Workflow states are application reference data; keep the added states on rollback.
    pass


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="IssueMetadata",
            fields=[
                ("issue_id", models.BigIntegerField(primary_key=True, serialize=False)),
                ("business_impact", models.TextField(blank=True, default="")),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "issue_metadata", "ordering": ["issue_id"]},
        ),
        migrations.CreateModel(
            name="IssueComment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("issue_id", models.BigIntegerField(db_index=True)),
                ("author_id", models.BigIntegerField(db_index=True)),
                ("body", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "issue_comments", "ordering": ["created_at", "id"]},
        ),
        migrations.CreateModel(
            name="IssueAttachment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("issue_id", models.BigIntegerField(db_index=True)),
                ("uploaded_by_id", models.BigIntegerField(db_index=True)),
                ("file", models.FileField(upload_to="issue_attachments/%Y/%m")),
                ("original_name", models.CharField(max_length=255)),
                ("content_type", models.CharField(blank=True, default="", max_length=120)),
                ("file_size", models.PositiveBigIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"db_table": "issue_attachments", "ordering": ["-created_at", "-id"]},
        ),
        migrations.CreateModel(
            name="IssueActivity",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("issue_id", models.BigIntegerField(db_index=True)),
                ("actor_id", models.BigIntegerField(blank=True, db_index=True, null=True)),
                ("action", models.CharField(max_length=60)),
                ("from_value", models.TextField(blank=True, default="")),
                ("to_value", models.TextField(blank=True, default="")),
                ("message", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"db_table": "issue_activities", "ordering": ["-created_at", "-id"]},
        ),
        migrations.CreateModel(
            name="Sprint",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("goal", models.TextField(blank=True, default="")),
                ("start_date", models.DateField()),
                ("end_date", models.DateField()),
                ("status", models.CharField(choices=[("Planned", "Planned"), ("Active", "Active"), ("Completed", "Completed")], default="Planned", max_length=20)),
                ("created_by_id", models.BigIntegerField(db_index=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "sprints", "ordering": ["-start_date", "-id"]},
        ),
        migrations.CreateModel(
            name="SprintIssue",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("issue_id", models.BigIntegerField(db_index=True)),
                ("added_by_id", models.BigIntegerField(db_index=True)),
                ("added_at", models.DateTimeField(auto_now_add=True)),
                ("sprint", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="sprint_issues", to="accounts.sprint")),
            ],
            options={"db_table": "sprint_issues", "ordering": ["added_at", "id"]},
        ),
        migrations.AddConstraint(
            model_name="sprintissue",
            constraint=models.UniqueConstraint(fields=("issue_id",), name="uniq_issue_single_sprint"),
        ),
        migrations.AddIndex(
            model_name="issuecomment",
            index=models.Index(fields=["issue_id", "created_at"], name="issue_comment_time_idx"),
        ),
        migrations.RunPython(seed_full_workflow, keep_workflow),
    ]
