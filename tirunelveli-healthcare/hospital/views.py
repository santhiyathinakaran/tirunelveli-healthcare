import json
import uuid
from datetime import date, timedelta
from functools import wraps

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie

from .models import Appointment, Doctor, Hospital, StaffProfile
from .services import SLOTS, create_doctor_with_login, hospital_code, populate_hospital

ROLE_HOME = {
    "super_admin": "/super-admin/",
    "hospital_admin": "/hospital-admin/",
    "doctor": "/doctor/",
    "nurse": "/nurse/",
    "receptionist": "/reception/",
}
ROLE_TEMPLATE = {
    "super_admin": "super_admin_dashboard.html",
    "hospital_admin": "hospital_admin_dashboard.html",
    "doctor": "doctor_dashboard.html",
    "nurse": "nurse_dashboard.html",
    "receptionist": "reception_dashboard.html",
}
OPEN = ("Booked", "Waiting", "In Consultation")


# ---------------------------------------------------------------- helpers
def body(request):
    try:
        return json.loads(request.body.decode("utf-8") or "{}")
    except Exception:
        return {}


def err(msg, status=400):
    return JsonResponse({"status": "error", "message": msg}, status=status)


def profile_of(request):
    if not request.user.is_authenticated:
        return None
    try:
        p = request.user.staff
    except StaffProfile.DoesNotExist:
        return None
    return p if p.access_enabled else None


def api_role(*roles):
    """API decorator: must be logged in with one of the roles."""
    def deco(fn):
        @wraps(fn)
        def inner(request, *a, **kw):
            p = profile_of(request)
            if not p:
                return err("Login required", 401)
            if p.role not in roles:
                return err("This role cannot do that", 403)
            request.profile = p
            return fn(request, *a, **kw)
        return inner
    return deco


def page_role(role):
    def deco(fn):
        @wraps(fn)
        def inner(request, *a, **kw):
            p = profile_of(request)
            if not p:
                return redirect("/staff-login.html")
            if p.role != role:
                return redirect(ROLE_HOME[p.role])
            request.profile = p
            return fn(request, *a, **kw)
        return inner
    return deco


def appt_dict(a):
    return {
        "id": a.id, "token": a.token_id, "patient": a.patient_name, "age": a.patient_age, "phone": a.patient_phone,
        "doctor": a.doctor.name if a.doctor else "-", "doctor_id": a.doctor_id, "department": a.department,
        "slot": a.slot_time, "date": a.appointment_date.isoformat(), "mode": a.mode, "status": a.status,
        "hospital": a.hospital.name if a.hospital else "-",
    }


def doctor_dict(d):
    login_p = getattr(d, "login", None)
    return {
        "id": d.id, "name": d.name, "department": d.department_name, "qualification": d.qualification,
        "experience": d.years_of_experience, "gender": d.gender, "phone": d.doctor_number, "fee": float(d.consultation_fee),
        "status": d.status,
        "username": login_p.user.username if login_p else None,
        "access": bool(login_p and login_p.access_enabled),
    }


def last_days(n=7):
    today = timezone.localdate()
    return [today - timedelta(days=i) for i in range(n - 1, -1, -1)]


def trend(qs, days):
    counts = {r["appointment_date"]: r["c"] for r in
              qs.filter(appointment_date__in=days).values("appointment_date").annotate(c=Count("id"))}
    return {"labels": [d.strftime("%d %b") for d in days], "values": [counts.get(d, 0) for d in days]}


def status_breakdown(qs):
    m = {r["status"]: r["c"] for r in qs.values("status").annotate(c=Count("id"))}
    return {"labels": [s for s, _ in Appointment.STATUS_CHOICES], "values": [m.get(s, 0) for s, _ in Appointment.STATUS_CHOICES]}


# ---------------------------------------------------------------- pages
@ensure_csrf_cookie
def staff_login_page(request):
    p = profile_of(request)
    if p:
        return redirect(ROLE_HOME[p.role])
    return render(request, "staff-login.html")


@page_role("doctor")
def doctor_page(request):
    return render(request, ROLE_TEMPLATE["doctor"], {"p": request.profile})


@page_role("nurse")
def nurse_page(request):
    return render(request, ROLE_TEMPLATE["nurse"], {"p": request.profile})


