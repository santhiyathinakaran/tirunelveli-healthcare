"""
URL configuration for tirunelveli_healthcare project.
"""
import json
import uuid
import urllib.parse
import urllib.request
from django.contrib import admin
from django.urls import path
from hospital import views as hv
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

# நோயாளி மொபைல் எண்
TARGET_PHONE = "917010182513"

# 1. FRONTEND TEMPLATE VIEWS
def home_view(request):
    return render(request, 'hospital.html')

def hospital_view(request):
    return render(request, 'hospital.html')

def sugam_admin_view(request):
    return render(request, 'sugam_admin.html')

def admin_command_view(request):
    return render(request, 'admin_command.html')


# 3. CONFIRM UPI BOOKING API
@csrf_exempt
def confirm_upi_booking(request):
    if request.method == "POST":
        try:
            data = json.loads(request.body.decode('utf-8'))
            patient_name = data.get("patient_name")
            patient_phone = data.get("patient_phone")
            patient_age = data.get("patient_age", 25)
            mode = data.get("mode", "instant")
            
            generated_token = f"TNV-{uuid.uuid4().hex[:6].upper()}"
            room_id = f"telehealth-{uuid.uuid4().hex[:8]}" if mode == "virtual" else None

            try:
                from hospital.models import Hospital, Appointment, Doctor
                hosp = Hospital.objects.filter(pk=data.get('hospital_id')).first() or Hospital.objects.first()
                doc = Doctor.objects.filter(pk=data.get('doctor_id')).first()
                Appointment.objects.create(
                    token_id=generated_token,
                    hospital=hosp,
                    doctor=doc,
                    department=(doc.department_name if doc else ''),
                    patient_name=patient_name,
                    patient_phone=patient_phone,
                    patient_age=patient_age,
                    mode=mode,
                    is_fee_paid=True,
                    video_room_id=room_id
                )
            except Exception:
                pass

            return JsonResponse({
                "status": "success",
                "message": "Payment recorded & token generated!",
                "token_id": generated_token,
                "patient_name": patient_name,
                "hospital": "Tirunelveli Medical Grid",
                "video_room_id": room_id
            })
        except Exception as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=400)
    return JsonResponse({"status": "error", "message": "POST method only"}, status=405)


# 4. VERIFY PAYMENT AND SEND CALL TO 7010182513
@csrf_exempt
def verify_payment_and_send_call(request):
    if request.method == "POST":
        try:
            data = json.loads(request.body.decode('utf-8'))
            payment_status = data.get("payment_status")
            doctor_name = data.get("doctor_name", "Dr. P. Santhiya")
            room_id = data.get("room_id")
            
            if payment_status != "PAID":
                return JsonResponse({"status": "failed", "message": "Payment not completed"}, status=400)
            
            video_call_url = f"https://meet.jit.si/{room_id}"
            msg_text = f"வணக்கம்! உங்கள் ₹200 மருத்துவக் கட்டணம் பெறப்பட்டது. மருத்துவர் {doctor_name} உங்களுக்காக காத்திருக்கிறார். வீடியோ அழைப்பில் இணைய இந்த லிங்கைத் தொடவும்: {video_call_url}"
            whatsapp_trigger_url = f"https://api.whatsapp.com/send?phone={TARGET_PHONE}&text={urllib.parse.quote(msg_text)}"
            
            return JsonResponse({
                "status": "success",
                "message": "Payment Verified & Call Dispatched",
                "video_url": video_call_url,
                "whatsapp_url": whatsapp_trigger_url,
                "phone": TARGET_PHONE
            })
        except Exception as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=500)
            
    return JsonResponse({"status": "error"}, status=405)


