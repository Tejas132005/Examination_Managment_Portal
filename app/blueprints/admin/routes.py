import re
from datetime import date, datetime

from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import current_user
from sqlalchemy import or_, case, update

from . import bp
from .forms import (CourseForm, ExaminerCreateForm, ExamForm, RubricForm,
                    RescheduleForm, ChangeExaminerForm)
from ...decorators import role_required
from ...extensions import db
from ...models import (User, ExaminerProfile, StudentProfile, Course, Exam, Rubric,
                       ExamSlot, Booking, BookingLog, Evaluation, utcnow)

PER_PAGE = 10


# Protect every admin route in one place
@bp.before_request
@role_required("admin")
def _guard():
    return None


def _back(default_endpoint):
    nxt = request.form.get("next", "")
    if nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt:
        return redirect(nxt)
    return redirect(url_for(default_endpoint))


# ───────────────────────── Dashboard ─────────────────────────
@bp.route("/dashboard")
def dashboard():
    stats = {
        "courses": Course.query.count(),
        "exams": Exam.query.filter_by(is_deleted=False).count(),
        "examiners": ExaminerProfile.query.count(),
        "pending_examiners": ExaminerProfile.query.filter_by(status="Pending").count(),
        "students": StudentProfile.query.count(),
        "slots": ExamSlot.query.count(),
        "bookings": Booking.query.count(),
        "active_bookings": Booking.query.filter_by(status="Booked").count(),
    }
    pending = (ExaminerProfile.query.join(ExaminerProfile.user)
               .filter(ExaminerProfile.status == "Pending")
               .order_by(User.created_at).limit(5).all())
    recent_bookings = Booking.query.order_by(Booking.booking_date.desc()).limit(5).all()
    return render_template("admin/dashboard.html", stats=stats,
                           pending=pending, recent_bookings=recent_bookings)


# ───────────────────────── Courses ─────────────────────────
def _fill_course(course, form):
    course.code = form.code.data
    course.name = form.name.data.strip()
    course.description = (form.description.data or "").strip() or None
    course.credits = form.credits.data
    course.status = form.status.data


@bp.route("/courses")
def courses():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    query = Course.query
    if q:
        like = f"%{q}%"
        conds = [Course.code.ilike(like), Course.name.ilike(like)]
        if q.isdigit():
            conds.append(Course.id == int(q))
        query = query.filter(or_(*conds))
    if status in Course.STATUSES:
        query = query.filter(Course.status == status)
    page = query.order_by(Course.code).paginate(per_page=PER_PAGE, error_out=False)
    return render_template("admin/courses.html", page=page, q=q, status=status,
                           statuses=Course.STATUSES)


@bp.route("/courses/new", methods=["GET", "POST"])
def course_new():
    form = CourseForm()
    if form.validate_on_submit():
        course = Course()
        _fill_course(course, form)
        db.session.add(course)
        db.session.commit()
        flash(f"Course {course.code} created.", "success")
        return redirect(url_for("admin.courses"))
    return render_template("admin/course_form.html", form=form, title="New Course")


@bp.route("/courses/<int:course_id>/edit", methods=["GET", "POST"])
def course_edit(course_id):
    course = db.get_or_404(Course, course_id)
    form = CourseForm(obj=course, course_id=course.id)
    if form.validate_on_submit():
        _fill_course(course, form)
        db.session.commit()
        flash(f"Course {course.code} updated.", "success")
        return redirect(url_for("admin.courses"))
    return render_template("admin/course_form.html", form=form, title=f"Edit {course.code}")


@bp.route("/courses/<int:course_id>/toggle", methods=["POST"])
def course_toggle(course_id):
    course = db.get_or_404(Course, course_id)
    course.status = "Inactive" if course.status == "Active" else "Active"
    db.session.commit()
    flash(f"Course {course.code} is now {course.status}.", "info")
    return _back("admin.courses")


@bp.route("/courses/<int:course_id>/delete", methods=["POST"])
def course_delete(course_id):
    course = db.get_or_404(Course, course_id)
    if course.exams:
        # Keep historical data: soft delete instead
        course.status = "Inactive"
        db.session.commit()
        flash(f"{course.code} has examinations, so it was marked Inactive instead of deleted.", "warning")
    else:
        db.session.delete(course)
        db.session.commit()
        flash(f"Course {course.code} deleted.", "success")
    return _back("admin.courses")


