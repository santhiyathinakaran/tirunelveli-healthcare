from django.conf import settings
from django.db import models
from django.utils import timezone


class Hospital(models.Model):
    name = models.CharField(max_length=200, unique=True)
    location = models.CharField(max_length=250)
    latitude = models.FloatField(default=8.7139)
    longitude = models.FloatField(default=77.7567)
    icu_count = models.PositiveIntegerField(default=10)
    normal_beds_count = models.PositiveIntegerField(default=50)
    ambulance_count = models.PositiveIntegerField(default=2)
    pharmacy_name = models.CharField(max_length=150, default="In-house Pharmacy")
    contact_number = models.CharField(max_length=20, default="108")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class Doctor(models.Model):
    STATUS_CHOICES = [
        ("Available", "Available"),
        ("Busy", "Busy"),
        ("In Surgery", "In Surgery"),
        ("On Leave", "On Leave"),
    ]
    GENDER_CHOICES = [("Male", "Male"), ("Female", "Female")]

    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name="doctors")
    name = models.CharField(max_length=150)
    department_name = models.CharField(max_length=100)
    qualification = models.CharField(max_length=150, default="MBBS, MD")
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default="Male")
    years_of_experience = models.PositiveIntegerField(default=5)
    doctor_number = models.CharField(max_length=15, default="9876543210")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Available")
    consultation_fee = models.DecimalField(max_digits=7, decimal_places=2, default=250.00)

    class Meta:
        ordering = ["department_name", "name"]

    def __str__(self):
        return f"{self.name} ({self.department_name}) - {self.hospital.name}"


class StaffProfile(models.Model):
    """One row per staff login. role decides which dashboard opens."""
    ROLE_CHOICES = [
        ("super_admin", "Super Admin"),
        ("hospital_admin", "Hospital Admin"),
        ("doctor", "Doctor"),
        ("nurse", "Nurse"),
        ("receptionist", "Receptionist"),
    ]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, null=True, blank=True, related_name="staff")
    doctor = models.OneToOneField(Doctor, on_delete=models.CASCADE, null=True, blank=True, related_name="login")
    display_name = models.CharField(max_length=150, blank=True)
    access_enabled = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user.username} [{self.role}]"


class Appointment(models.Model):
    MODE_CHOICES = [
        ("instant", "Instant Walk-in"),
        ("prebook", "Advance Pre-Book"),
        ("virtual", "Virtual Telehealth"),
        ("inpatient", "Inpatient Admission"),
    ]
    STATUS_CHOICES = [
        ("Booked", "Booked"),
        ("Waiting", "Waiting"),
        ("In Consultation", "In Consultation"),
        ("Completed", "Completed"),
        ("Cancelled", "Cancelled"),
    ]
    token_id = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, null=True, blank=True, related_name="appointments")
    doctor = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True, blank=True, related_name="appointments")
    department = models.CharField(max_length=100, blank=True, default="")
    patient_name = models.CharField(max_length=150)
    patient_age = models.PositiveIntegerField(default=25)
    patient_phone = models.CharField(max_length=15, default="9876543210")
    mode = models.CharField(max_length=20, choices=MODE_CHOICES, default="instant")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Booked")
    appointment_date = models.DateField(default=timezone.localdate)
    slot_time = models.CharField(max_length=50, default="10:00 AM - 11:00 AM")
    is_fee_paid = models.BooleanField(default=False)
    video_room_id = models.CharField(max_length=100, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["appointment_date", "slot_time", "id"]

    def __str__(self):
        return f"{self.token_id} - {self.patient_name}"