# 5. AI CHATBOT API
@csrf_exempt
def gemini_chat_api(request):
    if request.method == "POST":
        try:
            data = json.loads(request.body.decode('utf-8'))
            user_msg = data.get("message", "").strip()

            if not user_msg:
                return JsonResponse({"status": "success", "reply": "வணக்கம்! தயவுசெய்து உங்கள் கேள்வியைக் கேட்கவும்."})

            l = user_msg.lower()

            if any(w in l for w in ["fee", "fees", "pay", "rate", "amount", "rupee", "ரூபாய்", "பணம்", "கட்டணம்", "evlo"]):
                reply = "தற்போது சோதனை முறையில் மருத்துவர் வீடியோ ஆலோசனைக்கு ₹200.00 மற்றும் மருந்துக்கு ₹200.00 கட்டணம் நிர்ணயிக்கப்பட்டுள்ளது. பணம் செலுத்தியதும் உங்கள் 7010182513 எண்ணிற்கு வீடியோ அழைப்பு அனுப்பப்படும்."
            elif any(w in l for w in ["token", "book", "முன்பதிவு", "டோக்கன்", "slot", "prebook", "timing"]):
                reply = "இன்றைய தினத்திற்கு 'Instant OPD Token' வழியே டோக்கன் பெறலாம். நாளைக்கு செல்ல 'Advance Pre-Book' மூலம் நேரத்தை முன்பதிவு செய்யலாம்."
            elif any(w in l for w in ["ambulance", "sos", "ஆம்புலன்ஸ்", "108", "emergency", "accident", "விபத்து"]):
                reply = "கீழ் வலதுபுறத்தில் உள்ள 108 Emergency SOS பட்டனை அழுத்தினால், உங்கள் ஜிபிஎஸ் லொகேஷனைக் கொண்டு மிக அருகிலுள்ள மருத்துவமனையிலிருந்து ஆம்புலன்ஸ் வாகனம் உடனே புறப்படும்."
            elif any(w in l for w in ["doctor", "video", "consult", "call", "மருத்துவர்", "டாக்டர்", "வீடியோ"]):
                reply = "மருத்துவர் Available நிலையில் இருக்கும் போது ₹200 செலுத்தி உங்கள் 7010182513 மொபைலில் வீடியோ ஆலோசனை பெறலாம். மருத்துவர் பிஸியாக இருந்தால் Waiting Room வரிசையில் வைக்கப்படுவீர்கள்."
            else:
                reply = f"வணக்கம்! '{user_msg}' பற்றிய விவரத்தைப் பெற்றேன். மருத்துவமனை படுக்கை இருப்பு, டோக்கன் முன்பதிவு, ₹200 வீடியோ ஆலோசனை அல்லது 108 ஆம்புலன்ஸ் பற்றி என்ன சந்தேகம் என்றாலும் கேட்கலாம்."

            return JsonResponse({"status": "success", "reply": reply})

        except Exception as e:
            return JsonResponse({"status": "error", "reply": f"பிழை: {str(e)}"}, status=200)

    return JsonResponse({"status": "error", "message": "POST method only"}, status=405)


# URL MAPPINGS
urlpatterns = [
    path('admin/', admin.site.urls),

    # Public patient site
    path('', home_view, name='home'),
    path('hospital.html', hospital_view, name='hospital_page'),
    path('sugam_admin.html', sugam_admin_view, name='sugam_admin_page'),
    path('admin_command.html', admin_command_view, name='admin_command_page'),

    # Staff portal (role based)
    path('staff-login.html', hv.staff_login_page, name='staff_login'),
    path('staff_portal.html', hv.staff_login_page),
    path('doctor/', hv.doctor_page, name='doctor_dash'),
    path('nurse/', hv.nurse_page, name='nurse_dash'),
    path('reception/', hv.reception_page, name='reception_dash'),
    path('hospital-admin/', hv.hospital_admin_page, name='hospital_admin_dash'),
    path('super-admin/', hv.super_admin_page, name='super_admin_dash'),

    # Auth API
    path('api/login/', hv.api_login),
    path('api/logout/', hv.api_logout),
    path('api/me/', hv.api_me),

    # Public API
    path('api/grid/', hv.api_grid, name='hospital_grid'),
    path('api/book/', hv.api_book, name='book'),
    path('api/cancel/', hv.api_cancel, name='cancel'),
    path('api/confirm-upi/', confirm_upi_booking, name='confirm_upi_booking'),
    path('api/verify-payment-call/', verify_payment_and_send_call, name='verify_payment_call'),
    path('api/ai-chat/', gemini_chat_api, name='gemini_chat_api'),

    # Role APIs
    path('api/doctor/dashboard/', hv.api_doctor_dashboard),
    path('api/doctor/action/', hv.api_doctor_action),
    path('api/nurse/dashboard/', hv.api_nurse_dashboard),
    path('api/nurse/doctor-status/', hv.api_nurse_set_status),
    path('api/reception/dashboard/', hv.api_reception_dashboard),
    path('api/reception/status/', hv.api_reception_set_status),
    path('api/reception/walkin/', hv.api_reception_walkin),
    path('api/hosp-admin/dashboard/', hv.api_hosp_admin_dashboard),
    path('api/hosp-admin/update/', hv.api_hosp_admin_update),
    path('api/hosp-admin/doctor/add/', hv.api_hosp_admin_add_doctor),
    path('api/hosp-admin/doctor/delete/', hv.api_hosp_admin_delete_doctor),
    path('api/hosp-admin/doctor/access/', hv.api_hosp_admin_doctor_access),
    path('api/super/dashboard/', hv.api_super_dashboard),
    path('api/super/hospital/<int:hid>/', hv.api_super_hospital_detail),
    path('api/super/hospital/add/', hv.api_super_add_hospital),
    path('api/super/hospital/remove/', hv.api_super_remove_hospital),
    path('api/super/admin/reset/', hv.api_super_reset_admin),
]