@page_role("receptionist")
def reception_page(request):
    return render(request, ROLE_TEMPLATE["receptionist"], {"p": request.profile})


@page_role("hospital_admin")
def hospital_admin_page(request):
    return render(request, ROLE_TEMPLATE["hospital_admin"], {"p": request.profile})


@page_role("super_admin")
def super_admin_page(request):
    return render(request, ROLE_TEMPLATE["super_admin"], {"p": request.profile})


# ---------------------------------------------------------------- auth
@csrf_exempt
def api_login(request):
    if request.method != "POST":
        return err("POST only", 405)
    d = body(request)
    user = authenticate(request, username=(d.get("username") or "").strip(), password=d.get("password") or "")
    if not user:
        return err("Wrong username or password", 401)
    try:
        prof = user.staff
    except StaffProfile.DoesNotExist:
        return err("This account is not a staff account", 403)
    if not prof.access_enabled:
        return err("Your access has been disabled by the hospital admin", 403)
    login(request, user)
    return JsonResponse({"status": "success", "role": prof.role, "redirect": ROLE_HOME[prof.role], "name": prof.display_name})


def api_logout(request):
    logout(request)
    return redirect("/staff-login.html")


def api_me(request):
    p = profile_of(request)
    if not p:
        return err("Login required", 401)
    return JsonResponse({"status": "success", "role": p.role, "name": p.display_name,
                         "hospital": p.hospital.name if p.hospital else "All hospitals"})


# ---------------------------------------------------------------- public: grid + booking
def api_grid(request):
    out = []
    today = timezone.localdate()
    waiting = {r["hospital_id"]: r["c"] for r in Appointment.objects.filter(
        appointment_date=today, status__in=OPEN).values("hospital_id").annotate(c=Count("id"))}
    for h in Hospital.objects.prefetch_related("doctors"):
        out.append({
            "id": h.id, "name": h.name, "location": h.location, "latitude": h.latitude, "longitude": h.longitude,
            "icu_count": h.icu_count, "normal_beds_count": h.normal_beds_count, "ambulance_count": h.ambulance_count,
            "pharmacy_name": h.pharmacy_name, "contact_number": h.contact_number,
            "today_open_patients": waiting.get(h.id, 0),
            "doctors": [{"id": d.id, "name": d.name, "department": d.department_name, "qualification": d.qualification,
                         "experience": d.years_of_experience, "gender": d.gender, "phone": d.doctor_number,
                         "fee": float(d.consultation_fee), "status": d.status} for d in h.doctors.all()],
        })
    return JsonResponse({"status": "success", "hospitals": out})


@csrf_exempt
def api_book(request):
    """Online booking from the public site. Max 5 patients per doctor per slot."""
    if request.method != "POST":
        return err("POST only", 405)
    d = body(request)
    try:
        doctor = Doctor.objects.select_related("hospital").get(pk=d.get("doctor_id"))
    except (Doctor.DoesNotExist, ValueError, TypeError):
        return err("Doctor not found")
    name = (d.get("patient_name") or "").strip()
    phone = (d.get("patient_phone") or "").strip()
    if not name or not phone:
        return err("Patient name and phone are required")
    mode = d.get("mode", "instant")
    date_str = d.get("date") or timezone.localdate().isoformat()
    slot = d.get("slot") or SLOTS[1]
    try:
        day = date.fromisoformat(date_str[:10])
    except ValueError:
        return err("Bad date")
    if doctor.status == "On Leave":
        return err("Doctor is on leave")
    with transaction.atomic():
        if Appointment.objects.filter(patient_phone=phone, appointment_date=day, slot_time=slot).exclude(status="Cancelled").exists():
            return err("This phone number already has a booking for that date and slot")
        taken = Appointment.objects.filter(doctor=doctor, appointment_date=day, slot_time=slot).exclude(status="Cancelled").count()
        if taken >= 5:
            return err("Slot is full (5/5). Please choose another time")
        token = d.get("token_id") or (("PB-" if mode == "prebook" else "TK-") + uuid.uuid4().hex[:5].upper())
        a = Appointment.objects.create(
            token_id=token, hospital=doctor.hospital, doctor=doctor, department=doctor.department_name,
            patient_name=name, patient_age=int(d.get("patient_age") or 25), patient_phone=phone, mode=mode,
            appointment_date=day, slot_time=slot, is_fee_paid=bool(d.get("paid")),
            video_room_id="telehealth-" + uuid.uuid4().hex[:8] if mode == "virtual" else None)
    return JsonResponse({"status": "success", "token_id": a.token_id, "slot_count": taken + 1})