# ───────────────────────── Examiners ─────────────────────────
@bp.route("/examiners")
def examiners():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    query = ExaminerProfile.query.join(ExaminerProfile.user)
    if q:
        like = f"%{q}%"
        conds = [User.name.ilike(like), User.email.ilike(like), ExaminerProfile.department.ilike(like)]
        m = re.fullmatch(r"(?:exm)?0*(\d+)", q, re.IGNORECASE)
        if m:
            conds.append(ExaminerProfile.id == int(m.group(1)))
        query = query.filter(or_(*conds))
    if status in ExaminerProfile.STATUSES:
        query = query.filter(ExaminerProfile.status == status)
    query = query.order_by(case((ExaminerProfile.status == "Pending", 0), else_=1), User.name)
    page = query.paginate(per_page=PER_PAGE, error_out=False)
    return render_template("admin/examiners.html", page=page, q=q, status=status,
                           statuses=ExaminerProfile.STATUSES)


@bp.route("/examiners/new", methods=["GET", "POST"])
def examiner_new():
    form = ExaminerCreateForm()
    if form.validate_on_submit():
        user = User(name=form.name.data.strip(), email=form.email.data, role="examiner")
        user.set_password(form.password.data)
        user.examiner_profile = ExaminerProfile(
            contact=form.contact.data,
            department=form.department.data.strip(),
            designation=(form.designation.data or "").strip() or None,
            status="Approved",          # admin-added examiners are pre-approved
            approved_at=utcnow(),
        )
        db.session.add(user)
        db.session.commit()
        flash(f"Examiner {user.name} added and approved.", "success")
        return redirect(url_for("admin.examiners"))
    return render_template("admin/examiner_form.html", form=form)


@bp.route("/examiners/<int:pid>/approve", methods=["POST"])
def examiner_approve(pid):
    profile = db.get_or_404(ExaminerProfile, pid)
    profile.status = "Approved"
    profile.approved_at = profile.approved_at or utcnow()
    profile.user.active = True
    db.session.commit()
    flash(f"{profile.user.name} approved.", "success")
    return _back("admin.examiners")


@bp.route("/examiners/<int:pid>/deactivate", methods=["POST"])
def examiner_deactivate(pid):
    profile = db.get_or_404(ExaminerProfile, pid)
    profile.status = "Deactivated"
    profile.user.active = False         # Flask-Login now blocks login + ends existing sessions
    db.session.commit()

    upcoming = ExamSlot.query.filter(
        ExamSlot.examiner_id == profile.id,
        ExamSlot.date >= date.today(),
        ExamSlot.status.in_(["Available", "Full"]),
    ).count()
    flash(f"{profile.user.name} deactivated.", "info")
    if upcoming:
        flash(f"This examiner has {upcoming} upcoming slot(s). Reassign them from Slots → filter by examiner → Change Examiner.", "warning")
    return _back("admin.examiners")


@bp.route("/examiners/<int:pid>/reactivate", methods=["POST"])
def examiner_reactivate(pid):
    profile = db.get_or_404(ExaminerProfile, pid)
    profile.status = "Approved"
    profile.approved_at = profile.approved_at or utcnow()
    profile.user.active = True
    db.session.commit()
    flash(f"{profile.user.name} reactivated.", "success")
    return _back("admin.examiners")


# ───────────────────────── Students ─────────────────────────
@bp.route("/students")
def students():
    q = request.args.get("q", "").strip()
    query = StudentProfile.query.join(StudentProfile.user)
    if q:
        like = f"%{q}%"
        conds = [User.name.ilike(like), User.email.ilike(like), StudentProfile.roll_number.ilike(like)]
        if q.isdigit():
            conds.append(StudentProfile.id == int(q))
        query = query.filter(or_(*conds))
    page = query.order_by(User.name).paginate(per_page=PER_PAGE, error_out=False)
    return render_template("admin/students.html", page=page, q=q)


