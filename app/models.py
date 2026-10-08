from datetime import datetime, timezone, date

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from .extensions import db, login_manager


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ───────────────────────── Users ─────────────────────────
class User(UserMixin, db.Model):
    __tablename__ = "users"
    ROLES = ("admin", "examiner", "student")

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, index=True)
    active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    examiner_profile = db.relationship("ExaminerProfile", back_populates="user",
                                       uselist=False, cascade="all, delete-orphan")
    student_profile = db.relationship("StudentProfile", back_populates="user",
                                      uselist=False, cascade="all, delete-orphan")

    __table_args__ = (db.CheckConstraint("role IN ('admin','examiner','student')", name="ck_user_role"),)

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

    @property
    def is_active(self):  # Flask-Login hook
        return self.active

    @property
    def is_admin(self):
        return self.role == "admin"

    @property
    def is_examiner(self):
        return self.role == "examiner"

    @property
    def is_student(self):
        return self.role == "student"


class ExaminerProfile(db.Model):
    __tablename__ = "examiner_profiles"
    STATUSES = ("Pending", "Approved", "Deactivated")

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    contact = db.Column(db.String(20))
    department = db.Column(db.String(100))
    designation = db.Column(db.String(100))
    status = db.Column(db.String(20), default="Pending", nullable=False, index=True)
    approved_at = db.Column(db.DateTime)

    user = db.relationship("User", back_populates="examiner_profile")
    slots = db.relationship("ExamSlot", back_populates="examiner")

    @property
    def display_id(self):
        return f"EXM{self.id:04d}"

    @property
    def is_approved(self):
        return self.status == "Approved"


class StudentProfile(db.Model):
    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=False)
    roll_number = db.Column(db.String(30), unique=True, index=True)
    phone = db.Column(db.String(20))

    user = db.relationship("User", back_populates="student_profile")
    bookings = db.relationship("Booking", back_populates="student")

    @property
    def display_id(self):
        return self.roll_number or f"STU{self.id:04d}"


# ───────────────────────── Courses & Exams ─────────────────────────
class Course(db.Model):
    __tablename__ = "courses"
    STATUSES = ("Active", "Inactive")

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    credits = db.Column(db.Integer, default=4)
    status = db.Column(db.String(20), default="Active", nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    exams = db.relationship("Exam", back_populates="course")


# Admin assigns examiners to an exam
exam_examiners = db.Table(
    "exam_examiners",
    db.Column("exam_id", db.Integer, db.ForeignKey("exams.id"), primary_key=True),
    db.Column("examiner_id", db.Integer, db.ForeignKey("examiner_profiles.id"), primary_key=True),
)


class Exam(db.Model):
    __tablename__ = "exams"
    TYPES = ("Viva", "Practical", "Project Demo", "Assessment")
    STATUSES = ("Draft", "Slot Creation", "Booking Open", "Closed", "Completed")

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    name = db.Column(db.String(150), nullable=False)
    exam_type = db.Column(db.String(30), nullable=False)
    description = db.Column(db.Text)
    duration_minutes = db.Column(db.Integer, nullable=False)
    max_marks = db.Column(db.Integer, nullable=False)

    slot_creation_start = db.Column(db.Date, nullable=False)
    slot_creation_end = db.Column(db.Date, nullable=False)
    booking_start = db.Column(db.Date, nullable=False)
    booking_end = db.Column(db.Date, nullable=False)

    status = db.Column(db.String(20), default="Draft", nullable=False, index=True)
    results_published = db.Column(db.Boolean, default=False, nullable=False)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)  # soft delete keeps history
    created_at = db.Column(db.DateTime, default=utcnow)

    course = db.relationship("Course", back_populates="exams")
    rubrics = db.relationship("Rubric", back_populates="exam", cascade="all, delete-orphan")
    slots = db.relationship("ExamSlot", back_populates="exam")
    bookings = db.relationship("Booking", back_populates="exam")
    examiners = db.relationship("ExaminerProfile", secondary=exam_examiners, backref="exams")

    __table_args__ = (
        db.CheckConstraint("duration_minutes > 0", name="ck_exam_duration"),
        db.CheckConstraint("max_marks > 0", name="ck_exam_marks"),
    )

    # Window checks: admin status toggle AND date range must both allow it
    def slot_creation_active(self, today: date = None):
        today = today or date.today()
        return self.status == "Slot Creation" and self.slot_creation_start <= today <= self.slot_creation_end

    def booking_active(self, today: date = None):
        today = today or date.today()
        return self.status == "Booking Open" and self.booking_start <= today <= self.booking_end


