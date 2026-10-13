import datetime
import json
import urllib.error
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import ai
from .models import AmbulanceRequest, Appointment, Doctor, Hospital, StaffProfile
from .views import first_aid_config

PASSWORD = "Pw-12345-test"


class BaseTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.h1 = Hospital.objects.create(
            name="Alpha Hospital", location="Junction", latitude=8.73, longitude=77.70,
            icu_count=5, normal_beds_count=20, ambulance_count=1,
        )
        self.h2 = Hospital.objects.create(
            name="Beta Hospital", location="Far away", latitude=9.50, longitude=78.50,
            icu_count=3, normal_beds_count=10, ambulance_count=2,
        )
        self.doc = Doctor.objects.create(
            hospital=self.h1, name="Dr. A", department_name="Cardiology", consultation_fee=200
        )
        self.busy = Doctor.objects.create(
            hospital=self.h1, name="Dr. B", department_name="Orthopedics", status="In Surgery"
        )
        self.other_doc = Doctor.objects.create(
            hospital=self.h2, name="Dr. C", department_name="Cardiology"
        )
        self.admin_u = self.make_staff("adm", "admin", self.h1)
        self.doctor_u = self.make_staff("doc", "doctor", self.h1, self.doc)
        self.nurse_u = self.make_staff("nur", "nurse", self.h1)
        self.recep_u = self.make_staff("rec", "receptionist", self.h1)

    def make_staff(self, username, role, hospital, doctor=None):
        user = get_user_model().objects.create_user(username=username, password=PASSWORD)
        StaffProfile.objects.create(user=user, hospital=hospital, role=role, doctor=doctor)
        return user

    def post(self, url, data):
        return self.client.post(url, json.dumps(data), content_type="application/json")

    def book(self, **overrides):
        payload = {
            "doctor_id": self.doc.id, "patient_name": "Priya", "patient_phone": "9876543210",
            "patient_age": 30, "mode": "instant",
        }
        payload.update(overrides)
        return self.post("/api/book/", payload)

    def login_as(self, username):
        self.assertTrue(self.client.login(username=username, password=PASSWORD))


class BookingTests(BaseTestCase):
    def test_instant_booking_creates_token(self):
        r = self.book()
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertTrue(body["token_id"].startswith("TNV-"))
        self.assertEqual(body["position"], 1)
        appt = Appointment.objects.get(token_id=body["token_id"])
        self.assertEqual(float(appt.fee_amount), 200.0)
        self.assertEqual(appt.hospital, self.h1)

    def test_virtual_consult_is_prebooked_and_link_appears_on_the_day(self):
        self.assertEqual(self.book(mode="virtual").status_code, 400)   # needs a date and a slot
        tomorrow = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()
        r = self.book(mode="virtual", appointment_date=tomorrow, slot_time="10:00 AM")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()["is_virtual"])
        token = r.json()["token_id"]
        self.assertIsNone(self.client.get(f"/api/token/{token}/").json()["video_url"])
        Appointment.objects.filter(token_id=token).update(appointment_date=timezone.localdate())
        url = self.client.get(f"/api/token/{token}/").json()["video_url"]
        self.assertTrue(url.startswith("https://meet.jit.si/tnv-"))

    def test_invalid_phone_rejected(self):
        self.assertEqual(self.book(patient_phone="12345").status_code, 400)

    def test_phone_with_country_code_is_normalised(self):
        r = self.book(patient_phone="+91 98765 43210")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(Appointment.objects.get().patient_phone, "9876543210")

    def test_invalid_age_rejected(self):
        self.assertEqual(self.book(patient_age=200).status_code, 400)

    def test_unknown_doctor_404(self):
        self.assertEqual(self.book(doctor_id=99999).status_code, 404)

    def test_busy_doctor_blocks_instant_but_allows_prebook(self):
        r = self.book(doctor_id=self.busy.id)
        self.assertEqual(r.status_code, 400)
        self.assertIn("In Surgery", r.json()["error"])
        tomorrow = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()
        r = self.book(doctor_id=self.busy.id, mode="prebook", appointment_date=tomorrow, slot_time="10:00 AM")
        self.assertEqual(r.status_code, 201)

    def test_prebook_date_rules(self):
        today = timezone.localdate()
        bad_dates = [today, today + datetime.timedelta(days=30), "not-a-date"]
        for d in bad_dates:
            r = self.book(mode="prebook", appointment_date=str(d), slot_time="10:00 AM")
            self.assertEqual(r.status_code, 400, d)
        tomorrow = (today + datetime.timedelta(days=1)).isoformat()
        r = self.book(mode="prebook", appointment_date=tomorrow, slot_time="99:99 XM")
        self.assertEqual(r.status_code, 400)

    def test_duplicate_active_token_rejected(self):
        self.assertEqual(self.book().status_code, 201)
        self.assertEqual(self.book().status_code, 409)

    def test_booking_requires_post_and_json(self):
        self.assertEqual(self.client.get("/api/book/").status_code, 405)
        r = self.client.post("/api/book/", "garbage", content_type="application/json")
        self.assertEqual(r.status_code, 400)


