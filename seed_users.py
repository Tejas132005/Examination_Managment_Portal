"""
Create demo users: 5 examiners (approved) and 11 students.

Run from the project root (venv active):
    python seed_users.py

Safe to run multiple times: existing emails are skipped.
"""
from app import create_app
from app.extensions import db
from app.models import User, ExaminerProfile, StudentProfile, utcnow
from app.utils import is_valid_staff_email, is_valid_student_email

PASSWORD = "test1234"   # same password for every demo user

EXAMINERS = [
    # name, email, contact, department, designation
    ("Dr. Ananya Rao",    "ananya.rao@cse.iitm.ac.in",   "9840011001", "Computer Science",      "Associate Professor"),
    ("Dr. Vikram Iyer",   "vikram.iyer@cse.iitm.ac.in",  "9840011002", "Computer Science",      "Assistant Professor"),
    ("Dr. Meera Nair",    "meera.nair@ds.iitm.ac.in",    "9840011003", "Data Science",          "Professor"),
    ("Dr. Rahul Menon",   "rahul.menon@ee.iitm.ac.in",   "9840011004", "Electrical Engineering", "Assistant Professor"),
    ("Dr. Kavita Sharma", "kavita.sharma@ma.iitm.ac.in", "9840011005", "Mathematics",           "Associate Professor"),
]

STUDENTS = [
    # name, roll number, phone  (email = <roll>@ds.study.iitm.ac.in)
    ("Aarav Patel",     "23F1000001", "9000000001"),
    ("Diya Krishnan",   "23F1000002", "9000000002"),
    ("Rohan Gupta",     "23F1000003", "9000000003"),
    ("Sneha Reddy",     "23F1000004", "9000000004"),
    ("Arjun Verma",     "23F1000005", "9000000005"),
    ("Ishita Singh",    "23F1000006", "9000000006"),
    ("Karthik Subram",  "23F1000007", "9000000007"),
    ("Priya Das",       "23F1000008", "9000000008"),
    ("Aditya Joshi",    "23F1000009", "9000000009"),
    ("Neha Kulkarni",   "23F1000010", "9000000010"),
    ("Siddharth Bose",  "23F1000011", "9000000011"),
]


def seed():
    created_ex = created_st = skipped = 0

    for name, email, contact, dept, desig in EXAMINERS:
        email = email.lower()
        assert is_valid_staff_email(email), f"Invalid examiner email: {email}"
        if User.query.filter_by(email=email).first():
            skipped += 1
            continue
        user = User(name=name, email=email, role="examiner")
        user.set_password(PASSWORD)
        user.examiner_profile = ExaminerProfile(contact=contact, department=dept, designation=desig,
                                                status="Approved", approved_at=utcnow())
        db.session.add(user)
        created_ex += 1

    for name, roll, phone in STUDENTS:
        email = f"{roll.lower()}@ds.study.iitm.ac.in"
        assert is_valid_student_email(email), f"Invalid student email: {email}"
        if (User.query.filter_by(email=email).first()
                or StudentProfile.query.filter_by(roll_number=roll).first()):
            skipped += 1
            continue
        user = User(name=name, email=email, role="student")
        user.set_password(PASSWORD)
        user.student_profile = StudentProfile(roll_number=roll, phone=phone)
        db.session.add(user)
        created_st += 1

    db.session.commit()
    print(f"Examiners created: {created_ex}")
    print(f"Students created:  {created_st}")
    print(f"Skipped (already exist): {skipped}")
    print(f"Password for all demo users: {PASSWORD}")


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        seed()