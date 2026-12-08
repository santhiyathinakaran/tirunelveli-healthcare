import csv
import random
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from hospital.models import Appointment, Doctor, Hospital, StaffProfile
from hospital.services import SLOTS, make_user, populate_hospital

# (name, area, lat, lng, icu, beds) - coordinates are approximate area centres in Tirunelveli
HOSPITALS = [
    ("Sugam Health Centre", "Perumal South Car St, Junction", 8.7289, 77.6948, 8, 60),
    ("Tirunelveli Medical College Hospital (TVMCH)", "High Ground, Palayamkottai", 8.7120, 77.7550, 45, 1200),
    ("Shifa Hospitals", "Meenakshipuram, Junction", 8.7261, 77.7013, 20, 150),
    ("Kauvery Hospital (Formerly Galaxy)", "North Bypass Rd, Vannarpettai", 8.7405, 77.7134, 25, 180),
    ("Lakshmi Madhavan Hospital", "South Bypass Rd, Vannarpettai", 8.7183, 77.7226, 10, 70),
    ("Aravind Eye Hospital", "Swamy Nellaiappar High Rd, Vannarpettai", 8.7352, 77.7098, 4, 80),
    ("Dr. Agarwal's Eye Hospital", "Kokkirakulam", 8.7430, 77.7010, 3, 40),
    ("Nellai Eye Care Institute", "Tirunelveli Town", 8.7260, 77.6850, 2, 30),
    ("Kidney Care Centre (Subramaniam Nursing Home)", "Madurai Road", 8.7510, 77.7020, 6, 60),
    ("Southern Heart Centre", "Madurai Rd, Udaiyarpatti", 8.7640, 77.7060, 14, 90),
    ("Chendhur Cardiac Centre", "South Bypass Rd, Vannarpettai", 8.7150, 77.7280, 12, 70),
    ("Muthamil Hospital", "Trivandrum Road, Palayamkottai", 8.7088, 77.7410, 8, 60),
    ("CSI Jayaraj Annapackiam Mission Hospital", "Highground Road, Palayamkottai", 8.7140, 77.7500, 10, 120),
    ("CSI Bellpins Indrani Chelladurai Hospital", "Tiruchendur Road, Palayamkottai", 8.7010, 77.7490, 8, 100),
    ("Peace Health Centre", "Near New Bus Stand, South Bypass", 8.7170, 77.7330, 5, 50),
    ("Ponra Nursing Home & Hospital", "Vasantham Nagar, New Bus Stand", 8.7200, 77.7360, 4, 40),
    ("Kanthimadhi Nursing Home", "East Car Street, Town", 8.7310, 77.6900, 3, 30),
    ("Arun Nursing Home", "South Car Street, Town", 8.7290, 77.6890, 3, 30),
    ("Nivya Hospitals", "Barani Nagar, Vannarpettai", 8.7330, 77.7160, 4, 40),
    ("Muthu Hospital", "Kulavanigarpuram", 8.7450, 77.6930, 3, 35),
    ("Sangeetha Hospital", "Cheranmahadevi Road, Pettai", 8.7480, 77.7240, 4, 40),
    ("Chella Suriya Hospital", "Rahmath Nagar, 4 Track Bypass", 8.7090, 77.7150, 5, 45),
    ("Dr. Velayudhan Pillay Hospital", "Trivandrum Road, Vannarpettai", 8.7130, 77.7240, 4, 40),
    ("Jaya Ratna Hospitals", "Kurukuthurai Road, Town", 8.7320, 77.6840, 3, 30),
    ("Annai Velankanni Nursing Home", "Murugankurichi, Palayamkottai", 8.7230, 77.7440, 4, 35),
    ("Santhosh Hospital", "Karaiyiruppu, Madurai Road", 8.7580, 77.7010, 3, 30),
    ("Our Lady's Hospital", "Vinayagar Street, Palayamkottai", 8.7180, 77.7470, 3, 30),
    ("Mangala Hospital", "Seevalaperi Road, Palayamkottai", 8.7060, 77.7580, 4, 40),
    ("Joseph Bethel Nursing Home", "South Car Street, Town", 8.7280, 77.6870, 2, 25),
    ("ARC International Fertility Centre", "Perumalpuram", 8.7380, 77.7300, 2, 20),
    ("NIMS Multi Specialty Hospital", "Perumalpuram", 8.7360, 77.7320, 8, 80),
    ("Samuel Hospital", "Tenkasi - Tirunelveli Highway", 8.7550, 77.6700, 4, 40),
    ("Sri Sakthi Hospital", "Thalayuthu", 8.7810, 77.7330, 3, 30),
    ("Thirunagar Poly Clinic", "Thirunagar, Palayamkottai", 8.7040, 77.7370, 2, 15),
    ("Sudha Hospital", "Tiruchendur Road, Murugankurichi", 8.7120, 77.7470, 4, 40),
    ("Subam Hospital", "Sankarankovil Road, Pettai", 8.7520, 77.7190, 3, 30),
    ("St. Joseph's Leprosy & General Hospital", "Palayamkottai", 8.7160, 77.7580, 6, 90),
    ("Aiswarya Multi Specialty Hospital", "Vannarpettai", 8.7370, 77.7110, 4, 50),
    ("Vasan Eye & Dental Care", "North Bypass Road", 8.7420, 77.7190, 2, 20),
    ("Govt District Headquarters Hospital", "Tenkasi Road / Melapalayam", 8.7080, 77.6820, 14, 300),
]
assert len(HOSPITALS) == 40