# ───────────────────────── Exams ─────────────────────────
TRANSITIONS = {
    # action: (allowed current statuses, new status, button label, button class)
    "open_slots":    ({"Draft", "Closed"}, "Slot Creation", "Open Slot Creation", "btn-info"),
    "close_slots":   ({"Slot Creation"}, "Closed", "Close Slot Creation", "btn-outline-dark"),
    "open_booking":  ({"Slot Creation", "Closed"}, "Booking Open", "Open Student Booking", "btn-primary"),
    "close_booking": ({"Booking Open"}, "Closed", "Close Student Booking", "btn-outline-dark"),
    "complete":      ({"Closed"}, "Completed", "Mark Completed", "btn-success"),
}


def _has_evaluations(exam):
    return (db.session.query(Evaluation.id).join(Booking)
            .filter(Booking.exam_id == exam.id).first() is not None)


def _rubric_total(exam):
    return round(sum(r.max_marks for r in exam.rubrics), 2)


def _recompute_weightage(exam):
    for r in exam.rubrics:
        r.weightage = round(r.max_marks / exam.max_marks * 100, 2)


def _build_exam_form(exam=None):
    form = ExamForm(obj=exam)

    course_q = Course.query.filter(Course.status == "Active")
    if exam:
        course_q = Course.query.filter(or_(Course.status == "Active", Course.id == exam.course_id))
    form.course_id.choices = [(c.id, f"{c.code} — {c.name}") for c in course_q.order_by(Course.code)]

    current_ids = [p.id for p in exam.examiners] if exam else []
    examiners = (ExaminerProfile.query.join(ExaminerProfile.user)
                 .filter(or_(ExaminerProfile.status == "Approved", ExaminerProfile.id.in_(current_ids)))
                 .order_by(User.name).all())
    form.examiner_ids.choices = [
        (p.id, f"{p.user.name} · {p.department}" + ("" if p.is_approved else f" ({p.status})"))
        for p in examiners
    ]
    if exam and request.method == "GET":
        form.examiner_ids.data = current_ids
    return form


def _fill_exam(exam, form):
    exam.course_id = form.course_id.data
    exam.name = form.name.data.strip()
    exam.exam_type = form.exam_type.data
    exam.description = (form.description.data or "").strip() or None
    exam.duration_minutes = form.duration_minutes.data
    exam.max_marks = form.max_marks.data
    exam.slot_creation_start = form.slot_creation_start.data
    exam.slot_creation_end = form.slot_creation_end.data
    exam.booking_start = form.booking_start.data
    exam.booking_end = form.booking_end.data

    ids = set(form.examiner_ids.data or [])
    if exam.id:
        locked = {s.examiner_id for s in exam.slots if s.status != "Cancelled"}
        kept = locked - ids
        if kept:
            ids |= kept
            flash("Examiners who already have slots for this exam were kept assigned. "
                  "Use 'Change Examiner' to move their slots.", "warning")
    exam.examiners = ExaminerProfile.query.filter(ExaminerProfile.id.in_(ids)).all() if ids else []


@bp.route("/exams")
def exams():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    course_id = request.args.get("course_id", type=int)
    show_deleted = request.args.get("deleted") == "1"

    query = Exam.query.join(Exam.course)
    if not show_deleted:
        query = query.filter(Exam.is_deleted.is_(False))
    if q:
        like = f"%{q}%"
        conds = [Exam.name.ilike(like), Course.code.ilike(like), Course.name.ilike(like)]
        if q.isdigit():
            conds.append(Exam.id == int(q))
        query = query.filter(or_(*conds))
    if status in Exam.STATUSES:
        query = query.filter(Exam.status == status)
    if course_id:
        query = query.filter(Exam.course_id == course_id)

    page = query.order_by(Exam.booking_start.desc()).paginate(per_page=PER_PAGE, error_out=False)
    courses_all = Course.query.order_by(Course.code).all()
    return render_template("admin/exams.html", page=page, q=q, status=status,
                           course_id=course_id, show_deleted=show_deleted,
                           statuses=Exam.STATUSES, courses=courses_all)


