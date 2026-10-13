import datetime
import json
import math
import re
import secrets
import uuid
from functools import wraps

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import ai
from .models import AmbulanceRequest, Appointment, Doctor, Hospital

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SLOTS = [
    f"{(h - 1) % 12 + 1:02d}:{m:02d} {'AM' if h < 12 else 'PM'}"
    for h in range(9, 17)
    for m in (0, 30)
]
MAX_ADVANCE_DAYS = 7
PHONE_RE = re.compile(r"^[6-9]\d{9}$")
VEHICLE_RE = re.compile(r"^[A-Za-z0-9 \-]{0,20}$")
PROBLEMS = {p for p, _ in AmbulanceRequest.PROBLEM_CHOICES}
TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
MAX_SEARCH_RESULTS = 30


def err(message, status=400):
    return JsonResponse({"ok": False, "error": message}, status=status)


def json_body(request):
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def parse_int(value):
    try:
        if isinstance(value, bool):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def normalize_phone(raw):
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if PHONE_RE.match(digits) else None


def mask_name(name):
    name = (name or "").strip()
    return name[:1] + "*" * max(len(name) - 1, 0)


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def queue_ahead(appt):
    """Number of active appointments for the same doctor/day booked before this one."""
    qs = Appointment.objects.filter(
        doctor=appt.doctor,
        appointment_date=appt.appointment_date,
        status__in=Appointment.ACTIVE_STATUSES,
        id__lt=appt.id,
    )
    return qs.count()


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

YOUTUBE_RE = re.compile(r"(?:youtube\.com/(?:watch\?v=|embed/|shorts/)|youtu\.be/)([A-Za-z0-9_-]{11})")
VIDEO_FILE_RE = re.compile(r"^(?:https?://|/)[^\s\"'<>]+\.(?:mp4|webm)(?:\?[^\s\"'<>]*)?$", re.I)


def first_aid_config():
    """What the side first-aid widget plays: a YouTube video, a video file, or animated Tamil steps."""
    url = (settings.FIRST_AID_VIDEO_URL or "").strip()
    m = YOUTUBE_RE.search(url)
    if m:
        vid = m.group(1)
        return {"kind": "youtube", "src": (
            f"https://www.youtube-nocookie.com/embed/{vid}?autoplay=1&mute=1&loop=1&playlist={vid}&playsinline=1&controls=1")}
    if VIDEO_FILE_RE.match(url):
        return {"kind": "file", "src": url}
    return {"kind": "steps", "src": ""}


@ensure_csrf_cookie
def home(request):
    return render(request, "hospital/patient.html", {
        "slots": SLOTS, "max_advance_days": MAX_ADVANCE_DAYS, "first_aid": first_aid_config(),
    })


def voice_test(request):
    """Diagnostic page: lists the voices installed in THIS browser and plays a Tamil sentence."""
    return render(request, "hospital/voice_test.html")


@ensure_csrf_cookie
def token_page(request, token_id=""):
    return render(request, "hospital/token.html", {"token_id": token_id.upper()})


MAX_LOGIN_FAILURES = 5
LOCKOUT_SECONDS = 15 * 60


def _client_ip(request):
    return request.META.get("REMOTE_ADDR", "unknown")


@ensure_csrf_cookie
def staff_login(request):
    if request.user.is_authenticated and hasattr(request.user, "staff_profile"):
        return redirect("staff_portal")

    error = None
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        key = f"login-fail:{_client_ip(request)}:{username.lower()}"
        if cache.get(key, 0) >= MAX_LOGIN_FAILURES:
            error = "Too many failed attempts. Please try again in 15 minutes."
        else:
            user = authenticate(request, username=username, password=password)
            if user is not None and hasattr(user, "staff_profile"):
                cache.delete(key)
                login(request, user)
                nxt = request.GET.get("next", "")
                if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
                    return redirect(nxt)
                return redirect("staff_portal")
            cache.set(key, cache.get(key, 0) + 1, LOCKOUT_SECONDS)
            error = "Invalid username or password."
    return render(request, "hospital/staff_login.html", {"error": error})


@require_POST
def staff_logout(request):
    logout(request)
    return redirect("staff_login")


