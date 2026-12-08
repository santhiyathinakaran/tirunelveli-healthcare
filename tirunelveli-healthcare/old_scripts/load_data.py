import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'tirunelveli_healthcare.settings')
django.setup()

from hospital.models import Hospital, Doctor

hospitals_data = [
    {
        "name": "Tirunelveli Medical College Hospital (TVMCH)",
        "location": "High Ground, Palayamkottai, Tirunelveli",
        "latitude": 8.7120,
        "longitude": 77.7550,
        "icu_count": 30,
        "normal_beds_count": 250,
        "ambulance_count": 6,
        "pharmacy_name": "Government Medical Pharmacy",
        "contact_number": "0462-2572733",
        "doctors": [
            {"name": "Dr. Muthukumar", "dept": "General Medicine", "exp": 12, "phone": "9443123456", "fee": 50},
            {"name": "Dr. Kavitha", "dept": "Cardiology", "exp": 9, "phone": "9443123457", "fee": 50},
        ]
    },
    {
        "name": "Sugam Health Centre",
        "location": "Railway Feeder Road, Tirunelveli Junction",
        "latitude": 8.7280,
        "longitude": 77.7020,
        "icu_count": 8,
        "normal_beds_count": 45,
        "ambulance_count": 2,
        "pharmacy_name": "Sugam Medicals",
        "contact_number": "0462-2333111",
        "doctors": [
            {"name": "Dr. Senthil Nathan", "dept": "Orthopaedics", "exp": 14, "phone": "9842123456", "fee": 300},
            {"name": "Dr. Radha Krishnan", "dept": "Pediatrics", "exp": 8, "phone": "9842123457", "fee": 250},
        ]
    },
    {
        "name": "Shifa Hospitals",
        "location": "Kailasapuram, Tirunelveli Junction",
        "latitude": 8.7225,
        "longitude": 77.7280,
        "icu_count": 12,
        "normal_beds_count": 70,
        "ambulance_count": 3,
        "pharmacy_name": "Shifa 24/7 Pharmacy",
        "contact_number": "0462-2322100",
        "doctors": [
            {"name": "Dr. Mohammed Ali", "dept": "General Surgery", "exp": 15, "phone": "9786123456", "fee": 350},
            {"name": "Dr. Amina Begum", "dept": "Gynecology", "exp": 11, "phone": "9786123457", "fee": 300},
        ]
    },
    {
        "name": "Kauvery Hospital",
        "location": "Vannarpettai, Tirunelveli",
        "latitude": 8.7360,
        "longitude": 77.7120,
        "icu_count": 16,
        "normal_beds_count": 90,
        "ambulance_count": 4,
        "pharmacy_name": "Kauvery Pharmacy Network",
        "contact_number": "0462-4000400",
        "doctors": [
            {"name": "Dr. Rajesh Kannan", "dept": "Neurology", "exp": 16, "phone": "9894123456", "fee": 500},
            {"name": "Dr. Sudha Sundaram", "dept": "Emergency Medicine", "exp": 7, "phone": "9894123457", "fee": 350},
        ]
    },
    {
        "name": "Southern Heart Centre",
        "location": "Madurai Road, Tirunelveli",
        "latitude": 8.7410,
        "longitude": 77.7150,
        "icu_count": 10,
        "normal_beds_count": 40,
        "ambulance_count": 2,
        "pharmacy_name": "Heartcare Pharmacy",
        "contact_number": "0462-2338888",
        "doctors": [
            {"name": "Dr. Subramanian", "dept": "Cardiology", "exp": 20, "phone": "9442123456", "fee": 450},
        ]
    }
]

for h_data in hospitals_data:
    doctors = h_data.pop("doctors")
    hospital_obj, _ = Hospital.objects.update_or_create(
        name=h_data["name"],
        defaults=h_data
    )
    for doc in doctors:
        Doctor.objects.update_or_create(
            hospital=hospital_obj,
            name=doc["name"],
            defaults={
                "department_name": doc["dept"],
                "years_of_experience": doc["exp"],
                "doctor_number": doc["phone"],
                "consultation_fee": doc["fee"]
            }
        )

print("Tirunelveli hospital data loaded successfully!")