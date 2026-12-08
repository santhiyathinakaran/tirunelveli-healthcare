# Tirunelveli Healthcare - Setup

```
pip install -r requirements.txt
python manage.py makemigrations hospital   # only if Django asks
python manage.py migrate
python manage.py seed_hospitals            # 40 hospitals, doctors, all role logins (takes ~30-60 sec)
python manage.py runserver
```

* Patient booking site : http://127.0.0.1:8000/
* Staff login (with map) : http://127.0.0.1:8000/staff-login.html
* All usernames/passwords are written to **LOGIN_CREDENTIALS.csv** (project folder) after seeding.
* Super admin: `superadmin` / `SuperAdmin@2026`
* Hospital admin: `h01_admin` ... ; nurse: `h01_nurse`; receptionist: `h01_reception`; doctors: `h01_doc_...`
* Re-seed from scratch: `python manage.py seed_hospitals --reset`
* MySQL instead of SQLite: set env `USE_MYSQL=1` and `MYSQL_PASSWORD=...`

Change the default passwords (and remove FastPBKDF2PasswordHasher + DEBUG=True) before real deployment.