class TokenStatusTests(BaseTestCase):
    def test_queue_position_and_wait_estimate(self):
        tokens = [
            self.book(patient_phone=f"98765432{i}{i}").json()["token_id"]
            for i in range(3)
        ]
        r = self.client.get(f"/api/token/{tokens[2]}/").json()
        self.assertEqual(r["position"], 3)
        self.assertEqual(r["patients_ahead"], 2)
        self.assertEqual(r["est_wait_minutes"], 2 * settings.AVG_CONSULT_MINUTES)

    def test_token_lookup_is_case_insensitive_and_masks_name(self):
        token = self.book().json()["token_id"]
        r = self.client.get(f"/api/token/{token.lower()}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["patient_name"], "P****")

    def test_unknown_token_404(self):
        self.assertEqual(self.client.get("/api/token/TNV-NOPE00/").status_code, 404)

    def test_completed_token_has_no_queue_position(self):
        token = self.book().json()["token_id"]
        Appointment.objects.filter(token_id=token).update(status="completed")
        r = self.client.get(f"/api/token/{token}/").json()
        self.assertIsNone(r["position"])
        self.assertIsNone(r["video_url"])


class HospitalListTests(BaseTestCase):
    def test_department_filter(self):
        r = self.client.get("/api/hospitals/?dept=Orthopedics").json()
        self.assertEqual([h["name"] for h in r["hospitals"]], ["Alpha Hospital"])
        self.assertEqual([d["name"] for d in r["hospitals"][0]["doctors"]], ["Dr. B"])
        self.assertIn("Cardiology", r["departments"])

    def test_search_filter(self):
        r = self.client.get("/api/hospitals/?q=beta").json()
        self.assertEqual([h["name"] for h in r["hospitals"]], ["Beta Hospital"])


class StaffApiTests(BaseTestCase):
    def make_appt(self, doctor=None, phone="9876543210"):
        doctor = doctor or self.doc
        r = self.book(doctor_id=doctor.id, patient_phone=phone)
        self.assertEqual(r.status_code, 201, r.content)
        return Appointment.objects.get(token_id=r.json()["token_id"])

    def test_login_required(self):
        self.assertEqual(self.client.get("/api/staff/queue/").status_code, 401)
        self.assertEqual(self.post("/api/staff/beds/", {"icu_count": 1}).status_code, 401)

    def test_non_staff_user_forbidden(self):
        get_user_model().objects.create_user(username="plain", password=PASSWORD)
        self.login_as("plain")
        self.assertEqual(self.client.get("/api/staff/queue/").status_code, 403)

    def test_queue_is_scoped_to_own_hospital(self):
        self.make_appt()
        self.book(doctor_id=self.other_doc.id, patient_phone="9123456780")
        self.login_as("rec")
        r = self.client.get("/api/staff/queue/").json()
        self.assertEqual(len(r["appointments"]), 1)
        self.assertEqual(r["counts"]["waiting"], 1)

    def test_status_permissions_by_role(self):
        appt = self.make_appt()
        url = f"/api/staff/appointments/{appt.id}/status/"

        self.login_as("nur")
        self.assertEqual(self.post(url, {"status": "cancelled"}).status_code, 403)

        self.login_as("rec")
        self.assertEqual(self.post(url, {"status": "in_consultation"}).status_code, 403)

        self.login_as("doc")
        self.assertEqual(self.post(url, {"status": "completed"}).status_code, 409)  # skips a step
        self.assertEqual(self.post(url, {"status": "in_consultation"}).status_code, 200)
        self.assertEqual(self.post(url, {"status": "completed"}).status_code, 200)
        appt.refresh_from_db()
        self.assertEqual(appt.status, "completed")
        self.assertEqual(self.post(url, {"status": "cancelled"}).status_code, 403)

    def test_receptionist_can_cancel_waiting(self):
        appt = self.make_appt()
        self.login_as("rec")
        r = self.post(f"/api/staff/appointments/{appt.id}/status/", {"status": "cancelled"})
        self.assertEqual(r.status_code, 200)

    def test_doctor_cannot_touch_other_doctors_patients(self):
        tomorrow = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()
        r = self.book(doctor_id=self.busy.id, mode="prebook", appointment_date=tomorrow, slot_time="11:00 AM")
        appt = Appointment.objects.get(token_id=r.json()["token_id"])
        self.login_as("doc")
        r = self.post(f"/api/staff/appointments/{appt.id}/status/", {"status": "in_consultation"})
        self.assertEqual(r.status_code, 403)

    def test_cannot_update_other_hospitals_appointment(self):
        appt = self.make_appt(doctor=self.other_doc)
        self.login_as("adm")
        r = self.post(f"/api/staff/appointments/{appt.id}/status/", {"status": "cancelled"})
        self.assertEqual(r.status_code, 404)

    def test_beds_update_rules(self):
        self.login_as("rec")
        self.assertEqual(self.post("/api/staff/beds/", {"icu_count": 1}).status_code, 403)
        self.login_as("nur")
        self.assertEqual(self.post("/api/staff/beds/", {"icu_count": -4}).status_code, 400)
        self.assertEqual(self.post("/api/staff/beds/", {"icu_count": "abc"}).status_code, 400)
        r = self.post("/api/staff/beds/", {"icu_count": 9, "normal_beds_count": 33})
        self.assertEqual(r.status_code, 200)
        self.h1.refresh_from_db()
        self.assertEqual((self.h1.icu_count, self.h1.normal_beds_count), (9, 33))
        # patients see the change immediately
        listing = self.client.get("/api/hospitals/?q=alpha").json()["hospitals"][0]
        self.assertEqual(listing["icu_count"], 9)

    def test_doctor_status_rules(self):
        self.login_as("doc")
        self.assertEqual(self.post(f"/api/staff/doctors/{self.doc.id}/status/", {"status": "On Leave"}).status_code, 200)
        self.assertEqual(self.post(f"/api/staff/doctors/{self.busy.id}/status/", {"status": "Available"}).status_code, 403)
        self.assertEqual(self.post(f"/api/staff/doctors/{self.doc.id}/status/", {"status": "Sleeping"}).status_code, 400)
        self.login_as("nur")
        self.assertEqual(self.post(f"/api/staff/doctors/{self.doc.id}/status/", {"status": "Available"}).status_code, 403)
        self.login_as("adm")
        self.assertEqual(self.post(f"/api/staff/doctors/{self.busy.id}/status/", {"status": "Available"}).status_code, 200)


class EmergencyTests(BaseTestCase):
    def sos(self, lat=8.731, lng=77.701, **extra):
        payload = {"latitude": lat, "longitude": lng}
        payload.update(extra)
        return self.post("/api/sos/", payload)

    def test_nearest_hospital_with_ambulance_is_chosen(self):
        r = self.sos()
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["hospital"], "Alpha Hospital")
        Hospital.objects.filter(pk=self.h1.pk).update(ambulance_count=0)
        r = self.sos()
        self.assertEqual(r.json()["hospital"], "Beta Hospital")

    def test_no_ambulance_available(self):
        Hospital.objects.update(ambulance_count=0)
        self.assertEqual(self.sos().status_code, 503)

    def test_invalid_location_rejected(self):
        self.assertEqual(self.sos(lat=999).status_code, 400)
        self.assertEqual(self.post("/api/sos/", {}).status_code, 400)

    def test_problem_is_stored_and_unknown_problem_falls_back(self):
        r = self.sos(problem="stroke").json()
        self.assertEqual(AmbulanceRequest.objects.get(pk=r["id"]).problem, "stroke")
        r = self.sos(problem="hack").json()
        self.assertEqual(AmbulanceRequest.objects.get(pk=r["id"]).problem, "other")

    def test_status_requires_secret_key(self):
        r = self.sos().json()
        self.assertEqual(self.client.get(f"/api/sos/{r['id']}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/sos/{r['id']}/?key=wrong").status_code, 404)
        ok = self.client.get(f"/api/sos/{r['id']}/?key={r['key']}")
        self.assertEqual(ok.status_code, 200)
        body = ok.json()
        self.assertEqual(body["hospital"], "Alpha Hospital")
        self.assertEqual(body["patient_lat"], 8.731)
        self.assertEqual(body["hospital_lat"], 8.73)

    def test_requester_can_cancel_before_dispatch(self):
        r = self.sos().json()
        self.assertEqual(self.post(f"/api/sos/{r['id']}/cancel/", {"key": "bad"}).status_code, 404)
        self.assertEqual(self.post(f"/api/sos/{r['id']}/cancel/", {}).status_code, 404)
        self.assertEqual(self.post(f"/api/sos/{r['id']}/cancel/", {"key": r["key"]}).status_code, 200)
        self.assertEqual(AmbulanceRequest.objects.get(pk=r["id"]).status, "cancelled")
        self.assertEqual(self.post(f"/api/sos/{r['id']}/cancel/", {"key": r["key"]}).status_code, 200)  # idempotent
        self.login_as("nur")
        self.assertEqual(self.client.get("/api/staff/sos/").json()["requests"], [])
        # a cancelled request cannot be dispatched
        self.assertEqual(self.post(f"/api/staff/sos/{r['id']}/dispatch/", {}).status_code, 409)

    def test_cannot_cancel_after_dispatch(self):
        r = self.sos().json()
        self.login_as("nur")
        self.assertEqual(self.post(f"/api/staff/sos/{r['id']}/dispatch/", {}).status_code, 200)
        resp = self.post(f"/api/sos/{r['id']}/cancel/", {"key": r["key"]})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(AmbulanceRequest.objects.get(pk=r["id"]).status, "dispatched")

    def test_dispatch_and_complete_adjust_ambulance_count(self):
        created = self.sos(problem="chest_pain").json()
        sos_id = created["id"]
        self.login_as("doc")
        self.assertEqual(self.post(f"/api/staff/sos/{sos_id}/dispatch/", {}).status_code, 403)
        self.login_as("nur")
        listing = self.client.get("/api/staff/sos/").json()["requests"]
        self.assertEqual(listing[0]["problem"], "chest_pain")
        r = self.post(f"/api/staff/sos/{sos_id}/dispatch/", {"vehicle_number": "TN 72 AM 1088"})
        self.assertEqual(r.status_code, 200)
        self.h1.refresh_from_db()
        self.assertEqual(self.h1.ambulance_count, 0)
        self.assertEqual(self.post(f"/api/staff/sos/{sos_id}/dispatch/", {}).status_code, 409)
        status = self.client.get(f"/api/sos/{sos_id}/?key={created['key']}").json()
        self.assertEqual(status["status"], "dispatched")
        self.assertEqual(status["vehicle_number"], "TN 72 AM 1088")
        self.assertGreaterEqual(status["dispatch_elapsed_sec"], 0)
        self.assertEqual(self.post(f"/api/staff/sos/{sos_id}/complete/", {}).status_code, 200)
        self.h1.refresh_from_db()
        self.assertEqual(self.h1.ambulance_count, 1)
        self.assertEqual(AmbulanceRequest.objects.get(pk=sos_id).status, "completed")

    def test_invalid_vehicle_number_rejected(self):
        r = self.sos().json()
        self.login_as("nur")
        self.assertEqual(self.post(f"/api/staff/sos/{r['id']}/dispatch/", {"vehicle_number": "TN<script>"}).status_code, 400)
        self.assertEqual(AmbulanceRequest.objects.get(pk=r["id"]).status, "requested")


