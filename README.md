# Examination Management Portal (EMP)

IITM BS — Modern Application Development I project.

EMP is a Flask web app where **Admins**, **Examiners** and **Students** manage examinations end to end:
the admin sets up courses, exams and evaluation rubrics; examiners create time slots; students book them;
examiners evaluate with rubrics; the admin publishes results.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Flask (blueprints, app factory) |
| Database | SQLite via Flask-SQLAlchemy (tables created programmatically) |
| Auth | Flask-Login (sessions, role-based access) |
| Forms / validation | Flask-WTF + WTForms (server-side validation, CSRF protection) |
| Frontend | Jinja2, HTML, CSS, Bootstrap 5 (CSS only) |


---

## Setup & Run

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Linux/macOS: source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create .env (copy .env.example and edit values)

# 4. Run
python run.py

# 5. Create Student, Teachers 
python seed_user.py
```

Open **http://127.0.0.1:5000**.

On first run, `db.create_all()` creates the SQLite database in `instance/` and `seed.py` creates the admin account from `.env`.
No manual DB creation is involved. To start fresh, stop the app and delete the `.db` file in `instance/`.

### `.env`

```env
FLASK_APP=run.py
FLASK_DEBUG=1
SECRET_KEY=change-this-to-a-long-random-string
DATABASE_URL=sqlite:///emp.db

ADMIN_NAME=Administrator
ADMIN_EMAIL=admin@iitm.ac.in
ADMIN_PASSWORD=Admin@12345
```

`config.py` refuses to start with any non-SQLite database URL.

---

## Roles & Email Rules

| Role | How the account is created | Email must end with |
|---|---|---|
| Admin | Seeded automatically from `.env` (no registration) | `iitm.ac.in` |
| Examiner | Self-registration (needs admin approval) or added by admin (pre-approved) | `iitm.ac.in` (student domain rejected) |
| Student | Self-registration | `.study.iitm.ac.in` (e.g. `23f1000001@ds.study.iitm.ac.in`) |

Emails are checked twice: HTML5 `type="email"` + `pattern` in the browser, and WTForms validators on the server (the real enforcement).
Passwords need at least 8 characters with a letter and a digit, and are stored as Werkzeug hashes.

---

## How It Works — End-to-End Flow

```
Admin                    Examiner                  Student
─────                    ────────                  ───────
Create course
Create exam (Draft)
 + timeline dates
 + assign examiners
Add rubric criteria
Open Slot Creation ───▶  Create slots
                         (within window)
Open Student Booking ─────────────────────────▶   Browse / search exams
                                                   Book a slot / cancel
Close Booking
                         Evaluate booked students
                         (rubric marks + remarks)
Publish Results ──────────────────────────────▶   View results & scorecard
Mark Completed
```

### Examination status lifecycle

```
Draft ──open_slots──▶ Slot Creation ──close_slots──▶ Closed
                           │                           │
                           └──────open_booking─────────┤
                                                       ▼
                       Closed ◀──close_booking── Booking Open
                         │
                      complete ──▶ Completed
