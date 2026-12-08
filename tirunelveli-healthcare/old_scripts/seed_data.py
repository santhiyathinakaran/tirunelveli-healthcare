# seed_data.py
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'your_project_name.settings') # உங்கள் settings பெயரை இடவும்
django.setup()

from hospital.models import Hospital, Doctor# உங்கள் app பெயரை இடவும்

def seed():
    hospitals_data = [
        {
            "name": "Tirunelveli Medical College Hospital (TVMCH)",
            "address": "High Ground Road, Palayamkottai, Tirunelveli - 627011",
            "lat": 8.7120, "lon": 77.7550, "icu_total": 45, "icu_avail": 12, "phone": "0462-2572733"
        },
        {
            "name": "Sugam Health Centre",
            "address": "Trivandrum Road, Murugankurichi, Palayamkottai, Tirunelveli - 627002",
            "lat": 8.7280, "lon": 77.7020, "icu_total": 15, "icu_avail": 4, "phone": "0462-2500100"
        },
        {
            "name": "Shifa Hospitals",
            "address": "82, Kailasapuram Middle St, Tirunelveli Junction - 627001",
            "lat": 8.7225, "lon": 77.7280, "icu_total": 20, "icu_avail": 6, "phone": "0462-2323200"
        },
        {
            "name": "Muthu Thamizh Hospital",
            "address": "South Bypass Road, Tirunelveli - 627005",
            "lat": 8.7200, "lon": 77.7100, "icu_total": 12, "icu_avail": 3, "phone": "0462-2580108"
        }
    ]

    for h in hospitals_data:
        hosp, _ = Hospital.objects.get_or_create(
            name=h["name"],
            defaults={
                "address": h["address"],
                "latitude": h["lat"],
                "longitude": h["lon"],
                "total_icu_beds": h["icu_total"],
                "available_icu_beds": h["icu_avail"],
                "contact_number": h["phone"]
            }
        )
        
        # மாதிரி மருத்துவர்கள் சேர்ப்பு
        Doctor.objects.get_or_create(
            hospital=hosp,
            name=f"Dr. Ramesh Kumar ({hosp.name[:10]})",
            defaults={
                "department": "Cardiology",
                "experience": "10 Yrs",
                "gender": "Male",
                "status": "Available",
                "consultation_fee": 250.00
            }
        )
        Doctor.objects.get_or_create(
            hospital=hosp,
            name=f"Dr. Priya Sundaram ({hosp.name[:10]})",
            defaults={
                "department": "General Medicine",
                "experience": "7 Yrs",
                "gender": "Female",
                "status": "Available",
                "consultation_fee": 200.00
            }
        )

    print("உண்மையான மருத்துவமனை மற்றும் மருத்துவர் தரவுகள் வெற்றிகரமாகச் சேர்க்கப்பட்டன!")

if __name__ == '__main__':
    seed()