@login_required
@ensure_csrf_cookie
def staff_portal(request):
    profile = getattr(request.user, "staff_profile", None)
    if profile is None:
        logout(request)
        return redirect("staff_login")
    ctx = {
        "role": profile.role,
        "role_label": profile.get_role_display(),
        "hospital": profile.hospital.name,
        "username": request.user.username,
    }
    return render(request, "hospital/staff_portal.html", {"ctx": ctx})


# ---------------------------------------------------------------------------
# Patient APIs
# ---------------------------------------------------------------------------

@require_GET
def api_hospital_list(request):
    """Names only: fills the 'Select Hospital' dropdown. No doctors, beds or locations."""
    return JsonResponse({"ok": True, "hospitals": [
        {"id": h.id, "name": h.name, "location": h.location} for h in Hospital.objects.all()
    ]})


@require_GET
def api_hospitals(request):
    """Search-driven listing: nothing is returned until the user searches or picks a department."""
    q = request.GET.get("q", "").strip()
    dept = request.GET.get("dept", "").strip()
    hospital_id = parse_int(request.GET.get("hospital"))

    departments = list(
        Doctor.objects.order_by("department_name").values_list("department_name", flat=True).distinct()
    )
    if len(q) < 2 and not dept and hospital_id is None:
        return JsonResponse({"ok": True, "hospitals": [], "departments": departments, "searched": False})

    hospitals = Hospital.objects.prefetch_related("doctors")
    if hospital_id is not None:
        hospitals = hospitals.filter(pk=hospital_id)
    if q:
        hospitals = hospitals.filter(
            Q(name__icontains=q) | Q(location__icontains=q)
            | Q(doctors__name__icontains=q) | Q(doctors__department_name__icontains=q)
        )
    if dept:
        hospitals = hospitals.filter(doctors__department_name__iexact=dept)
    hospitals = hospitals.distinct()[:MAX_SEARCH_RESULTS]

    ql = q.lower()
    data = []
    for h in hospitals:
        hospital_matches = bool(ql) and (ql in h.name.lower() or ql in h.location.lower())
        docs = []
        for d in h.doctors.all():
            if dept and d.department_name.lower() != dept.lower():
                continue
            if ql and not hospital_matches and ql not in d.name.lower() and ql not in d.department_name.lower():
                continue
            docs.append({
                "id": d.id, "name": d.name, "department": d.department_name,
                "qualification": d.qualification, "experience": d.years_of_experience,
                "fee": float(d.consultation_fee), "status": d.status,
            })
        data.append({
            "id": h.id, "name": h.name, "location": h.location,
            "latitude": h.latitude, "longitude": h.longitude,
            "icu_count": h.icu_count, "normal_beds_count": h.normal_beds_count,
            "ambulance_count": h.ambulance_count, "pharmacy_name": h.pharmacy_name,
            "contact_number": h.contact_number, "doctors": docs,
        })
    return JsonResponse({"ok": True, "hospitals": data, "departments": departments, "searched": True})


