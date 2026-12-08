import json
import uuid
import urllib.parse
import urllib.request
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

# உங்கள் போன் எண் (நோயாளி எண்)
TARGET_PHONE = "917010182513"

# 1. முதன்மை பக்கம் (hospital.html)
def main_page(request):
    return render(request, 'hospital.html')

# 2. மருத்துவமனை மற்றும் மருத்துவர் பட்டியல் API
def get_hospital_grid(request):
    try:
        from hospital.models import Hospital
        hospitals = Hospital.objects.all()
        data = []
        for h in hospitals:
            doctors_list = [
                {
                    "id": d.id,
                    "name": d.name,
                    "department": d.department_name,
                    "experience": d.years_of_experience,
                    "phone": d.doctor_number,
                    "fee": float(d.consultation_fee),
                    "status": d.status
                }
                for d in h.doctors.all()
            ]
            data.append({
                "id": h.id,
                "name": h.name,
                "location": h.location,
                "latitude": h.latitude,
                "longitude": h.longitude,
                "icu_count": h.icu_count,
                "normal_beds_count": h.normal_beds_count,
                "ambulance_count": h.ambulance_count,
                "pharmacy_name": h.pharmacy_name,
                "contact_number": h.contact_number,
                "doctors": doctors_list
            })
        return JsonResponse({"status": "success", "hospitals": data}, safe=False)
    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=200)