@bp.route("/exams/new", methods=["GET", "POST"])
def exam_new():
    form = _build_exam_form()
    if not form.course_id.choices:
        flash("Create an active course first.", "warning")
        return redirect(url_for("admin.course_new"))
    if form.validate_on_submit():
        exam = Exam(status="Draft")
        _fill_exam(exam, form)
        db.session.add(exam)
        db.session.commit()
        flash(f"Examination '{exam.name}' created as Draft. Add rubrics next.", "success")
        return redirect(url_for("admin.exam_detail", exam_id=exam.id))
    return render_template("admin/exam_form.html", form=form, title="New Examination")


@bp.route("/exams/<int:exam_id>")
def exam_detail(exam_id):
    exam = db.get_or_404(Exam, exam_id)
    actions = [(key, label, cls) for key, (allowed, _, label, cls) in TRANSITIONS.items()
               if exam.status in allowed and not exam.is_deleted]
    slot_count = ExamSlot.query.filter(ExamSlot.exam_id == exam.id, ExamSlot.status != "Cancelled").count()
    booking_count = Booking.query.filter(Booking.exam_id == exam.id, Booking.status != "Cancelled").count()
    return render_template("admin/exam_detail.html", exam=exam, actions=actions,
                           rubric_total=_rubric_total(exam), rubrics_locked=_has_evaluations(exam),
                           slot_count=slot_count, booking_count=booking_count)


@bp.route("/exams/<int:exam_id>/edit", methods=["GET", "POST"])
def exam_edit(exam_id):
    exam = db.get_or_404(Exam, exam_id)
    if exam.is_deleted or exam.status == "Completed":
        flash("Deleted or completed examinations cannot be edited.", "warning")
        return redirect(url_for("admin.exam_detail", exam_id=exam.id))

    form = _build_exam_form(exam)
    if form.validate_on_submit():
        if _rubric_total(exam) > form.max_marks.data:
            form.max_marks.errors.append(f"Rubrics already total {_rubric_total(exam)} marks.")
        else:
            _fill_exam(exam, form)
            _recompute_weightage(exam)
            db.session.commit()
            flash("Examination updated.", "success")
            return redirect(url_for("admin.exam_detail", exam_id=exam.id))
    return render_template("admin/exam_form.html", form=form, title=f"Edit: {exam.name}", exam=exam)


@bp.route("/exams/<int:exam_id>/delete", methods=["POST"])
def exam_delete(exam_id):
    exam = db.get_or_404(Exam, exam_id)
    if exam.bookings:
        exam.is_deleted = True
        db.session.commit()
        flash("Exam has booking history, so it was archived (soft-deleted) instead.", "warning")
    else:
        for slot in list(exam.slots):
            db.session.delete(slot)
        db.session.delete(exam)
        db.session.commit()
        flash("Examination deleted.", "success")
    return redirect(url_for("admin.exams"))


@bp.route("/exams/<int:exam_id>/restore", methods=["POST"])
def exam_restore(exam_id):
    exam = db.get_or_404(Exam, exam_id)
    exam.is_deleted = False
    db.session.commit()
    flash("Examination restored.", "success")
    return redirect(url_for("admin.exam_detail", exam_id=exam.id))