@csrf_exempt
def api_cancel(request):
    """Public: cancel a booking by token or phone number."""
    if request.method != "POST":
        return err("POST only", 405)
    val = (body(request).get("value") or "").strip()
    if not val:
        return err("Enter token or phone number")
    qs = Appointment.objects.filter(Q(token_id__iexact=val) | Q(patient_phone=val)).exclude(status__in=("Cancelled", "Completed"))
    tokens = list(qs.values_list("token_id", flat=True))
    qs.update(status="Cancelled")
    return JsonResponse({"status": "success", "cancelled": len(tokens), "tokens": tokens})


# ---------------------------------------------------------------- doctor
@api_role("doctor")
def api_doctor_dashboard(request):
    p = request.profile
    doc = p.doctor
    today = timezone.localdate()
    qs = Appointment.objects.filter(doctor=doc, appointment_date=today).exclude(status="Cancelled").select_related("doctor", "hospital")
    by_slot = {s: [] for s in SLOTS}
    for a in qs:
        by_slot.setdefault(a.slot_time, []).append(appt_dict(a))
    week = trend(Appointment.objects.filter(doctor=doc).exclude(status="Cancelled"), last_days(7))
    return JsonResponse({
        "status": "success",
        "doctor": doctor_dict(doc), "hospital": p.hospital.name, "today": today.isoformat(),
        "totals": {"today": qs.count(), "waiting": qs.filter(status__in=("Booked", "Waiting")).count(),
                   "in_consultation": qs.filter(status="In Consultation").count(),
                   "completed": qs.filter(status="Completed").count()},
        "slots": [{"slot": s, "count": len(v), "patients": v} for s, v in by_slot.items()],
        "week": week,
    })


@csrf_exempt
@api_role("doctor")
def api_doctor_action(request):
    d = body(request)
    new = d.get("status")
    if new not in ("In Consultation", "Completed", "Waiting"):
        return err("Bad status")
    try:
        a = Appointment.objects.get(pk=d.get("id"), doctor=request.profile.doctor)
    except Appointment.DoesNotExist:
        return err("Appointment not found", 404)
    a.status = new
    a.save(update_fields=["status"])
    doc = request.profile.doctor
    doc.status = "Busy" if new == "In Consultation" else ("Available" if doc.status == "Busy" else doc.status)
    doc.save(update_fields=["status"])
    return JsonResponse({"status": "success"})


# ---------------------------------------------------------------- nurse
@api_role("nurse")
def api_nurse_dashboard(request):
    h = request.profile.hospital
    today = timezone.localdate()
    counts = {r["doctor_id"]: r for r in Appointment.objects.filter(hospital=h, appointment_date=today).exclude(status="Cancelled")
              .values("doctor_id").annotate(total=Count("id"), open=Count("id", filter=Q(status__in=OPEN)))}
    docs = []
    for d in h.doctors.select_related("login"):
        c = counts.get(d.id, {})
        row = doctor_dict(d)
        row.update({"today_total": c.get("total", 0), "today_open": c.get("open", 0)})
        docs.append(row)
    return JsonResponse({"status": "success", "hospital": h.name, "doctors": docs,
                         "summary": {"available": sum(1 for x in docs if x["status"] == "Available"),
                                     "busy": sum(1 for x in docs if x["status"] in ("Busy", "In Surgery")),
                                     "leave": sum(1 for x in docs if x["status"] == "On Leave")}})


@csrf_exempt
@api_role("nurse", "hospital_admin")
def api_nurse_set_status(request):
    d = body(request)
    if d.get("status") not in dict(Doctor.STATUS_CHOICES):
        return err("Bad status")
    try:
        doc = Doctor.objects.get(pk=d.get("doctor_id"), hospital=request.profile.hospital)
    except Doctor.DoesNotExist:
        return err("Doctor not found", 404)
    doc.status = d["status"]
    doc.save(update_fields=["status"])
    return JsonResponse({"status": "success"})