```

A window is **live** only when the admin's status toggle allows it **and** today falls within the configured dates
(`Exam.slot_creation_active()` / `Exam.booking_active()`).

---

## Features by Role

### Admin
- **Dashboard:** totals for courses, exams, examiners, students, slots, bookings, plus pending examiner approvals and recent bookings.
- **Courses:** create, edit, activate/deactivate, delete (courses with exams are marked Inactive instead of deleted).
- **Examinations:** create/edit with timeline dates and assigned examiners. Delete is a soft delete (archive) when bookings exist, with restore.
- **Rubrics:** criteria with max marks; weightage is auto-calculated as % of exam marks. The total must equal the exam's maximum marks before booking can open. Rubrics lock once any evaluation exists.
- **Status controls:** open/close slot creation, open/close booking, mark completed, publish/unpublish results.
- **Examiners:** add (pre-approved), approve, reject, deactivate, reactivate. Deactivation sets `user.active = False`, which blocks login and ends existing sessions.
- **Slots and bookings:** view all with filters, see each booking's full activity log.
- **Reschedule booking:** move a student to another slot of the same exam (atomic seat update on both slots, reason logged).
- **Change examiner:** reassign a slot to another approved examiner (clash check, auto-assignment to the exam, logged per booking).
- **Global search:** students, examiners, exams, courses and bookings by name, email, roll number, course code, or ID (`12`, `EXM0003`, `BK15`).

### Examiner
- Registers, then waits on an "approval pending" page until the admin approves.
- **Dashboard:** assigned exams, slots created, students booked, pending evaluations, upcoming slots.
- **Slots:** create, edit or remove only while slot creation is live and before any student books the slot.
- **Booked students:** per slot and across all slots, with search and filters.
- **Evaluations:** rubric-based marks (0 to each criterion's max) plus remarks, only for students in their own slots and only after the slot has started. Editable until results are published.

### Student
- **Dashboard:** available exams and slots, upcoming exams, booked slots, published results.
- **Examinations:** search by exam, course code or name, and filter by course, type, or open-for-booking.
- **Book / cancel:** book any available slot while booking is open; cancel before the booking deadline.
- **My Schedule, History:** active bookings, and the full history including cancelled bookings and activity (booked, cancelled, rescheduled, examiner changed, evaluated).
- **Results:** marks, per-criterion scores and examiner remarks, shown only after the admin publishes. Printable scorecard (browser Print → Save as PDF).
- **Profile:** edit name and phone, change password.

---

## Business Rules Enforced

| Rule | How it is enforced |
|---|---|
| Examiners create slots only in the slot creation period | Status + date check in `Exam.slot_creation_active()` |
| Students book only in the booking period | Status + date check in `Exam.booking_active()` |
| No overbooking | Atomic `UPDATE … SET available_seats = available_seats - 1 WHERE available_seats > 0` plus a DB CHECK constraint |
| Auto-close a full slot | `ExamSlot.refresh_status()` sets the slot to Full, and back to Available when a seat frees up |
| No duplicate booking for the same exam | Code check plus a partial unique index on `(student_id, exam_id) WHERE status != 'Cancelled'` |
| Examiners evaluate only their own students | Slot ownership check on every evaluation request (403 otherwise) |
| No overlapping examiner slots | Time-overlap query on create, edit, and examiner change |
| Slot length is at least the exam duration | Validated on slot create and edit |
| Complete booking history | Bookings are never deleted (cancel only), and every action is written to `BookingLog` |
| Historical data preserved | Soft delete for exams; courses with exams are deactivated instead of deleted |
| Role-based access | Blueprint-level `before_request` guards (`role_required`, `approved_examiner_required`) |

---

## Database Schema

| Table | Purpose |
|---|---|
| `users` | Login accounts (`role` = admin / examiner / student, `active` flag) |
| `examiner_profiles` | Contact, department, designation, status (Pending / Approved / Deactivated) |
| `student_profiles` | Roll number, phone |
| `courses` | Code, name, description, credits, status |
| `exams` | Course, type, duration, max marks, 4 timeline dates, status, `results_published`, `is_deleted` |
| `exam_examiners` | Many-to-many: examiners assigned to exams |
| `rubrics` | Criterion name, max marks, weightage, description |
| `exam_slots` | Exam, examiner, date, start/end time, capacity, available seats, venue, status |
| `bookings` | Student, slot, exam, status (Booked / Cancelled / Completed), timestamps |
| `booking_logs` | Audit trail: action, from/to slot, performed by, note |
| `evaluations` | One per booking: total marks, remarks, examiner, timestamp |
| `evaluation_scores` | Marks per rubric criterion |

SQLite foreign keys are enforced via `PRAGMA foreign_keys=ON`.

---

## Project Structure

```
MAD_I_Project/
├── run.py                 # entry point
├── config.py              # loads .env, SQLite-only guard
├── requirements.txt
├── .env / .env.example
└── app/
    ├── __init__.py        # app factory, blueprints, error handlers, create_all + seed
    ├── extensions.py      # db, login_manager, csrf
    ├── models.py          # all models + window/status helpers
    ├── decorators.py      # role_required, approved_examiner_required
    ├── utils.py           # IITM email validators
    ├── seed.py            # pre-existing admin
    ├── blueprints/
    │   ├── auth/          # login, logout, registration, pending approval
    │   ├── admin/         # courses, exams, rubrics, examiners, slots, bookings, search
    │   ├── examiner/      # dashboard, slots, booked students, evaluations
    │   └── student/       # exams, booking, schedule, history, results, profile
    ├── templates/         # base.html, _macros.html, per-role folders, errors/
    └── static/css/custom.css
```

---

## Quick Demo Script

1. Log in as **admin** (credentials from `.env`) and create a course.
2. Register an **examiner** (`name@cse.iitm.ac.in`), then approve them as admin.
3. As admin, create an exam with slot creation dates that include today, assign the examiner, add rubric criteria totalling the max marks, and click **Open Slot Creation**.
4. As the examiner, create one or more slots.
5. As admin, click **Open Student Booking** (the booking dates must include today).
6. Register a **student** (`23f1000001@ds.study.iitm.ac.in`), then book a slot. Try booking a second slot for the same exam (blocked), and try a full slot (blocked).
7. As admin, open **Bookings** and show **Reschedule** and **Change Examiner**, then open the booking's activity log.
8. Once the slot time has passed, evaluate the student as the examiner.
9. As admin, close booking and **Publish Results**. As the student, view the results and scorecard.

**Tip:** use a normal window plus an incognito window, or two browsers, to stay logged in as two roles at once.