@bp.route("/exams/<int:exam_id>/status/<action>", methods=["POST"])
def exam_status(exam_id, action):
    exam = db.get_or_404(Exam, exam_id)
    if action not in TRANSITIONS or exam.is_deleted:
        abort(400)
    allowed, new_status, _, _ = TRANSITIONS[action]
    if exam.status not in allowed:
        flash(f"Cannot perform this action while status is '{exam.status}'.", "danger")
        return redirect(url_for("admin.exam_detail", exam_id=exam.id))

    # Preconditions
    if action == "open_slots":
        if not exam.examiners:
            flash("Assign at least one examiner before opening slot creation.", "danger")
            return redirect(url_for("admin.exam_detail", exam_id=exam.id))
        if exam.course.status != "Active":
            flash("The course is inactive.", "danger")
            return redirect(url_for("admin.exam_detail", exam_id=exam.id))

    if action == "open_booking":
        if _rubric_total(exam) != exam.max_marks:
            flash(f"Rubric marks ({_rubric_total(exam)}) must equal exam maximum marks ({exam.max_marks}).", "danger")
            return redirect(url_for("admin.exam_detail", exam_id=exam.id))
        if not ExamSlot.query.filter(ExamSlot.exam_id == exam.id, ExamSlot.status == "Available").count():
            flash("No available slots exist yet. Examiners must create slots first.", "danger")
            return redirect(url_for("admin.exam_detail", exam_id=exam.id))

    if action == "complete":
        pending = (Booking.query.outerjoin(Evaluation)
                   .filter(Booking.exam_id == exam.id, Booking.status == "Booked", Evaluation.id.is_(None))
                   .count())
        if pending:
            flash(f"{pending} booking(s) are still not evaluated.", "warning")

    exam.status = new_status
    db.session.commit()
    flash(f"Status changed to '{new_status}'.", "success")

    # Date-window warnings
    today = date.today()
    if new_status == "Slot Creation" and not exam.slot_creation_active(today):
        flash(f"Note: today is outside the slot creation window "
              f"({exam.slot_creation_start:%d %b} – {exam.slot_creation_end:%d %b}). "
              "Examiners can't create slots until the window is reached. Edit dates if needed.", "warning")
    if new_status == "Booking Open" and not exam.booking_active(today):
        flash(f"Note: today is outside the booking window "
              f"({exam.booking_start:%d %b} – {exam.booking_end:%d %b}). Edit dates if needed.", "warning")
    return redirect(url_for("admin.exam_detail", exam_id=exam.id))


@bp.route("/exams/<int:exam_id>/results", methods=["POST"])
def exam_toggle_results(exam_id):
    exam = db.get_or_404(Exam, exam_id)
    if exam.status not in ("Closed", "Completed"):
        flash("Results can be published only after booking is closed.", "danger")
    else:
        exam.results_published = not exam.results_published
        db.session.commit()
        flash("Results published." if exam.results_published else "Results unpublished.", "success")
    return redirect(url_for("admin.exam_detail", exam_id=exam.id))


# ───────────────────────── Rubrics ─────────────────────────
def _save_rubric(exam, form, rubric=None):
    name = form.criterion_name.data.strip()
    dup = Rubric.query.filter(Rubric.exam_id == exam.id, Rubric.criterion_name.ilike(name))
    if rubric:
        dup = dup.filter(Rubric.id != rubric.id)
    if dup.first():
        form.criterion_name.errors.append("A criterion with this name already exists.")
        return False

    others = sum(r.max_marks for r in exam.rubrics if not rubric or r.id != rubric.id)
    if others + form.max_marks.data > exam.max_marks:
        form.max_marks.errors.append(f"Exceeds exam maximum marks. Remaining: {round(exam.max_marks - others, 2)}")
        return False

    rubric = rubric or Rubric(exam_id=exam.id)
    rubric.criterion_name = name
    rubric.max_marks = form.max_marks.data
    rubric.description = (form.description.data or "").strip() or None
    rubric.weightage = round(rubric.max_marks / exam.max_marks * 100, 2)
    db.session.add(rubric)
    db.session.commit()
    return True


def _rubric_guard(exam):
    if exam.is_deleted or exam.status == "Completed" or _has_evaluations(exam):
        flash("Rubrics are locked (exam completed/archived or evaluations already exist).", "warning")
        return redirect(url_for("admin.exam_detail", exam_id=exam.id))
    return None


@bp.route("/exams/<int:exam_id>/rubrics/new", methods=["GET", "POST"])
def rubric_new(exam_id):
    exam = db.get_or_404(Exam, exam_id)
    if (resp := _rubric_guard(exam)):
        return resp
    form = RubricForm()
    if form.validate_on_submit() and _save_rubric(exam, form):
        flash("Criterion added.", "success")
        return redirect(url_for("admin.exam_detail", exam_id=exam.id))
    return render_template("admin/rubric_form.html", form=form, exam=exam,
                           remaining=round(exam.max_marks - _rubric_total(exam), 2), title="Add Criterion")