# ---------------------------------------------------------------- receptionist
@api_role("receptionist")
def api_reception_dashboard(request):
    h = request.profile.hospital
    today = timezone.localdate()
    qs = Appointment.objects.filter(hospital=h, appointment_date=today).select_related("doctor", "hospital")
    live = qs.exclude(status="Cancelled")
    return JsonResponse({
        "status": "success", "hospital": h.name,
        "totals": {"booked_today": live.count(), "waiting": live.filter(status="Waiting").count(),
                   "yet_to_arrive": live.filter(status="Booked").count(),
                   "in_consultation": live.filter(status="In Consultation").count(),
                   "completed": live.filter(status="Completed").count(), "cancelled": qs.filter(status="Cancelled").count()},
        "appointments": [appt_dict(a) for a in qs.order_by("slot_time", "id")],
        "doctors": [{"id": d.id, "name": d.name, "department": d.department_name, "status": d.status} for d in h.doctors.all()],
    })


@csrf_exempt
@api_role("receptionist", "hospital_admin")
def api_reception_set_status(request):
    d = body(request)
    if d.get("status") not in ("Waiting", "Cancelled", "Booked"):
        return err("Bad status")
    try:
        a = Appointment.objects.get(pk=d.get("id"), hospital=request.profile.hospital)
    except Appointment.DoesNotExist:
        return err("Appointment not found", 404)
    a.status = d["status"]
    a.save(update_fields=["status"])
    return JsonResponse({"status": "success"})


@csrf_exempt
@api_role("receptionist")
def api_reception_walkin(request):
    d = body(request)
    try:
        doc = Doctor.objects.get(pk=d.get("doctor_id"), hospital=request.profile.hospital)
    except Doctor.DoesNotExist:
        return err("Choose a doctor")
    name = (d.get("patient_name") or "").strip()
    if not name:
        return err("Patient name required")
    a = Appointment.objects.create(
        token_id="WK-" + uuid.uuid4().hex[:5].upper(), hospital=doc.hospital, doctor=doc, department=doc.department_name,
        patient_name=name, patient_age=int(d.get("patient_age") or 25), patient_phone=(d.get("patient_phone") or "0000000000"),
        mode="instant", status="Waiting", appointment_date=timezone.localdate(), slot_time=d.get("slot") or SLOTS[1], is_fee_paid=True)
    return JsonResponse({"status": "success", "token": a.token_id})


# ---------------------------------------------------------------- hospital admin
def hospital_stats(h):
    qs = Appointment.objects.filter(hospital=h)
    live = qs.exclude(status="Cancelled")
    today = timezone.localdate()
    days = last_days(7)
    dept = {r["department"]: r["c"] for r in live.values("department").annotate(c=Count("id"))}
    docload = list(live.filter(doctor__isnull=False).values("doctor__name").annotate(c=Count("id")).order_by("-c")[:8])
    return {
        "totals": {"patients_total": live.count(), "patients_today": live.filter(appointment_date=today).count(),
                   "doctors": h.doctors.count(), "icu": h.icu_count, "beds": h.normal_beds_count, "ambulances": h.ambulance_count},
        "trend": trend(live, days), "status": status_breakdown(qs),
        "departments": {"labels": list(dept.keys()), "values": list(dept.values())},
        "doctor_load": {"labels": [r["doctor__name"] for r in docload], "values": [r["c"] for r in docload]},
    }


@api_role("hospital_admin")
def api_hosp_admin_dashboard(request):
    h = request.profile.hospital
    stats = hospital_stats(h)
    patients = Appointment.objects.filter(hospital=h).select_related("doctor", "hospital").order_by("-appointment_date", "-id")[:200]
    return JsonResponse({
        "status": "success",
        "hospital": {"id": h.id, "name": h.name, "location": h.location, "lat": h.latitude, "lng": h.longitude,
                     "icu": h.icu_count, "beds": h.normal_beds_count, "ambulances": h.ambulance_count,
                     "pharmacy": h.pharmacy_name, "phone": h.contact_number},
        "stats": stats, "doctors": [doctor_dict(d) for d in h.doctors.select_related("login__user")],
        "patients": [appt_dict(a) for a in patients],
        "staff": [{"role": s.role, "username": s.user.username, "name": s.display_name, "access": s.access_enabled}
                  for s in h.staff.exclude(role="doctor").select_related("user")],
    })