@require_POST
def api_book(request):
    data = json_body(request)
    if data is None:
        return err("Invalid request.")

    name = str(data.get("patient_name", "")).strip()
    phone = normalize_phone(data.get("patient_phone"))
    age = parse_int(data.get("patient_age"))
    mode = data.get("mode", "instant")
    doctor_id = parse_int(data.get("doctor_id"))

    if not (2 <= len(name) <= 150):
        return err("Please enter the patient's name.")
    if phone is None:
        return err("Enter a valid 10-digit Indian mobile number.")
    if age is None or not (0 <= age <= 120):
        return err("Enter a valid age (0-120).")
    if mode not in ("instant", "prebook", "virtual"):
        return err("Invalid booking type.")

    doctor = Doctor.objects.select_related("hospital").filter(pk=doctor_id).first()
    if doctor is None:
        return err("Doctor not found.", 404)

    today = timezone.localdate()
    if mode in ("prebook", "virtual"):
        try:
            date = datetime.date.fromisoformat(str(data.get("appointment_date", "")))
        except ValueError:
            return err("Choose a valid appointment date.")
        if not (today + datetime.timedelta(days=1) <= date <= today + datetime.timedelta(days=MAX_ADVANCE_DAYS)):
            return err(f"Advance booking is allowed from tomorrow up to {MAX_ADVANCE_DAYS} days ahead.")
        slot = data.get("slot_time")
        if slot not in SLOTS:
            return err("Choose a valid time slot.")
        if doctor.status == "On Leave":
            return err(f"{doctor.name} is on leave.")
    else:
        date = today
        slot = "Walk-in"
        if doctor.status != "Available":
            return err(f"{doctor.name} is currently {doctor.status}. Please choose Advance Pre-Book.")

    with transaction.atomic():
        duplicate = Appointment.objects.filter(
            patient_phone=phone, doctor=doctor, appointment_date=date,
            status__in=Appointment.ACTIVE_STATUSES,
        ).exists()
        if duplicate:
            return err("You already have an active token with this doctor for that day.", 409)

        token = None
        for _ in range(5):
            candidate = f"TNV-{uuid.uuid4().hex[:6].upper()}"
            if not Appointment.objects.filter(token_id=candidate).exists():
                token = candidate
                break
        if token is None:
            return err("Could not generate a token, please try again.", 500)

        appt = Appointment.objects.create(
            token_id=token,
            hospital=doctor.hospital,
            doctor=doctor,
            patient_name=name,
            patient_age=age,
            patient_phone=phone,
            mode=mode,
            appointment_date=date,
            slot_time=slot,
            fee_amount=doctor.consultation_fee,
            is_fee_paid=True,  # demo payment: no real gateway is connected
            video_room_id=f"tnv-{uuid.uuid4().hex[:10]}" if mode == "virtual" else None,
        )

    ahead = queue_ahead(appt)
    return JsonResponse({
        "ok": True,
        "token_id": appt.token_id,
        "hospital": doctor.hospital.name,
        "doctor": doctor.name,
        "date": str(date),
        "slot": slot,
        "fee": float(appt.fee_amount),
        "position": ahead + 1,
        "is_virtual": mode == "virtual",
        "payment_note": "Demo payment recorded (no real payment gateway connected).",
    }, status=201)


@require_GET
def api_token_status(request, token_id):
    appt = (
        Appointment.objects.select_related("hospital", "doctor")
        .filter(token_id=token_id.strip().upper())
        .first()
    )
    if appt is None:
        return err("Token not found. Please check the token number.", 404)

    active = appt.status in Appointment.ACTIVE_STATUSES
    ahead = queue_ahead(appt) if active else None
    is_today = appt.appointment_date == timezone.localdate()
    est_wait = None
    if active and is_today and appt.status == "waiting":
        est_wait = ahead * settings.AVG_CONSULT_MINUTES

    return JsonResponse({
        "ok": True,
        "token_id": appt.token_id,
        "patient_name": mask_name(appt.patient_name),
        "status": appt.status,
        "status_label": appt.get_status_display(),
        "hospital": appt.hospital.name,
        "doctor": appt.doctor.name,
        "department": appt.doctor.department_name,
        "mode": appt.get_mode_display(),
        "date": str(appt.appointment_date),
        "slot": appt.slot_time,
        "is_today": is_today,
        "position": (ahead + 1) if active else None,
        "patients_ahead": ahead,
        "est_wait_minutes": est_wait,
        "video_url": (
            f"https://meet.jit.si/{appt.video_room_id}"
            if appt.video_room_id and active and is_today else None
        ),
    })


@require_POST
def api_token_cancel(request, token_id):
    data = json_body(request)
    if data is None:
        return err("Invalid request.")
    phone = normalize_phone(data.get("phone"))
    with transaction.atomic():
        appt = Appointment.objects.select_for_update().filter(token_id=token_id.strip().upper()).first()
        if appt is None:
            return err("Token not found.", 404)
        if phone is None or not secrets.compare_digest(phone, appt.patient_phone):
            return err("The mobile number does not match this token.", 403)
        if appt.status != "waiting":
            return err("Only a waiting appointment can be cancelled.", 409)
        appt.status = "cancelled"
        appt.save(update_fields=["status"])
    return JsonResponse({"ok": True, "status": appt.status, "status_label": appt.get_status_display()})


