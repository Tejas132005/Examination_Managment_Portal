import re
from datetime import date

from flask import render_template, redirect, url_for, flash, request
from sqlalchemy import or_, case

from . import bp
from .forms import CourseForm, ExaminerCreateForm
from ...decorators import role_required
from ...extensions import db
from ...models import (User, ExaminerProfile, StudentProfile, Course, Exam,
                       ExamSlot, Booking, utcnow)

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
    page = db.paginate(query.order_by(Course.code), per_page=PER_PAGE, error_out=False)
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
    page = db.paginate(query, per_page=PER_PAGE, error_out=False)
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
        flash(f"This examiner has {upcoming} upcoming slot(s). Reassign them to another examiner.", "warning")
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
    page = db.paginate(query.order_by(User.name), per_page=PER_PAGE, error_out=False)
    return render_template("admin/students.html", page=page, q=q)