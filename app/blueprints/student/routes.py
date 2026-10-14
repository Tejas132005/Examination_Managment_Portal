from datetime import date, datetime

from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import current_user
from sqlalchemy import or_, update
from sqlalchemy.exc import IntegrityError

from . import bp
from .forms import ProfileForm, PasswordForm
from ...decorators import role_required
from ...extensions import db
from ...models import Course, Exam, ExamSlot, Booking, BookingLog, Evaluation, utcnow

PER_PAGE = 10
VISIBLE_STATUSES = ("Slot Creation", "Booking Open", "Closed", "Completed")   # Draft is hidden


@bp.before_request
@role_required("student")
def _guard():
    return None


# ───────────────────────── Helpers ─────────────────────────
def me():
    return current_user.student_profile


def _visible_exams():
    return (Exam.query.join(Exam.course)
            .filter(Exam.is_deleted.is_(False),
                    Exam.status.in_(VISIBLE_STATUSES),
                    Course.status == "Active"))


def _my_active_bookings():
    return Booking.query.filter(Booking.student_id == me().id,
                                Booking.status.in_(("Booked", "Completed")))


def _active_by_exam():
    return {b.exam_id: b for b in _my_active_bookings().all()}


def _slot_started(slot):
    return datetime.combine(slot.date, slot.start_time) <= datetime.now()


def _bookable_slots(exam):
    slots = (ExamSlot.query
             .filter(ExamSlot.exam_id == exam.id,
                     ExamSlot.status == "Available",
                     ExamSlot.available_seats > 0,
                     ExamSlot.date >= date.today())
             .order_by(ExamSlot.date, ExamSlot.start_time).all())
    return [s for s in slots if not _slot_started(s)]


def _cancel_block_reason(b):
    if b.status != "Booked":
        return f"Booking is {b.status}."
    if not b.exam.booking_active():
        return f"The booking deadline ({b.exam.booking_end:%d %b %Y}) has passed or booking is closed."
    if _slot_started(b.slot):
        return "The slot has already started."
    return None


def _results_query():
    return (Booking.query.join(Booking.evaluation).join(Booking.exam)
            .filter(Booking.student_id == me().id,
                    Booking.status != "Cancelled",
                    Exam.results_published.is_(True))
            .order_by(Evaluation.evaluated_at.desc()))


def _log(booking, action, from_slot=None, to_slot=None, note=None):
    db.session.add(BookingLog(booking=booking, action=action, from_slot_id=from_slot,
                              to_slot_id=to_slot, performed_by=current_user.id, note=note))


# ───────────────────────── Dashboard ─────────────────────────
@bp.route("/dashboard")
def dashboard():
    today = date.today()
    active = _active_by_exam()

    open_exams = [e for e in _visible_exams().filter(Exam.status == "Booking Open")
                  .order_by(Exam.booking_end).all() if e.booking_active()]
    available_exams = [e for e in open_exams if e.id not in active]
    slot_counts = {e.id: len(_bookable_slots(e)) for e in available_exams}

    upcoming = (Booking.query.join(Booking.slot)
                .filter(Booking.student_id == me().id, Booking.status == "Booked", ExamSlot.date >= today)
                .order_by(ExamSlot.date, ExamSlot.start_time).all())
    results = _results_query().limit(5).all()

    stats = {
        "available_exams": len(available_exams),
        "available_slots": sum(slot_counts.values()),
        "upcoming": len(upcoming),
        "booked": Booking.query.filter_by(student_id=me().id, status="Booked").count(),
        "results": _results_query().count(),
    }
    return render_template("student/dashboard.html", stats=stats, available_exams=available_exams,
                           slot_counts=slot_counts, upcoming=upcoming, results=results)


# ───────────────────────── Browse / search exams ─────────────────────────
@bp.route("/exams")
def exams():
    q = request.args.get("q", "").strip()
    exam_type = request.args.get("type", "")
    course_id = request.args.get("course_id", type=int)
    availability = request.args.get("availability", "all")

    query = _visible_exams()
    if q:
        like = f"%{q}%"
        conds = [Exam.name.ilike(like), Course.code.ilike(like), Course.name.ilike(like)]
        if q.isdigit():
            conds.append(Exam.id == int(q))
        query = query.filter(or_(*conds))
    if exam_type in Exam.TYPES:
        query = query.filter(Exam.exam_type == exam_type)
    if course_id:
        query = query.filter(Exam.course_id == course_id)
    if availability == "open":
        today = date.today()
        query = query.filter(Exam.status == "Booking Open",
                             Exam.booking_start <= today, Exam.booking_end >= today)

    page = query.order_by(Exam.booking_start.desc()).paginate(per_page=PER_PAGE, error_out=False)
    active = _active_by_exam()
    slot_counts = {e.id: len(_bookable_slots(e)) for e in page.items if e.booking_active()}
    courses = Course.query.filter_by(status="Active").order_by(Course.code).all()
    return render_template("student/exams.html", page=page, q=q, exam_type=exam_type,
                           course_id=course_id, availability=availability, types=Exam.TYPES,
                           courses=courses, active=active, slot_counts=slot_counts)


