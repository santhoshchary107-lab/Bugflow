from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="LegacyUser",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("created_date", models.DateField()),
                ("email", models.EmailField(max_length=255)),
                ("name", models.CharField(max_length=100)),
                ("password_hash", models.CharField(max_length=255)),
                ("role", models.CharField(choices=[("Developer", "Developer"), ("Tester", "Tester"), ("Admin", "Admin"), ("Project Manager", "Project Manager")], default="Tester", max_length=50)),
            ],
            options={"db_table": "users", "managed": False},
        ),
    ]