class Command(BaseCommand):
    help = "Seeds 40 Tirunelveli hospitals, doctors, role logins and demo appointments."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing hospitals/staff first")
        parser.add_argument("--no-demo", action="store_true", help="Skip demo appointments")

    def handle(self, *args, **opts):
        if opts["reset"]:
            User.objects.filter(staff__isnull=False).delete()
            Hospital.objects.all().delete()
        if Hospital.objects.exists():
            self.stdout.write(self.style.WARNING("Hospitals already exist. Use --reset to rebuild."))
            return

        rows = []
        sa_pw = "SuperAdmin@2026"
        make_user("superadmin", sa_pw, "super_admin", display_name="District Super Admin")
        rows.append(("Super Admin", "ALL 40 HOSPITALS", "District Super Admin", "superadmin", sa_pw))

        for idx, (name, area, lat, lng, icu, beds) in enumerate(HOSPITALS):
            h = Hospital.objects.create(name=name, location="%s, Tirunelveli" % area, latitude=lat, longitude=lng,
                                        icu_count=icu, normal_beds_count=beds, ambulance_count=max(1, icu // 5),
                                        contact_number="0462-25%05d" % (10000 + idx * 37))
            rows.extend(populate_hospital(h, doctors_per_dept=2, seed=idx))
            self.stdout.write("  + %s" % name)

        if not opts["no_demo"]:
            self.demo_appointments()

        out = Path(settings.BASE_DIR) / "LOGIN_CREDENTIALS.csv"
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Role", "Hospital", "Person", "Username", "Password"])
            w.writerows(rows)
        self.stdout.write(self.style.SUCCESS("Done. %d logins written to %s" % (len(rows), out)))

    def demo_appointments(self):
        random.seed(7)
        names = ["Ramesh", "Kavya", "Arun", "Meena", "Suresh", "Divya", "Karthik", "Lakshmi", "Murugan", "Priya",
                 "Selvam", "Anitha", "Ganesh", "Revathi", "Vimal", "Saranya"]
        today = timezone.localdate()
        n = 0
        for doc in Doctor.objects.select_related("hospital"):
            for back in range(0, 7):
                day = today - timedelta(days=back)
                for _ in range(random.randint(1, 4) if back else random.randint(2, 5)):
                    status = "Completed" if back else random.choice(["Booked", "Booked", "Waiting", "Completed", "In Consultation"])
                    if back == 0 and status == "In Consultation" and Appointment.objects.filter(doctor=doc, appointment_date=day, status="In Consultation").exists():
                        status = "Waiting"
                    Appointment.objects.create(
                        token_id="TK-%d" % (100000 + n), hospital=doc.hospital, doctor=doc, department=doc.department_name,
                        patient_name=random.choice(names), patient_age=random.randint(5, 80),
                        patient_phone="9%09d" % random.randint(0, 999999999), mode=random.choice(["instant", "prebook"]),
                        status=status, appointment_date=day, slot_time=random.choice(SLOTS), is_fee_paid=True)
                    n += 1
        self.stdout.write("  demo appointments: %d" % n)
