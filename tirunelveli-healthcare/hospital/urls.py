from django.urls import path

from . import views

urlpatterns = [
    # Pages
    path("", views.home, name="home"),
    path("voice-test/", views.voice_test, name="voice_test"),
    path("token/", views.token_page, name="token_lookup"),
    path("token/<str:token_id>/", views.token_page, name="token"),
    path("staff/login/", views.staff_login, name="staff_login"),
    path("staff/logout/", views.staff_logout, name="staff_logout"),
    path("staff/", views.staff_portal, name="staff_portal"),
    # Patient APIs
    path("api/hospital-list/", views.api_hospital_list, name="api_hospital_list"),
    path("api/hospitals/", views.api_hospitals, name="api_hospitals"),
    path("api/book/", views.api_book, name="api_book"),
    path("api/token/<str:token_id>/", views.api_token_status, name="api_token_status"),
    path("api/token/<str:token_id>/cancel/", views.api_token_cancel, name="api_token_cancel"),
    path("api/chat/", views.api_chat, name="api_chat"),
    path("api/sos/", views.api_sos, name="api_sos"),
    path("api/sos/<int:pk>/", views.api_sos_status, name="api_sos_status"),
    path("api/sos/<int:pk>/cancel/", views.api_sos_cancel, name="api_sos_cancel"),
    # Staff APIs (login + role required)
    path("api/staff/queue/", views.api_staff_queue, name="api_staff_queue"),
    path("api/staff/appointments/<int:pk>/status/", views.api_staff_appointment_status, name="api_staff_appointment_status"),
    path("api/staff/beds/", views.api_staff_beds, name="api_staff_beds"),
    path("api/staff/doctors/", views.api_staff_doctors, name="api_staff_doctors"),
    path("api/staff/doctors/<int:pk>/status/", views.api_staff_doctor_status, name="api_staff_doctor_status"),
    path("api/staff/sos/", views.api_staff_sos, name="api_staff_sos"),
    path("api/staff/sos/<int:pk>/dispatch/", views.api_staff_sos_dispatch, name="api_staff_sos_dispatch"),
    path("api/staff/sos/<int:pk>/complete/", views.api_staff_sos_complete, name="api_staff_sos_complete"),
]
