from django.contrib import admin

from .models import AmbulanceRequest, Appointment, Doctor, Hospital, StaffProfile


@admin.register(Hospital)
class HospitalAdmin(admin.ModelAdmin):
    list_display = ("name", "location", "icu_count", "normal_beds_count", "ambulance_count")
    search_fields = ("name", "location")


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ("name", "department_name", "hospital", "status", "consultation_fee")
    list_filter = ("department_name", "status")
    search_fields = ("name", "hospital__name")


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("token_id", "patient_name", "doctor", "mode", "appointment_date", "status", "is_fee_paid")
    list_filter = ("status", "mode", "appointment_date")
    search_fields = ("token_id", "patient_name", "patient_phone")


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "hospital", "doctor")
    list_filter = ("role",)


@admin.register(AmbulanceRequest)
class AmbulanceRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "hospital", "status", "distance_km", "created_at")
    list_filter = ("status",)