@require_POST
def api_chat(request):
    data = json_body(request)
    if data is None:
        return err("Invalid request.")
    msg = str(data.get("message", "")).strip()[:500]
    if not msg:
        return err("Please type or speak your question.")

    reply = None
    if settings.ANTHROPIC_API_KEY:
        rate_key = f"chat-rate:{_client_ip(request)}"
        used = cache.get(rate_key, 0)
        if used < settings.AI_REQUESTS_PER_10_MIN:
            cache.set(rate_key, used + 1, 600)
            reply = ai.ask_claude(msg, data.get("history"))
    source = "ai"
    if not reply:
        reply, _lang = ai.rule_reply(msg, settings.SUPPORT_PHONE)
        source = "rules"
    return JsonResponse({
        "ok": True, "source": source, "reply": reply,
        "lang": "ta" if TAMIL_RE.search(reply) else "en",
    })


@require_POST
def api_sos(request):
    data = json_body(request)
    if data is None:
        return err("Invalid request.")
    try:
        lat = float(data.get("latitude"))
        lng = float(data.get("longitude"))
    except (TypeError, ValueError):
        return err("Location is required to request an ambulance.")
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return err("Invalid location.")

    problem = data.get("problem", "other")
    if problem not in PROBLEMS:
        problem = "other"
    phone = normalize_phone(data.get("patient_phone")) or ""
    name = str(data.get("patient_name", "")).strip()[:150]

    candidates = list(Hospital.objects.filter(ambulance_count__gt=0))
    if not candidates:
        return err(f"No ambulance is currently available. Please call {settings.SUPPORT_PHONE} immediately.", 503)

    best = min(candidates, key=lambda h: haversine_km(lat, lng, h.latitude, h.longitude))
    distance = round(haversine_km(lat, lng, best.latitude, best.longitude), 1)
    eta = max(3, round(distance / 35 * 60))  # assumes ~35 km/h average city speed

    req = AmbulanceRequest.objects.create(
        hospital=best, patient_name=name, patient_phone=phone, problem=problem,
        latitude=lat, longitude=lng, distance_km=distance, eta_minutes=eta,
        cancel_key=secrets.token_urlsafe(16),
    )
    return JsonResponse({
        "ok": True, "id": req.id, "key": req.cancel_key, "hospital": best.name,
        "hospital_phone": best.contact_number, "distance_km": distance,
        "eta_minutes": eta, "status": req.status,
    }, status=201)


def _get_sos_for_requester(pk, key):
    """The requester proves ownership with the secret key returned when the SOS was created."""
    req = AmbulanceRequest.objects.select_related("hospital").filter(pk=pk).first()
    if req is None or not key or not req.cancel_key or not secrets.compare_digest(str(key), req.cancel_key):
        return None
    return req


@require_GET
def api_sos_status(request, pk):
    req = _get_sos_for_requester(pk, request.GET.get("key", ""))
    if req is None:
        return err("Request not found.", 404)
    elapsed = 0
    if req.dispatched_at:
        elapsed = max(0, int((timezone.now() - req.dispatched_at).total_seconds()))
    h = req.hospital
    return JsonResponse({
        "ok": True, "id": req.id, "status": req.status,
        "hospital": h.name if h else "", "hospital_phone": h.contact_number if h else "",
        "hospital_lat": h.latitude if h else None, "hospital_lng": h.longitude if h else None,
        "patient_lat": req.latitude, "patient_lng": req.longitude,
        "eta_minutes": req.eta_minutes, "distance_km": req.distance_km,
        "vehicle_number": req.vehicle_number, "dispatch_elapsed_sec": elapsed,
    })


@require_POST
def api_sos_cancel(request, pk):
    data = json_body(request)
    if data is None:
        return err("Invalid request.")
    with transaction.atomic():
        req = _get_sos_for_requester(pk, data.get("key", ""))
        if req is None:
            return err("Request not found.", 404)
        req = AmbulanceRequest.objects.select_for_update().get(pk=req.pk)
        if req.status == "cancelled":
            return JsonResponse({"ok": True, "status": "cancelled"})
        if req.status != "requested":
            return err(
                f"The ambulance is already {req.get_status_display().lower()}. "
                f"Please call the hospital or {settings.SUPPORT_PHONE} to stop it.", 409)
        req.status = "cancelled"
        req.save(update_fields=["status"])
    return JsonResponse({"ok": True, "status": "cancelled"})


