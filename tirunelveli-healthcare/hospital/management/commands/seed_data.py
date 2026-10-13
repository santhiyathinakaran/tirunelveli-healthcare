"""
Seed the database with 40 Tirunelveli hospitals, doctors and demo staff accounts.

Usage:
    python manage.py seed_data
    python manage.py seed_data --staff-password "YourDemoPassword"

NOTE: hospital coordinates are APPROXIMATE (locality centre + small offset) and
meant for demo purposes. Replace them with exact coordinates for real use.
"""
import hashlib

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from hospital.models import Doctor, Hospital, StaffProfile

HOSPITALS = [
    ("Sugam Health Centre", "Perumal South Car St, Junction", 6),
    ("Tirunelveli Medical College Hospital (TVMCH)", "High Ground, Palayamkottai", 18),
    ("Shifa Hospitals", "Meenakshipuram, Junction", 8),
    ("Kauvery Hospital (Formerly Galaxy)", "North Bypass Rd, Vannarpettai", 10),
    ("Lakshmi Madhavan Hospital", "South Bypass Rd, Vannarpettai", 5),
    ("Aravind Eye Hospital", "Swamy Nellaiappar High Rd, Vannarpettai", 4),
    ("Dr. Agarwal's Eye Hospital", "Kokkirakulam", 3),
    ("Nellai Eye Care Institute", "Tirunelveli Town", 2),
    ("Kidney Care Centre (Subramaniam Nursing Home)", "Madurai Road", 6),
    ("Southern Heart Centre", "Madurai Rd, Udaiyarpatti", 7),
    ("Chendhur Cardiac Centre", "South Bypass Rd, Vannarpettai", 5),
    ("Muthamil Hospital", "Trivandrum Road, Palayamkottai", 6),
    ("CSI Jayaraj Annapackiam Mission Hospital", "Highground Road, Palayamkottai", 8),
    ("CSI Bellpins Indrani Chelladurai Hospital", "Tiruchendur Road, Palayamkottai", 6),
    ("Peace Health Centre", "Near New Bus Stand, South Bypass", 4),
    ("Ponra Nursing Home & Hospital", "Vasantham Nagar, New Bus Stand", 4),
    ("Kanthimadhi Nursing Home", "East Car Street, Town", 3),
    ("Arun Nursing Home", "South Car Street, Town", 3),
    ("Nivya Hospitals", "Barani Nagar, Vannarpettai", 4),
    ("Muthu Hospital", "Kulavanigarpuram", 3),
    ("Sangeetha Hospital", "Cheranmahadevi Road, Pettai", 4),
    ("Chella Suriya Hospital", "Rahmath Nagar, 4 Track Bypass", 5),
    ("Dr. Velayudhan Pillay Hospital", "Trivandrum Road, Vannarpettai", 4),
    ("Jaya Ratna Hospitals", "Kurukuthurai Road, Town", 3),
    ("Annai Velankanni Nursing Home", "Murugankurichi, Palayamkottai", 4),
    ("Santhosh Hospital", "Karaiyiruppu, Madurai Road", 3),
    ("Our Lady's Hospital", "Vinayagar Street, Palayamkottai", 3),
    ("Mangala Hospital", "Seevalaperi Road, Palayamkottai", 4),
    ("Joseph Bethel Nursing Home", "South Car Street, Town", 2),
    ("ARC International Fertility Centre", "Perumalpuram", 2),
    ("NIMS Multi Specialty Hospital", "Perumalpuram", 5),
    ("Samuel Hospital", "Tenkasi - Tirunelveli Highway", 4),
    ("Sri Sakthi Hospital", "Thalayuthu", 3),
    ("Thirunagar Poly Clinic", "Thirunagar, Palayamkottai", 2),
    ("Sudha Hospital", "Tiruchendur Road, Murugankurichi", 4),
    ("Subam Hospital", "Sankarankovil Road, Pettai", 3),
    ("St. Joseph's Leprosy & General Hospital", "Palayamkottai", 6),
    ("Aiswarya Multi Specialty Hospital", "Vannarpettai", 4),
    ("Vasan Eye & Dental Care", "North Bypass Road", 2),
    ("Govt District Headquarters Hospital", "Tenkasi Road / Melapalayam", 14),
]

# (keyword in locality, approx latitude, approx longitude)
AREA_CENTRES = [
    ("Palayamkottai", 8.7270, 77.7380),
    ("High Ground", 8.7270, 77.7380),
    ("Highground", 8.7270, 77.7380),
    ("Murugankurichi", 8.7300, 77.7300),
    ("Junction", 8.7300, 77.6960),
    ("Vannarpettai", 8.7190, 77.7100),
    ("Melapalayam", 8.7050, 77.7140),
    ("Perumalpuram", 8.6920, 77.7350),
    ("Pettai", 8.7450, 77.6850),
    ("Town", 8.7260, 77.6940),
]
DEFAULT_CENTRE = (8.7139, 77.7567)

