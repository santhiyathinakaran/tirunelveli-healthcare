import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class Hospital(models.Model):
    name = models.CharField(max_length=200, unique=True)
    location = models.CharField(max_length=250)
    latitude = models.FloatField(default=8.7139)
    longitude = models.FloatField(default=77.7567)
    icu_count = models.PositiveIntegerField(default=10, help_text="ICU beds currently available")
    normal_beds_count = models.PositiveIntegerField(default=50, help_text="General beds currently available")
    ambulance_count = models.PositiveIntegerField(default=2, help_text="Ambulances currently available")
    pharmacy_name = models.CharField(max_length=150, default="In-house Pharmacy")
    contact_number = models.CharField(max_length=20, default="108")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Doctor(models.Model):
    STATUS_CHOICES = [
        ("Available", "Available"),
        ("In Surgery", "In Surgery"),
        ("On Leave", "On Leave"),
    ]
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name="doctors")
    name = models.CharField(max_length=150)
    department_name = models.CharField(max_length=100)
    qualification = models.CharField(max_length=150, blank=True)
    years_of_experience = models.PositiveIntegerField(default=5)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Available")
    consultation_fee = models.DecimalField(max_digits=7, decimal_places=2, default=250.00)

    class Meta:
        ordering = ["department_name", "name"]
        unique_together = [("hospital", "name")]

    def __str__(self):
        return f"{self.name} ({self.department_name}) - {self.hospital.name}"


class Appointment(models.Model):
    MODE_CHOICES = [
        ("instant", "Instant Walk-in"),
        ("prebook", "Advance Pre-Book"),
        ("virtual", "Virtual Telehealth"),
    ]
    STATUS_CHOICES = [
        ("waiting", "Waiting"),
        ("in_consultation", "In Consultation"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]
    ACTIVE_STATUSES = ("waiting", "in_consultation")

    token_id = models.CharField(max_length=20, unique=True)
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name="appointments")
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="appointments")
    patient_name = models.CharField(max_length=150)
    patient_age = models.PositiveIntegerField()
    patient_phone = models.CharField(max_length=15)
    mode = models.CharField(max_length=20, choices=MODE_CHOICES, default="instant")
    appointment_date = models.DateField(default=timezone.localdate)
    slot_time = models.CharField(max_length=30, default="Walk-in")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="waiting")
    fee_amount = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    is_fee_paid = models.BooleanField(default=False)
    video_room_id = models.CharField(max_length=100, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["hospital", "appointment_date", "status"])]

    def __str__(self):
        return f"{self.token_id} - {self.patient_name}"


class StaffProfile(models.Model):
    ROLE_CHOICES = [
        ("admin", "Admin"),
        ("doctor", "Doctor"),
        ("nurse", "Nurse"),
        ("receptionist", "Receptionist"),
    ]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_profile")
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name="staff")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    doctor = models.ForeignKey(
        Doctor, on_delete=models.SET_NULL, null=True, blank=True,
        help_text="For doctor accounts: the doctor record this user represents",
    )

    def __str__(self):
        return f"{self.user.username} ({self.role}) - {self.hospital.name}"


def new_cancel_token():
    return uuid.uuid4().hex


class AmbulanceRequest(models.Model):
    STATUS_CHOICES = [
        ("requested", "Requested"),
        ("dispatched", "Dispatched"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]
    PROBLEM_CHOICES = [
        ("chest_pain", "Chest pain / heart attack"),
        ("accident", "Road accident / bleeding"),
        ("stroke", "Stroke"),
        ("breath", "Severe breathlessness"),
        ("other", "Other emergency"),
    ]
    hospital = models.ForeignKey(Hospital, on_delete=models.SET_NULL, null=True, related_name="ambulance_requests")
    patient_name = models.CharField(max_length=150, blank=True)
    patient_phone = models.CharField(max_length=15, blank=True)
    problem = models.CharField(max_length=20, choices=PROBLEM_CHOICES, default="other")
    latitude = models.FloatField()
    longitude = models.FloatField()
    distance_km = models.FloatField(default=0)
    eta_minutes = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="requested")
    vehicle_number = models.CharField(max_length=20, blank=True)
    cancel_key = models.CharField(max_length=40, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"SOS #{self.pk} -> {self.hospital} ({self.status})"