# ---------------------------------------------------------------------------
# Staff APIs
# ---------------------------------------------------------------------------

def staff_api(roles=None):
    """Require a logged-in staff user, optionally restricted to certain roles."""
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return err("Please log in.", 401)
            profile = getattr(request.user, "staff_profile", None)
            if profile is None:
                return err("This account is not a staff account.", 403)
            if roles and profile.role not in roles:
                return err("Your role is not allowed to do this.", 403)
            request.staff = profile
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


STATUS_TRANSITIONS = {
    "waiting": {"in_consultation", "cancelled"},
    "in_consultation": {"completed", "cancelled"},
}
ROLE_STATUS_PERMISSIONS = {
    "admin": {"in_consultation", "completed", "cancelled"},
    "doctor": {"in_consultation", "completed"},
    "receptionist": {"cancelled"},
    "nurse": set(),
}


@require_GET
@staff_api()
def api_staff_queue(request):
    profile = request.staff
    try:
        date = datetime.date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        date = timezone.localdate()

    qs = Appointment.objects.select_related("doctor").filter(
        hospital=profile.hospital, appointment_date=date
    )
    if profile.role == "doctor" and profile.doctor_id:
        qs = qs.filter(doctor_id=profile.doctor_id)

    items, counts = [], {"waiting": 0, "in_consultation": 0, "completed": 0, "cancelled": 0}
    for a in qs:
        counts[a.status] += 1
        items.append({
            "id": a.id, "token_id": a.token_id, "patient_name": a.patient_name,
            "age": a.patient_age, "phone": a.patient_phone, "doctor": a.doctor.name,
            "mode": a.get_mode_display(), "slot": a.slot_time, "status": a.status,
            "status_label": a.get_status_display(), "paid": a.is_fee_paid,
        })
    return JsonResponse({"ok": True, "date": str(date), "counts": counts, "appointments": items})


@require_POST
@staff_api()
def api_staff_appointment_status(request, pk):
    profile = request.staff
    data = json_body(request)
    if data is None:
        return err("Invalid request.")
    new_status = data.get("status")

    with transaction.atomic():
        appt = Appointment.objects.select_for_update().filter(pk=pk, hospital=profile.hospital).first()
        if appt is None:
            return err("Appointment not found.", 404)
        if profile.role == "doctor" and profile.doctor_id and appt.doctor_id != profile.doctor_id:
            return err("You can only update your own patients.", 403)
        if new_status not in ROLE_STATUS_PERMISSIONS[profile.role]:
            return err("Your role is not allowed to make this change.", 403)
        if new_status not in STATUS_TRANSITIONS.get(appt.status, set()):
            return err(f"Cannot change status from '{appt.get_status_display()}' to '{new_status}'.", 409)
        appt.status = new_status
        appt.save(update_fields=["status"])
    return JsonResponse({"ok": True, "status": appt.status, "status_label": appt.get_status_display()})


@require_http_methods(["GET", "POST"])
@staff_api()
def api_staff_beds(request):
    profile = request.staff
    if request.method == "GET":
        h = profile.hospital
        return JsonResponse({
            "ok": True, "icu_count": h.icu_count,
            "normal_beds_count": h.normal_beds_count, "ambulance_count": h.ambulance_count,
        })

    if profile.role not in ("admin", "nurse"):
        return err("Only nurses and admins can update bed availability.", 403)
    data = json_body(request)
    if data is None:
        return err("Invalid request.")

    values = {}
    for field in ("icu_count", "normal_beds_count", "ambulance_count"):
        if field in data:
            n = parse_int(data[field])
            if n is None or not (0 <= n <= 5000):
                return err(f"{field} must be a whole number between 0 and 5000.")
            values[field] = n
    if not values:
        return err("Nothing to update.")

    with transaction.atomic():
        h = Hospital.objects.select_for_update().get(pk=profile.hospital_id)
        for field, n in values.items():
            setattr(h, field, n)
        h.save(update_fields=list(values))
    return JsonResponse({
        "ok": True, "icu_count": h.icu_count,
        "normal_beds_count": h.normal_beds_count, "ambulance_count": h.ambulance_count,
    })


