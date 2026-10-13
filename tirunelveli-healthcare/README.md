# Tirunelveli Healthcare: Smart OPD, Pre-Booking & Telehealth Platform

A full-stack Django web application that connects **40 Tirunelveli hospitals** with patients. Patients can find doctors, book OPD tokens, track their queue position, join a video consultation and request an emergency ambulance. Hospital staff manage the live queue, bed availability, doctor status and ambulance dispatch from a role-based portal. All data is stored in the database and shared between users and devices.

## Features

**Patients**
- Select a hospital (40 facilities) and a medical department: doctors appear only after both are chosen, with live bed and ambulance counts and doctor status (Available / In Surgery / On Leave). No map or location is shown here; location is used only for the ambulance
- Book an **Instant OPD token** (today), an **Advance pre-booking** (tomorrow to 7 days, time slots) or a **pre-booked Video Consult** (Jitsi / WebRTC link available on the appointment day via *Start Booked Video Call*)
- Live token tracking with queue position and estimated waiting time; **Cancel Booking** with Token ID and the booking mobile number
- **Emergency SOS flow (Tamil voice):** spoken warning *"அவசர உதவி கோரப்பட்டுள்ளது. தெரியாமல் அழுத்தியிருந்தால் கேன்சல் பண்ணுங்க."* with a 10-second countdown and Cancel button, then GPS location and problem selection (chest pain, accident, stroke, breathlessness). Tamil first-aid advice is spoken, the nearest hospital with an available ambulance is assigned, and the tracking screen shows status, vehicle number, ETA and an estimated ambulance position on the map. The patient can cancel until the hospital dispatches
- **First-aid side widget:** a small always-playing panel on the right (a YouTube / video file you configure, or built-in animated Tamil accident first-aid steps)
- **AI voice assistant** (Tamil, Tanglish or English; typed or spoken). With an Anthropic API key it answers any hospital or health question using live data from the database; without a key a rule-based fallback answers common questions

**Hospital staff** (login required, scoped to their own hospital)
- Role-based access: Admin, Doctor, Nurse, Receptionist
- Live patient queue with permitted status changes per role (Start, Complete, Cancel)
- Nurses / admins update ICU, general bed and ambulance counts, visible to patients instantly
- Doctors / admins update doctor availability
- Emergency request list showing the patient's problem and location link, with Dispatch (enter the vehicle number) / Complete actions; ambulance count adjusts automatically and cancelled requests disappear

**Engineering**
- Django REST-style JSON APIs with server-side validation and role checks
- CSRF protection, session authentication, login lockout after 5 failed attempts, open-redirect protection
- Race-safe updates with database transactions and row locks
- Credentials and secrets read from environment variables, nothing hardcoded
- SQLite by default, MySQL supported
- Automated test suite (bookings, queue logic, permissions, SOS, login security, seeding)

## Tech Stack

Python, Django, MySQL / SQLite, HTML5, CSS3, JavaScript (fetch API), Leaflet (OpenStreetMap), Jitsi Meet (WebRTC)

## Project Structure

```
tirunelveli-healthcare/
├── manage.py
├── requirements.txt
├── .env.example
├── tirunelveli_healthcare/      # settings, root urls
├── hospital/
│   ├── models.py                # Hospital, Doctor, Appointment, StaffProfile, AmbulanceRequest
│   ├── views.py                 # pages + patient APIs + staff APIs
│   ├── urls.py
│   ├── tests.py
│   └── management/commands/seed_data.py
└── templates/hospital/          # patient, token, staff login, staff portal
```

## Setup

```bash
git clone https://github.com/santhiyathinakaran/tirunelveli-healthcare.git
cd tirunelveli-healthcare

python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # macOS / Linux

pip install -r requirements.txt

copy .env.example .env           # Windows   (cp .env.example .env on macOS / Linux)
# Open .env and set DJANGO_SECRET_KEY (instructions are inside the file)

python manage.py makemigrations hospital
python manage.py migrate        # run both commands again after pulling model changes
python manage.py seed_data
python manage.py runserver
```

