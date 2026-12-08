"""Shared helpers: default departments/doctors and staff-account creation."""
import re
from django.contrib.auth.models import User
from .models import Doctor, StaffProfile

DEPARTMENTS = {
    "Cardiology": [("Dr. P. Santhiya", "MD, DM (Cardiology)", 10, "Female"), ("Dr. R. Vijay Anand", "MD, DM (Cardio), FACC", 15, "Male"), ("Dr. H. Mohamed Ibrahim", "DM (Cardiology)", 12, "Male")],
    "Orthopedics": [("Dr. M. Senthil Kumar", "MS (Ortho), D.Ortho", 11, "Male"), ("Dr. G. Sivakumar", "MS (Ortho), M.Ch", 16, "Male"), ("Dr. B. Rajesh", "D.Ortho (Spine)", 8, "Male")],
    "General Medicine": [("Dr. K. Ramesh", "MBBS, MD (Internal Med)", 14, "Male"), ("Dr. M. Arumugam", "MD (Medicine)", 18, "Male"), ("Dr. T. Kavitha", "DNB (Gen Med)", 7, "Female")],
    "Pediatrics": [("Dr. A. Meenakshi", "MD (Pediatrics)", 13, "Female"), ("Dr. V. Deepa", "DCH, DNB (Neonatology)", 9, "Female"), ("Dr. S. Vignesh", "MD (Pediatrics)", 5, "Male")],
    "Dermatology": [("Dr. S. Priya", "MD (DVL)", 8, "Female"), ("Dr. K. Jayanthi", "MD (Skin Specialist)", 11, "Female"), ("Dr. N. Divya", "MD (DVL)", 6, "Female")],
}
SLOTS = ["09:00 AM - 10:00 AM", "10:00 AM - 11:00 AM", "11:00 AM - 12:00 PM",
         "04:00 PM - 05:00 PM", "05:00 PM - 06:00 PM", "06:00 PM - 07:00 PM"]


def hospital_code(hospital):
    return "h%02d" % hospital.id


def make_user(username, password, role, hospital=None, doctor=None, display_name=""):
    user = User.objects.create_user(username=username, password=password)
    user.is_staff = False
    user.save()
    StaffProfile.objects.create(user=user, role=role, hospital=hospital, doctor=doctor,
                                display_name=display_name or username)
    return user


def create_doctor_with_login(hospital, name, dept, qual, exp, gender, number, fee=250):
    """Creates a Doctor and a doctor login. Returns (doctor, username, password)."""
    doc = Doctor.objects.create(hospital=hospital, name=name, department_name=dept, qualification=qual,
                                years_of_experience=exp, gender=gender, doctor_number=number,
                                consultation_fee=fee)
    base = re.sub(r"[^a-z]", "", name.lower().replace("dr.", ""))[:10] or "doc"
    username = "%s_doc_%s%d" % (hospital_code(hospital), base, doc.id)
    password = "Doc@%s%d" % (hospital_code(hospital), doc.id)
    make_user(username, password, "doctor", hospital, doc, name)
    return doc, username, password


def populate_hospital(hospital, doctors_per_dept=2, seed=0):
    """Default departments, 2+ doctors each, admin + nurse + receptionist logins.
    Returns a list of (role, hospital, display, username, password)."""
    creds = []
    code = hospital_code(hospital)
    admin_pw = "Admin@%s#%d" % (code, 1000 + hospital.id * 7)
    make_user("%s_admin" % code, admin_pw, "hospital_admin", hospital, display_name="%s Admin" % hospital.name)
    creds.append(("Hospital Admin", hospital.name, "", "%s_admin" % code, admin_pw))
    nurse_pw = "Nurse@%s#%d" % (code, 2000 + hospital.id * 7)
    make_user("%s_nurse" % code, nurse_pw, "nurse", hospital, display_name="Head Nurse")
    creds.append(("Nurse", hospital.name, "Head Nurse", "%s_nurse" % code, nurse_pw))
    rec_pw = "Recep@%s#%d" % (code, 3000 + hospital.id * 7)
    make_user("%s_reception" % code, rec_pw, "receptionist", hospital, display_name="Front Desk")
    creds.append(("Receptionist", hospital.name, "Front Desk", "%s_reception" % code, rec_pw))
    for dept, docs in DEPARTMENTS.items():
        for i in range(doctors_per_dept):
            name, qual, exp, gender = docs[(i + seed) % len(docs)]
            d, u, p = create_doctor_with_login(hospital, name, dept, qual, max(3, exp + (seed % 4) - 1), gender,
                                                "98430%05d" % (hospital.id * 100 + i))
            creds.append(("Doctor", hospital.name, "%s (%s)" % (d.name, dept), u, p))
    return creds