class TokenCancelTests(BaseTestCase):
    def test_patient_can_cancel_own_waiting_token(self):
        t1 = self.book(patient_phone="9876543210").json()["token_id"]
        t2 = self.book(patient_phone="9123456780").json()["token_id"]
        self.assertEqual(self.post(f"/api/token/{t1}/cancel/", {"phone": "9000000000"}).status_code, 403)
        self.assertEqual(self.post("/api/token/TNV-NOPE00/cancel/", {"phone": "9876543210"}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/token/{t2}/").json()["position"], 2)
        r = self.post(f"/api/token/{t1}/cancel/", {"phone": "+91 98765 43210"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(f"/api/token/{t1}/").json()["status"], "cancelled")
        self.assertEqual(self.client.get(f"/api/token/{t2}/").json()["position"], 1)
        self.assertEqual(self.post(f"/api/token/{t1}/cancel/", {"phone": "9876543210"}).status_code, 409)

    def test_cannot_cancel_after_consultation_started(self):
        t = self.book().json()["token_id"]
        Appointment.objects.filter(token_id=t).update(status="in_consultation")
        self.assertEqual(self.post(f"/api/token/{t}/cancel/", {"phone": "9876543210"}).status_code, 409)


@override_settings(ANTHROPIC_API_KEY="")
class SearchAndChatTests(BaseTestCase):
    def test_nothing_is_listed_without_a_search(self):
        r = self.client.get("/api/hospitals/").json()
        self.assertEqual(r["hospitals"], [])
        self.assertFalse(r["searched"])
        self.assertIn("Cardiology", r["departments"])   # used to build the filter chips
        self.assertEqual(self.client.get("/api/hospitals/?q=a").json()["hospitals"], [])

    def test_search_by_doctor_name_shows_only_matching_doctor(self):
        r = self.client.get("/api/hospitals/?q=Dr.%20C").json()
        self.assertEqual([h["name"] for h in r["hospitals"]], ["Beta Hospital"])
        self.assertEqual([d["name"] for d in r["hospitals"][0]["doctors"]], ["Dr. C"])

    def test_search_by_department_keyword(self):
        r = self.client.get("/api/hospitals/?q=cardio").json()
        self.assertEqual({h["name"] for h in r["hospitals"]}, {"Alpha Hospital", "Beta Hospital"})
        for h in r["hospitals"]:
            self.assertTrue(all(d["department"] == "Cardiology" for d in h["doctors"]))

    def test_hospital_name_match_shows_all_its_doctors(self):
        r = self.client.get("/api/hospitals/?q=alpha").json()
        self.assertEqual(len(r["hospitals"][0]["doctors"]), 2)

    def test_chat_replies_in_tamil_when_asked_in_tamil(self):
        en = self.post("/api/chat/", {"message": "ambulance"}).json()
        self.assertEqual(en["lang"], "en")
        ta = self.post("/api/chat/", {"message": "ஆம்புலன்ஸ் வேண்டும்"}).json()
        self.assertEqual(ta["lang"], "ta")
        self.assertIn("SOS", ta["reply"])
        self.assertNotEqual(en["reply"], ta["reply"])


class HospitalSelectTests(BaseTestCase):
    def test_hospital_list_has_names_only(self):
        r = self.client.get("/api/hospital-list/").json()
        self.assertEqual([h["name"] for h in r["hospitals"]], ["Alpha Hospital", "Beta Hospital"])
        self.assertNotIn("doctors", r["hospitals"][0])
        self.assertNotIn("icu_count", r["hospitals"][0])

    def test_select_hospital_and_department(self):
        r = self.client.get(f"/api/hospitals/?hospital={self.h1.id}&dept=Cardiology").json()
        self.assertEqual([h["name"] for h in r["hospitals"]], ["Alpha Hospital"])
        self.assertEqual([d["name"] for d in r["hospitals"][0]["doctors"]], ["Dr. A"])

    def test_hospital_alone_returns_all_its_doctors(self):
        r = self.client.get(f"/api/hospitals/?hospital={self.h1.id}").json()
        self.assertEqual(len(r["hospitals"][0]["doctors"]), 2)

    def test_unknown_hospital_returns_nothing(self):
        self.assertEqual(self.client.get("/api/hospitals/?hospital=99999").json()["hospitals"], [])


@override_settings(ANTHROPIC_API_KEY="")
class RuleBasedChatTests(BaseTestCase):
    def test_empty_message_rejected(self):
        self.assertEqual(self.post("/api/chat/", {"message": "  "}).status_code, 400)

    def test_tanglish_question_uses_live_hospital_data(self):
        r = self.post("/api/chat/", {"message": "alpha hospital la bed irukka"}).json()
        self.assertEqual(r["source"], "rules")
        self.assertEqual(r["lang"], "ta")
        self.assertIn("Alpha Hospital", r["reply"])
        self.assertIn("ICU", r["reply"])
        self.assertIn("5", r["reply"])

    def test_english_question_about_a_hospital(self):
        r = self.post("/api/chat/", {"message": "alpha hospital doctors available?"}).json()
        self.assertEqual(r["lang"], "en")
        self.assertIn("Dr. A (Cardiology, Available)", r["reply"])

    def test_tanglish_emergency_and_cancel_keywords(self):
        r = self.post("/api/chat/", {"message": "vibathu aayiduchu enna pannanum"}).json()
        self.assertEqual(r["lang"], "ta")
        self.assertIn("SOS", r["reply"])
        r = self.post("/api/chat/", {"message": "booking cancel panna epdi"}).json()
        self.assertIn("Cancel Booking", r["reply"])


class AiChatTests(BaseTestCase):
    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_ai_reply_is_used_when_available(self):
        history = [{"role": "user", "content": "hi"}]
        with mock.patch("hospital.ai.ask_claude", return_value="AI says hello") as m:
            r = self.post("/api/chat/", {"message": "hello", "history": history}).json()
        self.assertEqual((r["source"], r["reply"]), ("ai", "AI says hello"))
        m.assert_called_once_with("hello", history)

    @override_settings(ANTHROPIC_API_KEY="test-key")
    def test_falls_back_to_rules_when_ai_fails(self):
        with mock.patch("hospital.ai.ask_claude", return_value=None):
            r = self.post("/api/chat/", {"message": "ambulance"}).json()
        self.assertEqual(r["source"], "rules")
        self.assertIn("SOS", r["reply"])

    @override_settings(ANTHROPIC_API_KEY="test-key", AI_REQUESTS_PER_10_MIN=1)
    def test_rate_limit_switches_to_rules(self):
        with mock.patch("hospital.ai.ask_claude", return_value="AI") as m:
            first = self.post("/api/chat/", {"message": "hello"}).json()
            second = self.post("/api/chat/", {"message": "hello"}).json()
        self.assertEqual((first["source"], second["source"]), ("ai", "rules"))
        self.assertEqual(m.call_count, 1)

    def test_context_contains_live_data(self):
        ctx = ai.build_context()
        self.assertIn("Alpha Hospital", ctx)
        self.assertIn("ICU beds: 5", ctx)
        self.assertIn("Dr. A (Cardiology, Available, Rs.200)", ctx)

    def test_history_is_cleaned_to_alternate_and_start_with_user(self):
        history = [
            {"role": "assistant", "content": "a"}, {"role": "user", "content": "u1"},
            {"role": "user", "content": "u2"}, {"role": "assistant", "content": "r"},
            {"role": "system", "content": "ignore me"}, "garbage",
        ]
        out = ai.clean_history(history, "q")
        self.assertEqual([m["role"] for m in out], ["user", "assistant", "user"])
        self.assertEqual(out[0]["content"], "u1\nu2")
        self.assertEqual(out[-1]["content"], "q")

    @override_settings(ANTHROPIC_API_KEY="")
    def test_no_key_means_no_call(self):
        with mock.patch("hospital.ai.urllib.request.urlopen") as m:
            self.assertIsNone(ai.ask_claude("hello"))
        m.assert_not_called()

    @override_settings(ANTHROPIC_API_KEY="k", ANTHROPIC_MODEL="test-model")
    def test_request_sent_to_claude_has_live_data_and_key(self):
        payload = json.dumps({"content": [{"type": "text", "text": "வணக்கம்"}]}).encode()
        with mock.patch("hospital.ai.urllib.request.urlopen") as m:
            m.return_value.__enter__.return_value.read.return_value = payload
            reply = ai.ask_claude("hello")
        self.assertEqual(reply, "வணக்கம்")
        req = m.call_args[0][0]
        self.assertEqual(req.get_header("X-api-key"), "k")
        body = json.loads(req.data.decode())
        self.assertEqual(body["model"], "test-model")
        self.assertIn("LIVE HOSPITAL DATA", body["system"])
        self.assertIn("Alpha Hospital", body["system"])
        self.assertEqual(body["messages"][-1], {"role": "user", "content": "hello"})

    @override_settings(ANTHROPIC_API_KEY="k")
    def test_network_failure_returns_none(self):
        with mock.patch("hospital.ai.urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
            self.assertIsNone(ai.ask_claude("hello"))


class FirstAidWidgetTests(BaseTestCase):
    def test_config_variants(self):
        cases = {
            "https://www.youtube.com/watch?v=abcdefghijk": "youtube",
            "https://youtu.be/abcdefghijk": "youtube",
            "/static/first_aid.mp4": "file",
            "https://example.com/video.webm": "file",
            "": "steps",
            "javascript:alert(1)": "steps",
            'https://evil.example/x"onload="y.mp4': "steps",
        }
        for url, kind in cases.items():
            with override_settings(FIRST_AID_VIDEO_URL=url):
                self.assertEqual(first_aid_config()["kind"], kind, url)
        with override_settings(FIRST_AID_VIDEO_URL="https://youtu.be/abcdefghijk"):
            src = first_aid_config()["src"]
        self.assertIn("youtube-nocookie.com/embed/abcdefghijk", src)
        self.assertIn("autoplay=1", src)
        self.assertIn("loop=1", src)

    @override_settings(FIRST_AID_VIDEO_URL="https://youtu.be/abcdefghijk")
    def test_video_is_passed_to_the_page(self):
        self.assertContains(self.client.get("/"), "youtube-nocookie.com/embed/abcdefghijk")


class PageTests(BaseTestCase):
    def test_public_pages_render(self):
        for url in ("/", "/token/", "/token/TNV-ABC123/", "/staff/login/", "/voice-test/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_home_page_uses_original_layout_and_tamil_sos(self):
        r = self.client.get("/")
        for text in ("Select Hospital", "Select Medical Department", "Cancel Booking", "Start Booked Video Call",
                     "அவசர உதவி கோரப்பட்டுள்ளது", "முதலுதவி", "நெல்லை ஹெல்த் AI"):
            self.assertContains(r, text)

    def test_home_page_does_not_embed_hospital_data(self):
        r = self.client.get("/")
        self.assertNotContains(r, "Alpha Hospital")   # hospitals are only fetched when selected

    def test_staff_portal_renders_for_staff(self):
        self.login_as("nur")
        self.assertEqual(self.client.get("/staff/").status_code, 200)


class StaffLoginTests(BaseTestCase):
    def test_staff_can_log_in_and_open_portal(self):
        r = self.client.post("/staff/login/", {"username": "rec", "password": PASSWORD})
        self.assertRedirects(r, reverse("staff_portal"), fetch_redirect_response=False)
        self.assertEqual(self.client.get("/staff/").status_code, 200)

    def test_portal_redirects_when_logged_out(self):
        r = self.client.get("/staff/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/staff/login/", r["Location"])

    def test_wrong_password_rejected(self):
        r = self.client.post("/staff/login/", {"username": "rec", "password": "nope"})
        self.assertContains(r, "Invalid username or password")

    def test_non_staff_account_cannot_log_in(self):
        get_user_model().objects.create_user(username="plain", password=PASSWORD)
        r = self.client.post("/staff/login/", {"username": "plain", "password": PASSWORD})
        self.assertContains(r, "Invalid username or password")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_lockout_after_repeated_failures(self):
        for _ in range(5):
            self.client.post("/staff/login/", {"username": "rec", "password": "bad"})
        r = self.client.post("/staff/login/", {"username": "rec", "password": PASSWORD})
        self.assertContains(r, "Too many failed attempts")

    def test_open_redirect_is_blocked(self):
        r = self.client.post("/staff/login/?next=https://evil.example/", {"username": "rec", "password": PASSWORD})
        self.assertEqual(r["Location"], reverse("staff_portal"))

    def test_logout_requires_post(self):
        self.login_as("rec")
        self.assertEqual(self.client.get("/staff/logout/").status_code, 405)
        self.assertEqual(self.client.post("/staff/logout/").status_code, 302)
        self.assertEqual(self.client.get("/api/staff/queue/").status_code, 401)


class SeedCommandTests(TestCase):
    def test_seed_creates_40_hospitals_and_staff(self):
        from django.core.management import call_command
        call_command("seed_data", staff_password="Seed-test-12345", verbosity=0)
        self.assertEqual(Hospital.objects.count(), 40)
        self.assertEqual(Doctor.objects.count(), 120)
        self.assertEqual(StaffProfile.objects.count(), 4)
        call_command("seed_data", verbosity=0)  # idempotent
        self.assertEqual(Hospital.objects.count(), 40)
        self.assertEqual(StaffProfile.objects.count(), 4)