GENERAL_DOCTORS = [
    ("Cardiology", "Dr. P. Santhiya", "MD, DM (Cardiology)", 10),
    ("General Medicine", "Dr. K. Ramesh", "MBBS, MD (Internal Med)", 14),
    ("Pediatrics", "Dr. A. Meenakshi", "MD (Pediatrics)", 13),
    ("Orthopedics", "Dr. M. Senthil Kumar", "MS (Ortho), D.Ortho", 11),
    ("Dermatology", "Dr. S. Priya", "MD (DVL)", 8),
    ("General Medicine", "Dr. M. Arumugam", "MD (Medicine)", 18),
    ("Orthopedics", "Dr. G. Sivakumar", "MS (Ortho), M.Ch", 16),
    ("Cardiology", "Dr. R. Vijay Anand", "MD, DM (Cardio), FACC", 15),
    ("Pediatrics", "Dr. V. Deepa", "DCH, DNB (Neonatology)", 9),
    ("General Medicine", "Dr. T. Kavitha", "DNB (Gen Med)", 7),
    ("Dermatology", "Dr. K. Jayanthi", "MD (Skin Specialist)", 11),
    ("Orthopedics", "Dr. B. Rajesh", "D.Ortho (Spine Specialist)", 8),
    ("Cardiology", "Dr. H. Mohamed Ibrahim", "DM (Cardiology)", 12),
    ("Pediatrics", "Dr. N. Lakshmi", "MD (Pediatrics)", 10),
]
SPECIALIST_DOCTORS = {
    "eye": [("Ophthalmology", "Dr. L. Anitha", "MS (Ophthalmology)", 12),
            ("Ophthalmology", "Dr. R. Balaji", "DO, DNB (Ophthalmology)", 9),
            ("Ophthalmology", "Dr. S. Nithya", "MS (Ophthalmology), FICO", 7)],
    "heart": [("Cardiology", "Dr. R. Vijay Anand", "MD, DM (Cardio), FACC", 15),
              ("Cardiology", "Dr. H. Mohamed Ibrahim", "DM (Cardiology)", 12),
              ("General Medicine", "Dr. K. Ramesh", "MBBS, MD (Internal Med)", 14)],
    "cardiac": None,  # alias of "heart"
    "kidney": [("Nephrology", "Dr. S. Karthikeyan", "DM (Nephrology)", 13),
               ("Nephrology", "Dr. P. Gayathri", "DNB (Nephrology)", 8),
               ("General Medicine", "Dr. M. Arumugam", "MD (Medicine)", 18)],
    "fertility": [("Gynecology", "Dr. V. Sudha", "MD, DGO (Obs & Gyn)", 14),
                  ("Gynecology", "Dr. R. Uma Maheswari", "MS (Obs & Gyn), DNB", 10),
                  ("Pediatrics", "Dr. A. Meenakshi", "MD (Pediatrics)", 13)],
}
SPECIALIST_DOCTORS["cardiac"] = SPECIALIST_DOCTORS["heart"]

DEMO_STAFF = [
    ("sugam_admin", "admin", "Admin"),
    ("sugam_doctor", "doctor", "Doctor"),
    ("sugam_nurse", "nurse", "Nurse"),
    ("sugam_reception", "receptionist", "Receptionist"),
]


def coordinates(name, area):
    lat, lng = DEFAULT_CENTRE
    for keyword, clat, clng in AREA_CENTRES:
        if keyword.lower() in area.lower():
            lat, lng = clat, clng
            break
    digest = hashlib.md5(name.encode()).digest()
    lat += ((digest[0] / 255) - 0.5) * 0.012
    lng += ((digest[1] / 255) - 0.5) * 0.012
    return round(lat, 5), round(lng, 5)


def doctors_for(index, name):
    lowered = name.lower()
    for keyword, docs in SPECIALIST_DOCTORS.items():
        if keyword in lowered:
            return docs
    n = len(GENERAL_DOCTORS)
    return [GENERAL_DOCTORS[(index * 3 + k) % n] for k in range(3)]


class Command(BaseCommand):
    help = "Seed hospitals, doctors and demo staff accounts."

    def add_arguments(self, parser):
        parser.add_argument("--staff-password", default="Demo@12345",
                            help="Password for the demo staff accounts (default: Demo@12345)")

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        first_hospital = None

        for index, (name, area, beds) in enumerate(HOSPITALS):
            lat, lng = coordinates(name, area)
            hospital, _ = Hospital.objects.get_or_create(
                name=name,
                defaults={
                    "location": area, "latitude": lat, "longitude": lng,
                    "icu_count": beds, "normal_beds_count": beds * 5,
                    "ambulance_count": max(1, beds // 5),
                },
            )
            if index == 0:
                first_hospital = hospital
            for dept, doc_name, qualification, exp in doctors_for(index, name):
                Doctor.objects.get_or_create(
                    hospital=hospital, name=doc_name,
                    defaults={
                        "department_name": dept, "qualification": qualification,
                        "years_of_experience": exp, "consultation_fee": 250,
                    },
                )

        # Demo staff accounts for the first hospital
        doctor_record = Doctor.objects.filter(hospital=first_hospital).first()
        created_users = []
        for username, role, label in DEMO_STAFF:
            user, created = User.objects.get_or_create(username=username, defaults={"first_name": label})
            if created:
                user.set_password(options["staff_password"])
                user.save()
                created_users.append(username)
            StaffProfile.objects.update_or_create(
                user=user,
                defaults={
                    "hospital": first_hospital, "role": role,
                    "doctor": doctor_record if role == "doctor" else None,
                },
            )

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {Hospital.objects.count()} hospitals and {Doctor.objects.count()} doctors."
        ))
        if created_users:
            self.stdout.write(
                f"Demo staff for '{first_hospital.name}': {', '.join(created_users)} "
                f"(password: {options['staff_password']}). Change these before any real use."
            )
        self.stdout.write("Coordinates are approximate demo values.")