@csrf_exempt
@api_role("hospital_admin")
def api_hosp_admin_update(request):
    d = body(request)
    h = request.profile.hospital
    for field, key in (("icu_count", "icu"), ("normal_beds_count", "beds"), ("ambulance_count", "ambulances")):
        if d.get(key) not in (None, ""):
            setattr(h, field, max(0, int(d[key])))
    if d.get("phone"):
        h.contact_number = d["phone"]
    h.save()
    return JsonResponse({"status": "success"})


@csrf_exempt
@api_role("hospital_admin")
def api_hosp_admin_add_doctor(request):
    d = body(request)
    h = request.profile.hospital
    name = (d.get("name") or "").strip()
    dept = (d.get("department") or "").strip()
    if not name or not dept:
        return err("Name and department are required")
    if not name.lower().startswith("dr"):
        name = "Dr. " + name
    doc, u, pw = create_doctor_with_login(h, name, dept, d.get("qualification") or "MBBS", int(d.get("experience") or 3),
                                          d.get("gender") or "Male", d.get("phone") or "9876543210", d.get("fee") or 250)
    custom_user = (d.get("username") or "").strip()
    custom_pw = d.get("password") or ""
    if custom_user:
        if User.objects.filter(username=custom_user).exists():
            doc.delete()
            return err("That username is already taken")
        usr = doc.login.user
        usr.username = custom_user
        if custom_pw:
            usr.set_password(custom_pw)
        usr.save()
        u, pw = custom_user, (custom_pw or pw)
    return JsonResponse({"status": "success", "username": u, "password": pw, "doctor": doctor_dict(Doctor.objects.get(pk=doc.pk))})


@csrf_exempt
@api_role("hospital_admin")
def api_hosp_admin_delete_doctor(request):
    d = body(request)
    try:
        doc = Doctor.objects.get(pk=d.get("doctor_id"), hospital=request.profile.hospital)
    except Doctor.DoesNotExist:
        return err("Doctor not found", 404)
    if doc.hospital.doctors.filter(department_name=doc.department_name).count() <= 2:
        return err("Each department must keep at least 2 doctors. Add another doctor first.")
    user = doc.login.user if hasattr(doc, "login") else None
    doc.delete()
    if user:
        user.delete()
    return JsonResponse({"status": "success"})


@csrf_exempt
@api_role("hospital_admin")
def api_hosp_admin_doctor_access(request):
    d = body(request)
    try:
        doc = Doctor.objects.get(pk=d.get("doctor_id"), hospital=request.profile.hospital)
        prof = doc.login
    except (Doctor.DoesNotExist, StaffProfile.DoesNotExist):
        return err("Doctor login not found", 404)
    prof.access_enabled = bool(d.get("grant"))
    prof.save(update_fields=["access_enabled"])
    if d.get("password"):
        prof.user.set_password(d["password"])
        prof.user.save()
    return JsonResponse({"status": "success", "access": prof.access_enabled})


