import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name="Hospital",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=200, unique=True)),
                ("location", models.CharField(max_length=250)),
                ("latitude", models.FloatField(default=8.7139)),
                ("longitude", models.FloatField(default=77.7567)),
                ("icu_count", models.PositiveIntegerField(default=10)),
                ("normal_beds_count", models.PositiveIntegerField(default=50)),
                ("ambulance_count", models.PositiveIntegerField(default=2)),
                ("pharmacy_name", models.CharField(default="In-house Pharmacy", max_length=150)),
                ("contact_number", models.CharField(default="108", max_length=20)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
            ],
            options={"ordering": ["id"]},
        ),
        migrations.CreateModel(
            name="Doctor",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150)),
                ("department_name", models.CharField(max_length=100)),
                ("qualification", models.CharField(default="MBBS, MD", max_length=150)),
                ("gender", models.CharField(choices=[("Male", "Male"), ("Female", "Female")], default="Male", max_length=10)),
                ("years_of_experience", models.PositiveIntegerField(default=5)),
                ("doctor_number", models.CharField(default="9876543210", max_length=15)),
                ("status", models.CharField(choices=[("Available", "Available"), ("Busy", "Busy"), ("In Surgery", "In Surgery"), ("On Leave", "On Leave")], default="Available", max_length=20)),
                ("consultation_fee", models.DecimalField(decimal_places=2, default=250.0, max_digits=7)),
                ("hospital", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="doctors", to="hospital.hospital")),
            ],
            options={"ordering": ["department_name", "name"]},
        ),
        migrations.CreateModel(
            name="StaffProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("super_admin", "Super Admin"), ("hospital_admin", "Hospital Admin"), ("doctor", "Doctor"), ("nurse", "Nurse"), ("receptionist", "Receptionist")], max_length=20)),
                ("display_name", models.CharField(blank=True, max_length=150)),
                ("access_enabled", models.BooleanField(default=True)),
                ("doctor", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="login", to="hospital.doctor")),
                ("hospital", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="staff", to="hospital.hospital")),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="staff", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="Appointment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("token_id", models.CharField(blank=True, db_index=True, max_length=50, null=True)),
                ("department", models.CharField(blank=True, default="", max_length=100)),
                ("patient_name", models.CharField(max_length=150)),
                ("patient_age", models.PositiveIntegerField(default=25)),
                ("patient_phone", models.CharField(default="9876543210", max_length=15)),
                ("mode", models.CharField(choices=[("instant", "Instant Walk-in"), ("prebook", "Advance Pre-Book"), ("virtual", "Virtual Telehealth"), ("inpatient", "Inpatient Admission")], default="instant", max_length=20)),
                ("status", models.CharField(choices=[("Booked", "Booked"), ("Waiting", "Waiting"), ("In Consultation", "In Consultation"), ("Completed", "Completed"), ("Cancelled", "Cancelled")], default="Booked", max_length=20)),
                ("appointment_date", models.DateField(default=django.utils.timezone.localdate)),
                ("slot_time", models.CharField(default="10:00 AM - 11:00 AM", max_length=50)),
                ("is_fee_paid", models.BooleanField(default=False)),
                ("video_room_id", models.CharField(blank=True, max_length=100, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("doctor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="appointments", to="hospital.doctor")),
                ("hospital", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="appointments", to="hospital.hospital")),
            ],
            options={"ordering": ["appointment_date", "slot_time", "id"]},
        ),
    ]