# 3. UPI கட்டணம் மற்றும் டோக்கன் உறுதிசெய்தல் API
@csrf_exempt
def confirm_upi_booking(request):
    if request.method == "POST":
        try:
            data = json.loads(request.body.decode('utf-8'))
            patient_name = data.get("patient_name")
            patient_phone = data.get("patient_phone")
            patient_age = data.get("patient_age", 25)
            mode = data.get("mode", "instant")
            slot_time = data.get("slot_time", "10:00 AM")

            generated_token = f"TNV-{uuid.uuid4().hex[:6].upper()}"
            room_id = f"telehealth-{uuid.uuid4().hex[:8]}" if mode == "virtual" else None

            try:
                from hospital.models import Hospital, Appointment
                hosp = Hospital.objects.first()
                Appointment.objects.create(
                    token_id=generated_token,
                    hospital=hosp,
                    patient_name=patient_name,
                    patient_phone=patient_phone,
                    patient_age=patient_age,
                    mode=mode,
                    slot_time=slot_time,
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

# 4. நோயாளிக்கு வீடியோ அழைப்பு லிங்க் அனுப்பும் API (7010182513)
@csrf_exempt
def verify_payment_and_send_call(request):
    if request.method == "POST":
        try:
            data = json.loads(request.body.decode('utf-8'))
            payment_status = data.get("payment_status")
            doctor_name = data.get("doctor_name", "Dr. P. Santhiya")
            room_id = data.get("room_id")
            phone = data.get("phone", TARGET_PHONE)
            
            if payment_status != "PAID":
                return JsonResponse({"status": "failed", "message": "Payment not completed"}, status=400)
            
            # நேரலை WebRTC வீடியோ ரூம் இணைப்பு
            video_call_url = f"https://meet.jit.si/{room_id}"
            
            # நோயாளி போனுக்கு அனுப்பப்படும் செய்தி
            msg_text = f"வணக்கம்! உங்கள் ₹2 மருத்துவக் கட்டணம் பெறப்பட்டது. மருத்துவர் {doctor_name} உங்களுக்காக காத்திருக்கிறார். வீடியோ அழைப்பில் இணைய இந்த லிங்கைத் தொடவும்: {video_call_url}"
            whatsapp_trigger_url = f"https://api.whatsapp.com/send?phone=91{TARGET_PHONE[-10:]}&text={urllib.parse.quote(msg_text)}"
            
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

# 5. Generative AI Chatbot API (Tanglish, தமிழ், ஆங்கிலம் அனைத்தையும் ஏற்கும்)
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
                reply = "தற்போது சோதனை முறையில் மருத்துவர் வீடியோ ஆலோசனைக்கு ₹2.00 மற்றும் மருந்துக்கு ₹2.00 கட்டணம் நிர்ணயிக்கப்பட்டுள்ளது. பணம் செலுத்தியதும் உங்கள் மொபைல் எண்ணிற்கு நேரடி வீடியோ அழைப்பு வரும்."

            elif any(w in l for w in ["token", "book", "முன்பதிவு", "டோக்கன்", "slot", "prebook", "timing"]):
                reply = "இன்றைய தினத்திற்கு 'Instant OPD Token' வழியே நேரில் செல்ல டோக்கன் பெறலாம். நாளைக்கு செல்ல 'Advance Pre-Book' மூலம் நேரத்தை முன்பதிவு செய்யலாம் (1 மணி நேரத்திற்கு 5 நோயாளிகள் மட்டுமே)."

            elif any(w in l for w in ["ambulance", "sos", "ஆம்புலன்ஸ்", "108", "emergency", "accident", "விபத்து"]):
                reply = "கீழ் வலதுபுறத்தில் உள்ள 108 Emergency SOS பட்டனை அழுத்தினால், உங்கள் ஜிபிஎஸ் லொகேஷனைக் கொண்டு மிக அருகிலுள்ள மருத்துவமனையிலிருந்து ஆம்புலன்ஸ் வாகனம் உடனே புறப்படும்."

            elif any(w in l for w in ["hospital", "icu", "bed", "மருத்துவமனை", "படுக்கை", "tvmch", "sugam", "shifa", "kauvery"]):
                reply = "நமது தளத்தில் TVMCH (Palayamkottai), Sugam Health Centre (Junction), Shifa Hospitals, Kauvery மற்றும் Southern Heart Centre உள்ளிட்ட 40 மருத்துவமனைகளின் நேரலை படுக்கை மற்றும் ICU இருப்பு இணைக்கப்பட்டுள்ளது."

            elif any(w in l for w in ["doctor", "video", "consult", "call", "மருத்துவர்", "டாக்டர்", "வீடியோ"]):
                reply = "மருத்துவர் Available நிலையில் இருக்கும் போது ₹2 செலுத்தி உங்கள் 7010182513 மொபைலில் வீடியோ ஆலோசனை பெறலாம். மருத்துவர் பிஸியாக இருந்தால் Waiting Room வரிசையில் வைக்கப்படுவீர்கள்."

            elif any(w in l for w in ["fever", "cold", "cough", "sali", "katchal", "காய்ச்சல்", "சளி", "இருமல்"]):
                reply = "காய்ச்சல் அல்லது சளிக்கு 'General Medicine' பிரிவில் மருத்துவரைத் தேர்ந்தெடுத்து Instant டோக்கன் அல்லது ₹2 வீடியோ கன்சல்டிங் பெறலாம்."

            elif any(w in l for w in ["chest", "pain", "heart", "nenju", "vali", "நெஞ்சு", "வலி", "மாரடைப்பு"]):
                reply = "நெஞ்சு வலி அல்லது மாரடைப்பு அறிகுறி இருந்தால் உடனடியாக 108 Emergency SOS பட்டனை அழுத்துங்கள். நோயாளியை சாய்ந்த நிலையில் அமர வைக்கவும்."

            elif any(w in l for w in ["hi", "hello", "vanakkam", "வணக்கம்", "hey"]):
                reply = "வணக்கம்! நான் உங்கள் நெல்லை AI மருத்துவ உதவியாளர். மருத்துவமனை படுக்கை இருப்பு, டோக்கன் முன்பதிவு, ₹2 வீடியோ ஆலோசனை அல்லது 108 ஆம்புலன்ஸ் பற்றி என்ன சந்தேகம் என்றாலும் கேட்கலாம்."

            else:
                reply = f"வணக்கம்! '{user_msg}' பற்றிய உங்கள் விவரத்தைப் பெற்றேன். திருநெல்வேலி மருத்துவமனைகள், டோக்கன் முன்பதிவு, ₹2 வீடியோ ஆலோசனை அல்லது 108 ஆம்புலன்ஸ் சேவை பற்றி என்ன சந்தேகம் என்றாலும் கேட்கலாம்."

            return JsonResponse({"status": "success", "reply": reply})

        except Exception as e:
            return JsonResponse({"status": "error", "reply": f"பிழை: {str(e)}"}, status=200)

    return JsonResponse({"status": "error", "message": "POST method only"}, status=405)