@bp.route("/rubrics/<int:rubric_id>/edit", methods=["GET", "POST"])
def rubric_edit(rubric_id):
    rubric = db.get_or_404(Rubric, rubric_id)
    exam = rubric.exam
    if (resp := _rubric_guard(exam)):
        return resp
    form = RubricForm(obj=rubric)
    if form.validate_on_submit() and _save_rubric(exam, form, rubric):
        flash("Criterion updated.", "success")
        return redirect(url_for("admin.exam_detail", exam_id=exam.id))
    remaining = round(exam.max_marks - _rubric_total(exam) + rubric.max_marks, 2)
    return render_template("admin/rubric_form.html", form=form, exam=exam,
                           remaining=remaining, title="Edit Criterion")


@bp.route("/rubrics/<int:rubric_id>/delete", methods=["POST"])
def rubric_delete(rubric_id):
    rubric = db.get_or_404(Rubric, rubric_id)
    exam = rubric.exam
    if (resp := _rubric_guard(exam)):
        return resp
    db.session.delete(rubric)
    db.session.commit()
    flash("Criterion removed.", "success")
    return redirect(url_for("admin.exam_detail", exam_id=exam.id))

# ───────────────────────── Slots (view all) ─────────────────────────
@bp.route("/slots")
def slots():
    exam_id = request.args.get("exam_id", type=int)
    examiner_id = request.args.get("examiner_id", type=int)
    status = request.args.get("status", "")
    when = request.args.get("when", "all")
    today = date.today()

    query = ExamSlot.query
    if exam_id:
        query = query.filter(ExamSlot.exam_id == exam_id)
    if examiner_id:
        query = query.filter(ExamSlot.examiner_id == examiner_id)
    if status in ExamSlot.STATUSES:
        query = query.filter(ExamSlot.status == status)
    if when == "upcoming":
        query = query.filter(ExamSlot.date >= today).order_by(ExamSlot.date, ExamSlot.start_time)
    elif when == "past":
        query = query.filter(ExamSlot.date < today).order_by(ExamSlot.date.desc(), ExamSlot.start_time.desc())
    else:
        query = query.order_by(ExamSlot.date.desc(), ExamSlot.start_time)

    page = query.paginate(per_page=PER_PAGE, error_out=False)
    exams_all = Exam.query.order_by(Exam.name).all()
    examiners_all = ExaminerProfile.query.join(ExaminerProfile.user).order_by(User.name).all()
    return render_template("admin/slots.html", page=page, exam_id=exam_id, examiner_id=examiner_id,
                           status=status, when=when, statuses=ExamSlot.STATUSES,
                           exams=exams_all, examiners=examiners_all)


@bp.route("/slots/<int:slot_id>")
def slot_detail(slot_id):
    slot = db.get_or_404(ExamSlot, slot_id)
    bookings = sorted(slot.bookings, key=lambda b: (b.status == "Cancelled", b.student.user.name))
    return render_template("admin/slot_detail.html", slot=slot, bookings=bookings)


# ───────────────────────── Bookings ─────────────────────────
def _slot_started(slot):
    return datetime.combine(slot.date, slot.start_time) <= datetime.now()


def _parse_id(q, prefix):
    m = re.fullmatch(rf"(?:{prefix})?#?0*(\d+)", q.strip(), re.IGNORECASE)
    return int(m.group(1)) if m else None


def _booking_search_query(q):
    like = f"%{q}%"
    conds = [User.name.ilike(like), User.email.ilike(like),
             StudentProfile.roll_number.ilike(like), Exam.name.ilike(like)]
    bid = _parse_id(q, "BK")
    if bid:
        conds.append(Booking.id == bid)
    return (Booking.query.join(Booking.student).join(StudentProfile.user).join(Booking.exam)
            .filter(or_(*conds)))


@bp.route("/bookings")
def bookings():
    q = request.args.get("q", "").strip()
    exam_id = request.args.get("exam_id", type=int)
    examiner_id = request.args.get("examiner_id", type=int)
    status = request.args.get("status", "")

    query = _booking_search_query(q) if q else Booking.query.join(Booking.exam)
    query = query.join(Booking.slot)
    if exam_id:
        query = query.filter(Booking.exam_id == exam_id)
    if examiner_id:
        query = query.filter(ExamSlot.examiner_id == examiner_id)
    if status in Booking.STATUSES:
        query = query.filter(Booking.status == status)

    page = query.order_by(Booking.booking_date.desc()).paginate(per_page=PER_PAGE, error_out=False)
    return render_template("admin/bookings.html", page=page, q=q, exam_id=exam_id,
                           examiner_id=examiner_id, status=status, statuses=Booking.STATUSES,
                           exams=Exam.query.order_by(Exam.name).all(),
                           examiners=ExaminerProfile.query.join(ExaminerProfile.user).order_by(User.name).all(),
                           reschedule_block=_reschedule_block_reason)