class Rubric(db.Model):
    __tablename__ = "rubrics"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id"), nullable=False)
    criterion_name = db.Column(db.String(150), nullable=False)
    max_marks = db.Column(db.Float, nullable=False)
    weightage = db.Column(db.Float, default=1.0)
    description = db.Column(db.Text)

    exam = db.relationship("Exam", back_populates="rubrics")

    __table_args__ = (db.CheckConstraint("max_marks > 0", name="ck_rubric_marks"),)


# ───────────────────────── Slots & Bookings ─────────────────────────
class ExamSlot(db.Model):
    __tablename__ = "exam_slots"
    STATUSES = ("Available", "Full", "Cancelled", "Completed")

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id"), nullable=False, index=True)
    examiner_id = db.Column(db.Integer, db.ForeignKey("examiner_profiles.id"), nullable=False, index=True)
    date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    capacity = db.Column(db.Integer, nullable=False, default=1)
    available_seats = db.Column(db.Integer, nullable=False, default=1)
    venue = db.Column(db.String(150))
    status = db.Column(db.String(20), default="Available", nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    exam = db.relationship("Exam", back_populates="slots")
    examiner = db.relationship("ExaminerProfile", back_populates="slots")
    bookings = db.relationship("Booking", back_populates="slot")

    __table_args__ = (
        db.CheckConstraint("capacity > 0", name="ck_slot_capacity"),
        db.CheckConstraint("available_seats >= 0 AND available_seats <= capacity", name="ck_slot_seats"),
    )

    def refresh_status(self):
        """Auto-close when full / reopen when a seat frees up."""
        if self.status in ("Available", "Full"):
            self.status = "Full" if self.available_seats <= 0 else "Available"

    @property
    def has_bookings(self):
        return any(b.status != "Cancelled" for b in self.bookings)


class Booking(db.Model):
    __tablename__ = "bookings"
    STATUSES = ("Booked", "Cancelled", "Completed")

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id"), nullable=False, index=True)
    slot_id = db.Column(db.Integer, db.ForeignKey("exam_slots.id"), nullable=False, index=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exams.id"), nullable=False, index=True)  # denormalised for duplicate check
    booking_date = db.Column(db.DateTime, default=utcnow)
    status = db.Column(db.String(20), default="Booked", nullable=False, index=True)
    cancelled_at = db.Column(db.DateTime)

    student = db.relationship("StudentProfile", back_populates="bookings")
    slot = db.relationship("ExamSlot", back_populates="bookings")
    exam = db.relationship("Exam", back_populates="bookings")
    evaluation = db.relationship("Evaluation", back_populates="booking", uselist=False)
    logs = db.relationship("BookingLog", back_populates="booking", order_by="BookingLog.timestamp")

    __table_args__ = (
        # One non-cancelled booking per student per exam (cancelled ones stay as history)
        db.Index("uq_active_booking", "student_id", "exam_id", unique=True,
                 sqlite_where=db.text("status != 'Cancelled'")),
    )


class BookingLog(db.Model):
    """Audit trail: booked / cancelled / rescheduled / examiner_changed."""
    __tablename__ = "booking_logs"

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=False, index=True)
    action = db.Column(db.String(30), nullable=False)
    from_slot_id = db.Column(db.Integer, db.ForeignKey("exam_slots.id"))
    to_slot_id = db.Column(db.Integer, db.ForeignKey("exam_slots.id"))
    performed_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    note = db.Column(db.String(255))
    timestamp = db.Column(db.DateTime, default=utcnow)

    booking = db.relationship("Booking", back_populates="logs")


# ───────────────────────── Evaluation ─────────────────────────
class Evaluation(db.Model):
    __tablename__ = "evaluations"

    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), unique=True, nullable=False)
    examiner_id = db.Column(db.Integer, db.ForeignKey("examiner_profiles.id"), nullable=False)
    total_marks = db.Column(db.Float, default=0)
    remarks = db.Column(db.Text)
    evaluated_at = db.Column(db.DateTime, default=utcnow)

    booking = db.relationship("Booking", back_populates="evaluation")
    examiner = db.relationship("ExaminerProfile")
    scores = db.relationship("EvaluationScore", back_populates="evaluation",
                             cascade="all, delete-orphan")


class EvaluationScore(db.Model):
    __tablename__ = "evaluation_scores"

    id = db.Column(db.Integer, primary_key=True)
    evaluation_id = db.Column(db.Integer, db.ForeignKey("evaluations.id"), nullable=False)
    rubric_id = db.Column(db.Integer, db.ForeignKey("rubrics.id"), nullable=False)
    marks_awarded = db.Column(db.Float, nullable=False, default=0)

    evaluation = db.relationship("Evaluation", back_populates="scores")
    rubric = db.relationship("Rubric")

    __table_args__ = (db.UniqueConstraint("evaluation_id", "rubric_id", name="uq_eval_rubric"),)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))