@require_GET
@staff_api()
def api_staff_doctors(request):
    docs = Doctor.objects.filter(hospital=request.staff.hospital)
    return JsonResponse({
        "ok": True,
        "statuses": [s for s, _ in Doctor.STATUS_CHOICES],
        "my_doctor_id": request.staff.doctor_id,
        "doctors": [
            {"id": d.id, "name": d.name, "department": d.department_name, "status": d.status}
            for d in docs
        ],
    })


@require_POST
@staff_api(roles=("admin", "doctor"))
def api_staff_doctor_status(request, pk):
    profile = request.staff
    data = json_body(request)
    if data is None:
        return err("Invalid request.")
    status = data.get("status")
    if status not in dict(Doctor.STATUS_CHOICES):
        return err("Invalid status.")

    doctor = Doctor.objects.filter(pk=pk, hospital=profile.hospital).first()
    if doctor is None:
        return err("Doctor not found.", 404)
    if profile.role == "doctor" and profile.doctor_id != doctor.id:
        return err("You can only change your own status.", 403)
    doctor.status = status
    doctor.save(update_fields=["status"])
    return JsonResponse({"ok": True, "status": doctor.status})


@require_GET
@staff_api()
def api_staff_sos(request):
    reqs = AmbulanceRequest.objects.filter(
        hospital=request.staff.hospital, status__in=("requested", "dispatched")
    )[:30]
    return JsonResponse({
        "ok": True,
        "requests": [
            {
                "id": r.id, "status": r.status, "patient_name": r.patient_name,
                "problem": r.problem, "problem_label": r.get_problem_display(), "vehicle_number": r.vehicle_number,
                "phone": r.patient_phone, "latitude": r.latitude, "longitude": r.longitude,
                "distance_km": r.distance_km, "eta_minutes": r.eta_minutes,
                "created_at": timezone.localtime(r.created_at).strftime("%d %b %I:%M %p"),
            }
            for r in reqs
        ],
    })


@require_POST
@staff_api(roles=("admin", "nurse", "receptionist"))
def api_staff_sos_dispatch(request, pk):
    data = json_body(request) or {}
    vehicle = str(data.get("vehicle_number", "")).strip()
    if not VEHICLE_RE.match(vehicle):
        return err("Vehicle number may contain only letters, digits, spaces and hyphens (max 20).")
    with transaction.atomic():
        hospital = Hospital.objects.select_for_update().get(pk=request.staff.hospital_id)
        req = AmbulanceRequest.objects.select_for_update().filter(pk=pk, hospital=hospital).first()
        if req is None:
            return err("Request not found.", 404)
        if req.status != "requested":
            return err("This request was already handled.", 409)
        if hospital.ambulance_count <= 0:
            return err("No ambulance available at this hospital.", 409)
        hospital.ambulance_count -= 1
        hospital.save(update_fields=["ambulance_count"])
        req.status = "dispatched"
        req.vehicle_number = vehicle
        req.dispatched_at = timezone.now()
        req.save(update_fields=["status", "dispatched_at", "vehicle_number"])
    return JsonResponse({"ok": True, "status": req.status, "ambulance_count": hospital.ambulance_count})


@require_POST
@staff_api(roles=("admin", "nurse", "receptionist"))
def api_staff_sos_complete(request, pk):
    with transaction.atomic():
        hospital = Hospital.objects.select_for_update().get(pk=request.staff.hospital_id)
        req = AmbulanceRequest.objects.select_for_update().filter(pk=pk, hospital=hospital).first()
        if req is None:
            return err("Request not found.", 404)
        if req.status != "dispatched":
            return err("Only dispatched requests can be completed.", 409)
        hospital.ambulance_count += 1
        hospital.save(update_fields=["ambulance_count"])
        req.status = "completed"
        req.save(update_fields=["status"])
    return JsonResponse({"ok": True, "status": req.status, "ambulance_count": hospital.ambulance_count})