# ---------------------------------------------------------------- super admin
@api_role("super_admin")
def api_super_dashboard(request):
    today = timezone.localdate()
    live = Appointment.objects.exclude(status="Cancelled")
    per_h = {r["hospital_id"]: r for r in live.values("hospital_id").annotate(
        total=Count("id"), today=Count("id", filter=Q(appointment_date=today)))}
    admins = {s.hospital_id: s.user.username for s in StaffProfile.objects.filter(role="hospital_admin").select_related("user")}
    hospitals = []
    for h in Hospital.objects.annotate(doc_count=Count("doctors")):
        r = per_h.get(h.id, {})
        hospitals.append({"id": h.id, "name": h.name, "location": h.location, "lat": h.latitude, "lng": h.longitude,
                          "icu": h.icu_count, "beds": h.normal_beds_count, "ambulances": h.ambulance_count,
                          "doctors": h.doc_count, "patients_total": r.get("total", 0), "patients_today": r.get("today", 0),
                          "admin": admins.get(h.id, "-"), "phone": h.contact_number})
    top = sorted(hospitals, key=lambda x: -x["patients_total"])[:10]
    dept = {r["department"]: r["c"] for r in live.values("department").annotate(c=Count("id"))}
    return JsonResponse({
        "status": "success",
        "totals": {"hospitals": len(hospitals), "doctors": Doctor.objects.count(), "patients_total": live.count(),
                   "patients_today": live.filter(appointment_date=today).count(),
                   "icu": sum(h["icu"] for h in hospitals), "beds": sum(h["beds"] for h in hospitals),
                   "staff_logins": StaffProfile.objects.count()},
        "hospitals": hospitals,
        "charts": {"trend": trend(live, last_days(7)), "status": status_breakdown(Appointment.objects.all()),
                   "top_hospitals": {"labels": [h["name"][:28] for h in top], "values": [h["patients_total"] for h in top]},
                   "departments": {"labels": list(dept.keys()), "values": list(dept.values())},
                   "icu_by_hospital": {"labels": [h["name"][:24] for h in sorted(hospitals, key=lambda x: -x["icu"])[:10]],
                                       "values": [h["icu"] for h in sorted(hospitals, key=lambda x: -x["icu"])[:10]]}},
    })


@api_role("super_admin")
def api_super_hospital_detail(request, hid):
    try:
        h = Hospital.objects.get(pk=hid)
    except Hospital.DoesNotExist:
        return err("Not found", 404)
    return JsonResponse({"status": "success", "name": h.name, "stats": hospital_stats(h),
                         "doctors": [doctor_dict(d) for d in h.doctors.select_related("login__user")]})


@csrf_exempt
@api_role("super_admin")
def api_super_add_hospital(request):
    d = body(request)
    name = (d.get("name") or "").strip()
    if not name:
        return err("Hospital name required")
    if Hospital.objects.filter(name__iexact=name).exists():
        return err("A hospital with this name already exists")
    try:
        lat = float(d.get("lat") or 8.7139)
        lng = float(d.get("lng") or 77.7567)
    except ValueError:
        return err("Bad coordinates")
    with transaction.atomic():
        h = Hospital.objects.create(name=name, location=(d.get("location") or "Tirunelveli"), latitude=lat, longitude=lng,
                                    icu_count=int(d.get("icu") or 10), normal_beds_count=int(d.get("beds") or 50),
                                    ambulance_count=int(d.get("ambulances") or 2), contact_number=d.get("phone") or "108")
        creds = populate_hospital(h)
        admin_user = (d.get("admin_username") or "").strip()
        admin_pw = d.get("admin_password") or ""
        if admin_user:
            if User.objects.filter(username=admin_user).exists():
                transaction.set_rollback(True)
                return err("Admin username already taken")
            u = h.staff.get(role="hospital_admin").user
            u.username = admin_user
            if admin_pw:
                u.set_password(admin_pw)
            u.save()
            creds[0] = ("Hospital Admin", h.name, "", admin_user, admin_pw or creds[0][4])
    return JsonResponse({"status": "success", "id": h.id, "logins": [
        {"role": c[0], "person": c[2], "username": c[3], "password": c[4]} for c in creds[:3]]})


@csrf_exempt
@api_role("super_admin")
def api_super_remove_hospital(request):
    d = body(request)
    try:
        h = Hospital.objects.get(pk=d.get("hospital_id"))
    except Hospital.DoesNotExist:
        return err("Hospital not found", 404)
    User.objects.filter(staff__hospital=h).delete()
    h.delete()
    return JsonResponse({"status": "success"})


@csrf_exempt
@api_role("super_admin")
def api_super_reset_admin(request):
    d = body(request)
    try:
        prof = StaffProfile.objects.get(hospital_id=d.get("hospital_id"), role="hospital_admin")
    except StaffProfile.DoesNotExist:
        return err("Admin not found", 404)
    if len(d.get("password") or "") < 6:
        return err("Password must be at least 6 characters")
    prof.user.set_password(d["password"])
    prof.user.save()
    return JsonResponse({"status": "success", "username": prof.user.username})