@bp.route("/bookings/<int:booking_id>")
def booking_detail(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    users = {u.id: u for u in User.query.filter(User.id.in_({l.performed_by for l in booking.logs if l.performed_by})).all()}
    slots = {s.id: s for s in ExamSlot.query.filter(ExamSlot.id.in_(
        {l.from_slot_id for l in booking.logs} | {l.to_slot_id for l in booking.logs})).all()}
    return render_template("admin/booking_detail.html", b=booking, users=users, slots=slots,
                           reschedule_reason=_reschedule_block_reason(booking))


def _reschedule_block_reason(b):
    if b.status != "Booked":
        return f"Booking is {b.status}."
    if b.evaluation:
        return "Student has already been evaluated."
    if b.exam.is_deleted:
        return "Examination is archived."
    return None


def _reschedule_targets(b):
    slots = (ExamSlot.query.filter(ExamSlot.exam_id == b.exam_id,
                                   ExamSlot.id != b.slot_id,
                                   ExamSlot.status == "Available",
                                   ExamSlot.available_seats > 0,
                                   ExamSlot.date >= date.today())
             .order_by(ExamSlot.date, ExamSlot.start_time).all())
    return [s for s in slots if not _slot_started(s)]


@bp.route("/bookings/<int:booking_id>/reschedule", methods=["GET", "POST"])
def booking_reschedule(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    reason = _reschedule_block_reason(booking)
    if reason:
        flash(f"Cannot reschedule: {reason}", "danger")
        return redirect(url_for("admin.booking_detail", booking_id=booking.id))

    targets = _reschedule_targets(booking)
    form = RescheduleForm()
    form.slot_id.choices = [
        (s.id, f"#{s.id} · {s.date:%a %d %b %Y} {s.start_time:%H:%M}–{s.end_time:%H:%M} · "
               f"{s.examiner.user.name} · {s.available_seats} seat(s) left")
        for s in targets
    ]

    if form.validate_on_submit():
        old_slot, new_slot = booking.slot, db.session.get(ExamSlot, form.slot_id.data)
        result = db.session.execute(
            update(ExamSlot)
            .where(ExamSlot.id == new_slot.id, ExamSlot.status == "Available", ExamSlot.available_seats > 0)
            .values(available_seats=ExamSlot.available_seats - 1)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.session.rollback()
            flash("That slot just became full. Pick another.", "danger")
            return redirect(url_for("admin.booking_reschedule", booking_id=booking.id))

        db.session.refresh(new_slot)
        new_slot.refresh_status()
        old_slot.available_seats = min(old_slot.capacity, old_slot.available_seats + 1)
        old_slot.refresh_status()
        booking.slot_id = new_slot.id
        db.session.add(BookingLog(booking_id=booking.id, action="rescheduled",
                                  from_slot_id=old_slot.id, to_slot_id=new_slot.id,
                                  performed_by=current_user.id, note=form.reason.data.strip()))
        db.session.commit()
        flash(f"Booking #{booking.id} moved to slot #{new_slot.id} "
              f"({new_slot.date:%d %b %Y} {new_slot.start_time:%H:%M}).", "success")
        return redirect(url_for("admin.booking_detail", booking_id=booking.id))

    return render_template("admin/reschedule.html", b=booking, form=form, targets=targets)


# ───────────────────────── Change examiner ─────────────────────────
def _change_examiner_block_reason(slot):
    if slot.status not in ("Available", "Full"):
        return f"Slot is {slot.status}."
    if slot.exam.is_deleted:
        return "Examination is archived."
    if any(b.evaluation for b in slot.bookings):
        return "Some students in this slot are already evaluated."
    return None


@bp.route("/slots/<int:slot_id>/change-examiner", methods=["GET", "POST"])
def slot_change_examiner(slot_id):
    slot = db.get_or_404(ExamSlot, slot_id)
    reason = _change_examiner_block_reason(slot)
    if reason:
        flash(f"Cannot change examiner: {reason}", "danger")
        return redirect(url_for("admin.slot_detail", slot_id=slot.id))

    candidates = (ExaminerProfile.query.join(ExaminerProfile.user)
                  .filter(ExaminerProfile.status == "Approved", ExaminerProfile.id != slot.examiner_id)
                  .order_by(User.name).all())
    assigned_ids = {p.id for p in slot.exam.examiners}
    form = ChangeExaminerForm()
    form.examiner_id.choices = [
        (p.id, f"{p.user.name} · {p.department} ({p.display_id})" + ("" if p.id in assigned_ids else " — not yet assigned"))
        for p in candidates
    ]

    if form.validate_on_submit():
        new = db.session.get(ExaminerProfile, form.examiner_id.data)
        clash = ExamSlot.query.filter(
            ExamSlot.examiner_id == new.id, ExamSlot.date == slot.date,
            ExamSlot.status != "Cancelled",
            ExamSlot.start_time < slot.end_time, ExamSlot.end_time > slot.start_time,
        ).first()
        if clash:
            form.examiner_id.errors.append(
                f"{new.user.name} already has slot #{clash.id} at "
                f"{clash.start_time:%H:%M}–{clash.end_time:%H:%M} on this date.")
        else:
            old = slot.examiner
            if new not in slot.exam.examiners:
                slot.exam.examiners.append(new)      # new examiner gets the exam on their dashboard
            slot.examiner_id = new.id
            note = f"{old.user.name} → {new.user.name}: {form.reason.data.strip()}"
            for b in slot.bookings:
                if b.status != "Cancelled":
                    db.session.add(BookingLog(booking_id=b.id, action="examiner_changed",
                                              from_slot_id=slot.id, to_slot_id=slot.id,
                                              performed_by=current_user.id, note=note[:255]))
            db.session.commit()
            flash(f"Slot #{slot.id} examiner changed to {new.user.name}.", "success")
            return redirect(url_for("admin.slot_detail", slot_id=slot.id))

    return render_template("admin/change_examiner.html", slot=slot, form=form)


# ───────────────────────── Global search ─────────────────────────
@bp.route("/search")
def search():
    q = request.args.get("q", "").strip()
    results = {"students": [], "examiners": [], "exams": [], "courses": [], "bookings": []}
    if len(q) >= 1:
        like = f"%{q}%"
        num = _parse_id(q, "")

        sconds = [User.name.ilike(like), User.email.ilike(like), StudentProfile.roll_number.ilike(like)]
        if num:
            sconds.append(StudentProfile.id == num)
        results["students"] = (StudentProfile.query.join(StudentProfile.user)
                               .filter(or_(*sconds)).order_by(User.name).limit(10).all())

        econds = [User.name.ilike(like), User.email.ilike(like), ExaminerProfile.department.ilike(like)]
        exm = _parse_id(q, "EXM")
        if exm:
            econds.append(ExaminerProfile.id == exm)
        results["examiners"] = (ExaminerProfile.query.join(ExaminerProfile.user)
                                .filter(or_(*econds)).order_by(User.name).limit(10).all())

        xconds = [Exam.name.ilike(like), Course.code.ilike(like), Course.name.ilike(like)]
        if num:
            xconds.append(Exam.id == num)
        results["exams"] = Exam.query.join(Exam.course).filter(or_(*xconds)).order_by(Exam.name).limit(10).all()

        cconds = [Course.code.ilike(like), Course.name.ilike(like)]
        if num:
            cconds.append(Course.id == num)
        results["courses"] = Course.query.filter(or_(*cconds)).order_by(Course.code).limit(10).all()

        results["bookings"] = (_booking_search_query(q).order_by(Booking.booking_date.desc()).limit(10).all())

    total = sum(len(v) for v in results.values())
    return render_template("admin/search.html", q=q, results=results, total=total)