Open **http://127.0.0.1:8000**

### Demo staff accounts (created by `seed_data`)

| Username | Role |
|---|---|
| `sugam_admin` | Admin |
| `sugam_doctor` | Doctor (Dr. P. Santhiya) |
| `sugam_nurse` | Nurse |
| `sugam_reception` | Receptionist |

Default demo password is `Demo@12345`. Use `python manage.py seed_data --staff-password "YourPassword"` to choose your own. Staff login: **http://127.0.0.1:8000/staff/login/**. Create additional staff or a superuser from the Django admin (`python manage.py createsuperuser`, then `/admin/`).

### Optional: enable the AI assistant and the first-aid video

Add these to `.env` (see `.env.example`):

```
ANTHROPIC_API_KEY=your_key      # from console.anthropic.com
FIRST_AID_VIDEO_URL=https://www.youtube.com/watch?v=VIDEO_ID
```

The AI answers use the live beds, doctors, status and fees from your database. The key stays on the server and is never sent to the browser. Requests are limited per IP (`AI_REQUESTS_PER_10_MIN`).

### Using MySQL

Install `mysqlclient`, create an empty database, then set in `.env`:

```
DB_ENGINE=mysql
DB_NAME=tirunelveli_healthcare
DB_USER=root
DB_PASSWORD=your_mysql_password
```

### Run the tests

```bash
python manage.py test
```

## API Overview

| Method | Route | Access | Description |
|---|---|---|---|
| GET | `/api/hospital-list/` | Public | Hospital names for the dropdown |
| GET | `/api/hospitals/?hospital=&dept=` | Public | Doctors, beds and ambulances of the selected hospital (empty until a selection is made) |
| POST | `/api/book/` | Public | Book instant / pre-book / virtual token |
| GET | `/api/token/<token>/` | Public | Status, queue position, estimated wait |
| POST | `/api/token/<token>/cancel/` | Public (phone verified) | Cancel own waiting appointment |
| POST | `/api/sos/` | Public | Request nearest available ambulance (returns a secret key) |
| GET | `/api/sos/<id>/?key=` | Requester | Status, vehicle number, ETA, coordinates |
| POST | `/api/sos/<id>/cancel/` | Requester | Cancel until the hospital dispatches |
| POST | `/api/chat/` | Public | AI assistant (Claude with live data, rule-based fallback) |
| GET | `/api/staff/queue/` | Staff | Today's queue for own hospital |
| POST | `/api/staff/appointments/<id>/status/` | Role based | Start / complete / cancel |
| GET/POST | `/api/staff/beds/` | Nurse, Admin (write) | ICU, general beds, ambulances |
| POST | `/api/staff/doctors/<id>/status/` | Doctor (self), Admin | Doctor availability |
| POST | `/api/staff/sos/<id>/dispatch/` and `/complete/` | Admin, Nurse, Receptionist | Ambulance dispatch |

## Notes and Limitations

- **Payments are simulated.** Booking records a demo payment; no real payment gateway is connected.
- Hospital coordinates in the seed data are **approximate demo values**.
- Video calls use the public Jitsi Meet service.
- The ambulance position on the tracking map is **estimated from the ETA** after dispatch; there is no GPS device on the vehicle.
- Spoken Tamil needs a Tamil voice in the browser / OS (Microsoft Edge includes one; on Windows you can add it under Settings > Time & language > Speech). If none is found the page shows how to install it, and `/voice-test/` lists the voices of your browser and plays a Tamil sentence. Voice input works in Chrome and Edge.
- The AI assistant gives general health information only: no diagnosis, prescriptions or dosages.
- Estimated waiting time = patients ahead × average consultation time (`AVG_CONSULT_MINUTES`).

## Author

**Santhiya P**: Full Stack Developer (Python | React.js | MySQL)
[LinkedIn](https://www.linkedin.com/in/santhiyathinakaran) | [GitHub](https://github.com/santhiyathinakaran)
