import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'tirunelveli_healthcare.settings')
django.setup()

from hospital.models import Hospital, Doctor

# Real Tirunelveli Hospitals with exact localities
tirunelveli_hospitals = [
    {"name": "Sugam Health Centre", "area": "Perumal South Car St, Junction", "beds": 6},
    {"name": "Tirunelveli Medical College Hospital (TVMCH)", "area": "High Ground", "beds": 18},
    {"name": "Shifa Hospitals", "area": "Meenakshipuram, Junction", "beds": 8},
    {"name": "Kauvery Hospital (Formerly Galaxy)", "area": "North Bypass Rd, Vannarpettai", "beds": 10},
    {"name": "Lakshmi Madhavan Hospital", "area": "South Bypass Rd, Vannarpettai", "beds": 5},
    {"name": "Aravind Eye Hospital", "area": "Swamy Nellaiappar High Rd, Vannarpettai", "beds": 4},
    {"name": "Dr. Agarwal's Eye Hospital", "area": "Kokkirakulam", "beds": 3},
    {"name": "Nellai Eye Care Institute", "area": "Tirunelveli Town", "beds": 2},
    {"name": "Kidney Care Centre (Subramaniam Nursing Home)", "area": "Madurai Road", "beds": 6},
    {"name": "Southern Heart Centre", "area": "Madurai Rd, Udaiyarpatti", "beds": 7},
    {"name": "Chendhur Cardiac Centre", "area": "South Bypass Rd, Vannarpettai", "beds": 5},
    {"name": "Muthamil Hospital", "area": "Trivandrum Road, Palayamkottai", "beds": 6},
    {"name": "CSI Jayaraj Annapackiam Mission Hospital", "area": "Highground Road, Palayamkottai", "beds": 8},
    {"name": "CSI Bellpins Indrani Chelladurai Hospital", "area": "Tiruchendur Road, Palayamkottai", "beds": 6},
    {"name": "Peace Health Centre", "area": "Near New Bus Stand, South Bypass", "beds": 4},
    {"name": "Ponra Nursing Home & Hospital", "area": "Vasantham Nagar, New Bus Stand", "beds": 4},
    {"name": "Kanthimadhi Nursing Home", "area": "East Car Street, Town", "beds": 3},
    {"name": "Arun Nursing Home", "area": "South Car Street, Town", "beds": 3},
    {"name": "Nivya Hospitals", "area": "Barani Nagar, Vannarpettai", "beds": 4},
    {"name": "Muthu Hospital", "area": "Kulavanigarpuram", "beds": 3},
    {"name": "Sangeetha Hospital", "area": "Cheranmahadevi Road, Pettai", "beds": 4},
    {"name": "Chella Suriya Hospital", "area": "Rahmath Nagar, 4 Track Bypass", "beds": 5},
    {"name": "Dr. Velayudhan Pillay Hospital", "area": "Trivandrum Road, Vannarpettai", "beds": 4},
    {"name": "Jaya Ratna Hospitals", "area": "Kurukuthurai Road, Town", "beds": 3},
    {"name": "Annai Velankanni Nursing Home", "area": "Murugankurichi, Palayamkottai", "beds": 4},
    {"name": "Santhosh Hospital", "area": "Karaiyiruppu, Madurai Road", "beds": 3},
    {"name": "Our Lady's Hospital", "area": "Vinayagar Street, Palayamkottai", "beds": 3},
    {"name": "Mangala Hospital", "area": "Seevalaperi Road, Palayamkottai", "beds": 4},
    {"name": "Joseph Bethel Nursing Home", "area": "South Car Street, Town", "beds": 2},
    {"name": "ARC International Fertility Centre", "area": "Perumalpuram", "beds": 2},
    {"name": "NIMS Multi Specialty Hospital", "area": "Perumalpuram", "beds": 5},
    {"name": "Samuel Hospital", "area": "Tenkasi - Tirunelveli Highway", "beds": 4},
    {"name": "Sri Sakthi Hospital", "area": "Thalayuthu", "beds": 3},
    {"name": "Thirunagar Poly Clinic", "area": "Thirunagar, Palayamkottai", "beds": 2},
    {"name": "Sudha Hospital", "area": "Tiruchendur Road, Murugankurichi", "beds": 4},
    {"name": "Subam Hospital", "area": "Sankarankovil Road, Pettai", "beds": 3},
    {"name": "St. Joseph's Leprosy & General Hospital", "area": "Palayamkottai", "beds": 6},
    {"name": "Aiswarya Multi Specialty Hospital", "area": "Vannarpettai", "beds": 4},
    {"name": "Vasan Eye & Dental Care", "area": "North Bypass Road", "beds": 2},
    {"name": "Govt District Headquarters Hospital", "area": "Tenkasi Road / Melapalayam", "beds": 14}
]

# Standard Medical Departments with Specialized Tirunelveli Doctors
doctors_data_templates = {
    "Cardiology": [
        ("Dr. P. Santhiya", "MD, DM (Cardiology)", 10),
        ("Dr. R. Vijay Anand", "MD, DM (Cardio), FACC", 15),
        ("Dr. H. Mohamed Ibrahim", "DM (Cardiology)", 12)
    ],
    "Orthopedics": [
        ("Dr. M. Senthil Kumar", "MS (Ortho), D.Ortho", 11),
        ("Dr. G. Sivakumar", "MS (Ortho), M.Ch", 16),
        ("Dr. B. Rajesh", "D.Ortho (Spine Specialist)", 8)
    ],
    "General Medicine": [
        ("Dr. K. Ramesh", "MBBS, MD (Internal Med)", 14),
        ("Dr. M. Arumugam", "MD (Medicine)", 18),
        ("Dr. T. Kavitha", "DNB (Gen Med)", 7)
    ],
    "Pediatrics": [
        ("Dr. A. Meenakshi", "MD (Pediatrics)", 13),
        ("Dr. V. Deepa", "DCH, DNB (Neonatology)", 9)
    ],
    "Dermatology": [
        ("Dr. S. Priya", "MD (DVL)", 8),
        ("Dr. K. Jayanthi", "MD (Skin Specialist)", 11)
    ]
}

def seed_database():
    print("⏳ Seeding 40 Tirunelveli Hospitals & Specialist Doctors...")
    
    for h_info in tirunelveli_hospitals:
        hosp, _ = Hospital.objects.get_or_create(
            name=h_info["name"],
            defaults={
                "area": h_info["area"],
                "available_icu_beds": h_info["beds"],
                "total_icu_beds": h_info["beds"] + 4
            }
        )

        # Assign specialized doctors per department for this hospital
        for dept, doc_list in doctors_data_templates.items():
            for doc_name, qual, exp in doc_list:
                # Add hospital suffix to distinguish identical doctor names
                Doctor.objects.get_or_create(
                    hospital=hosp,
                    name=f"{doc_name}",
                    department=dept,
                    defaults={
                        "qualification": qual,
                        "experience_years": exp,
                        "consultation_fee": 250.00,
                        "is_available_today": True
                    }
                )

    total_h = Hospital.objects.count()
    total_d = Doctor.objects.count()
    print(f"✅ Success! Created {total_h} Hospitals and {total_d} Doctors in Database.")

if __name__ == "__main__":
    seed_database()