@bp.route("/exams/<int:exam_id>")
def exam_detail(exam_id):
    exam = db.get_or_404(Exam, exam_id)
    if exam.is_deleted or exam.status == "Draft":
        abort(404)
    my_booking = _active_by_exam().get(exam.id)
    slots = _bookable_slots(exam) if exam.booking_active() and not my_booking else []
    past = (Booking.query.filter_by(student_id=me().id, exam_id=exam.id)
            .order_by(Booking.booking_date.desc()).all())
    cancel_reason = _cancel_block_reason(my_booking) if my_booking else None
    return render_template("student/exam_detail.html", exam=exam, my_booking=my_booking,
                           slots=slots, past=past, cancel_reason=cancel_reason)


# ───────────────────────── Book / cancel ─────────────────────────
@bp.route("/slots/<int:slot_id>/book", methods=["POST"])
def book_slot(slot_id):
    slot = db.get_or_404(ExamSlot, slot_id)
    exam = slot.exam
    back = redirect(url_for("student.exam_detail", exam_id=exam.id))

    if exam.is_deleted or exam.course.status != "Active" or not exam.booking_active():
        flash("Booking is not open for this examination.", "danger")
        return back
    if slot.status != "Available" or slot.available_seats <= 0:
        flash("This slot is full or unavailable.", "danger")
        return back
    if _slot_started(slot):
        flash("This slot has already started.", "danger")
        return back
    if _my_active_bookings().filter(Booking.exam_id == exam.id).first():
        flash("You already have a booking for this examination. Cancel it first to choose another slot.", "warning")
        return back

    # Atomic seat decrement: prevents overbooking even with simultaneous requests
    result = db.session.execute(
        update(ExamSlot)
        .where(ExamSlot.id == slot.id, ExamSlot.status == "Available", ExamSlot.available_seats > 0)
        .values(available_seats=ExamSlot.available_seats - 1)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.session.rollback()
        flash("Sorry, this slot just became full.", "danger")
        return back

    booking = Booking(student_id=me().id, slot_id=slot.id, exam_id=exam.id, status="Booked")
    db.session.add(booking)
    try:
        db.session.flush()                 # DB unique index blocks duplicate active bookings
        db.session.refresh(slot)
        slot.refresh_status()              # auto-close when capacity reached
        _log(booking, "booked", to_slot=slot.id)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()              # also reverts the seat decrement
        flash("You already have a booking for this examination.", "warning")
        return back

    flash(f"Booked {exam.name} on {slot.date:%d %b %Y} at {slot.start_time:%H:%M}.", "success")
    return redirect(url_for("student.bookings"))


@bp.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
def cancel_booking(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    if booking.student_id != me().id:
        abort(403)
    reason = _cancel_block_reason(booking)
    if reason:
        flash(f"Cannot cancel: {reason}", "danger")
        return redirect(url_for("student.bookings"))

    booking.status = "Cancelled"
    booking.cancelled_at = utcnow()
    slot = booking.slot
    slot.available_seats = min(slot.capacity, slot.available_seats + 1)
    slot.refresh_status()                  # reopens a Full slot
    _log(booking, "cancelled", from_slot=slot.id)
    db.session.commit()
    flash(f"Booking for {booking.exam.name} cancelled.", "info")
    return redirect(url_for("student.bookings"))


# ───────────────────────── Bookings / schedule / history ─────────────────────────
@bp.route("/bookings")
def bookings():
    rows = (Booking.query.join(Booking.slot)
            .filter(Booking.student_id == me().id, Booking.status == "Booked")
            .order_by(ExamSlot.date, ExamSlot.start_time).all())
    reasons = {b.id: _cancel_block_reason(b) for b in rows}
    return render_template("student/bookings.html", bookings=rows, reasons=reasons, today=date.today())


@bp.route("/history")
def history():
    status = request.args.get("status", "")
    query = Booking.query.filter(Booking.student_id == me().id)
    if status in Booking.STATUSES:
        query = query.filter(Booking.status == status)
    page = query.order_by(Booking.booking_date.desc()).paginate(per_page=PER_PAGE, error_out=False)
    return render_template("student/history.html", page=page, status=status, statuses=Booking.STATUSES)


# ───────────────────────── Results ─────────────────────────
@bp.route("/results")
def results():
    return render_template("student/results.html", results=_results_query().all())


@bp.route("/results/<int:booking_id>")
def scorecard(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    if booking.student_id != me().id:
        abort(403)
    if not booking.evaluation or not booking.exam.results_published or booking.status == "Cancelled":
        abort(404)
    return render_template("student/scorecard.html", b=booking, ev=booking.evaluation)


# ───────────────────────── Profile ─────────────────────────
@bp.route("/profile", methods=["GET", "POST"])
def profile():
    user = current_user
    pform = ProfileForm(prefix="p", data={"name": user.name, "phone": me().phone})
    pwform = PasswordForm(prefix="pw")

    if pform.submit.data and pform.validate_on_submit():
        user.name = pform.name.data.strip()
        me().phone = pform.phone.data or None
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("student.profile"))

    if pwform.submit.data and pwform.validate_on_submit():
        if not user.check_password(pwform.current_password.data):
            pwform.current_password.errors.append("Current password is incorrect.")
        else:
            user.set_password(pwform.new_password.data)
            db.session.commit()
            flash("Password changed.", "success")
            return redirect(url_for("student.profile"))

    stats = {
        "total": Booking.query.filter_by(student_id=me().id).count(),
        "completed": Booking.query.filter_by(student_id=me().id, status="Completed").count(),
        "cancelled": Booking.query.filter_by(student_id=me().id, status="Cancelled").count(),
    }
    return render_template("student/profile.html", pform=pform, pwform=pwform, stats=stats)
