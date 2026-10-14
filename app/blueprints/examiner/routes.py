from datetime import date, datetime

from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import current_user
from sqlalchemy import func, or_, and_

from . import bp
from .forms import SlotForm, build_evaluation_form
from ...decorators import approved_examiner_required
from ...extensions import db
from ...models import (Exam, ExamSlot, Booking, BookingLog, Evaluation, EvaluationScore,
                       StudentProfile, User, utcnow)

PER_PAGE = 10


@bp.before_request
@approved_examiner_required
def _guard():
    return None


# ───────────────────────── Helpers ─────────────────────────
def me():
    return current_user.examiner_profile


def _assigned_exams_query():
    return Exam.query.filter(Exam.examiners.any(id=me().id), Exam.is_deleted.is_(False))


def _own_slot(slot_id):
    slot = db.get_or_404(ExamSlot, slot_id)
    if slot.examiner_id != me().id:
        abort(403)
    return slot


def _active_bookings(slot):
    return [b for b in slot.bookings if b.status != "Cancelled"]


def _lock_reason(slot):
    """Return None if editable, else the reason it's locked."""
    if slot.exam.is_deleted:
        return "The examination is archived."
    if slot.status not in ("Available", "Full"):
        return f"Slot is {slot.status}."
    if not slot.exam.slot_creation_active():
        return "The slot creation window for this exam is closed."
    if _active_bookings(slot):
        return "Students have already booked this slot."
    return None


def _validate_slot(form, exam, slot=None):
    ok = True
    d, st, et = form.date.data, form.start_time.data, form.end_time.data

    if et <= st:
        form.end_time.errors.append("End time must be after start time.")
        ok = False
    else:
        minutes = (datetime.combine(d, et) - datetime.combine(d, st)).total_seconds() // 60
        if minutes < exam.duration_minutes:
            form.end_time.errors.append(f"Slot must be at least {exam.duration_minutes} minutes (exam duration).")
            ok = False

    earliest = max(date.today(), exam.booking_start)
    if d < earliest:
        form.date.errors.append(f"Date must be on or after {earliest:%d %b %Y}.")
        ok = False

    if ok:
        clash = ExamSlot.query.filter(
            ExamSlot.examiner_id == me().id,
            ExamSlot.date == d,
            ExamSlot.status != "Cancelled",
            ExamSlot.start_time < et,
            ExamSlot.end_time > st,
        )
        if slot:
            clash = clash.filter(ExamSlot.id != slot.id)
        c = clash.first()
        if c:
            form.start_time.errors.append(
                f"Overlaps your slot {c.start_time:%H:%M}–{c.end_time:%H:%M} ({c.exam.name}).")
            ok = False
    return ok


def _slot_started_filter():
    now = datetime.now()
    return or_(ExamSlot.date < now.date(),
               and_(ExamSlot.date == now.date(), ExamSlot.start_time <= now.time()))


def _pending_evaluations_query():
    """Own bookings whose slot has started and that are not evaluated yet."""
    return (Booking.query.join(Booking.slot).outerjoin(Booking.evaluation)
            .filter(ExamSlot.examiner_id == me().id,
                    Booking.status == "Booked",
                    Evaluation.id.is_(None),
                    _slot_started_filter()))


def _eval_block_reason(b):
    """None if this examiner may evaluate/edit this booking, else the reason."""
    if b.slot.examiner_id != me().id:
        return "Not your slot."
    if b.status == "Cancelled":
        return "Booking was cancelled."
    if b.exam.is_deleted:
        return "Examination is archived."
    if datetime.combine(b.slot.date, b.slot.start_time) > datetime.now():
        return "Slot has not started yet."
    if not b.exam.rubrics:
        return "No rubric defined for this examination."
    if b.exam.results_published:
        return "Results are published; evaluation is locked."
    return None


# ───────────────────────── Dashboard ─────────────────────────
@bp.route("/dashboard")
def dashboard():
    today = date.today()
    exams = _assigned_exams_query().order_by(Exam.booking_start).all()
    my_slots = ExamSlot.query.filter(ExamSlot.examiner_id == me().id, ExamSlot.status != "Cancelled")

    stats = {
        "assigned": len(exams),
        "slots": my_slots.count(),
        "booked": (Booking.query.join(Booking.slot)
                   .filter(ExamSlot.examiner_id == me().id, Booking.status.in_(["Booked", "Completed"]))
                   .count()),
        "pending": _pending_evaluations_query().count(),
    }
    upcoming = (my_slots.filter(ExamSlot.date >= today)
                .order_by(ExamSlot.date, ExamSlot.start_time).limit(5).all())
    open_exams = [e for e in exams if e.slot_creation_active(today)]
    return render_template("examiner/dashboard.html", stats=stats, upcoming=upcoming,
                           open_exams=open_exams, exams=exams)


# ───────────────────────── Assigned exams ─────────────────────────
@bp.route("/exams")
def exams():
    exams_list = _assigned_exams_query().order_by(Exam.booking_start.desc()).all()

    slot_counts = dict(
        db.session.query(ExamSlot.exam_id, func.count(ExamSlot.id))
        .filter(ExamSlot.examiner_id == me().id, ExamSlot.status != "Cancelled")
        .group_by(ExamSlot.exam_id).all()
    )
    booked_counts = dict(
        db.session.query(Booking.exam_id, func.count(Booking.id))
        .join(Booking.slot)
        .filter(ExamSlot.examiner_id == me().id, Booking.status.in_(["Booked", "Completed"]))
        .group_by(Booking.exam_id).all()
    )
    return render_template("examiner/exams.html", exams=exams_list,
                           slot_counts=slot_counts, booked_counts=booked_counts)


# ───────────────────────── Slots ─────────────────────────
@bp.route("/slots")
def slots():
    exam_id = request.args.get("exam_id", type=int)
    when = request.args.get("when", "upcoming")
    today = date.today()

    query = ExamSlot.query.filter(ExamSlot.examiner_id == me().id)
    if exam_id:
        query = query.filter(ExamSlot.exam_id == exam_id)
    if when == "upcoming":
        query = query.filter(ExamSlot.date >= today).order_by(ExamSlot.date, ExamSlot.start_time)
    elif when == "past":
        query = query.filter(ExamSlot.date < today).order_by(ExamSlot.date.desc(), ExamSlot.start_time.desc())
    else:
        query = query.order_by(ExamSlot.date.desc(), ExamSlot.start_time)

    page = query.paginate(per_page=PER_PAGE, error_out=False)
    return render_template("examiner/slots.html", page=page, exam_id=exam_id, when=when,
                           exams=_assigned_exams_query().order_by(Exam.name).all(),
                           lock_reason=_lock_reason)


@bp.route("/slots/new", methods=["GET", "POST"])
def slot_new():
    open_exams = [e for e in _assigned_exams_query().order_by(Exam.slot_creation_end).all()
                  if e.slot_creation_active()]
    if not open_exams:
        flash("None of your assigned examinations is currently open for slot creation.", "warning")
        return redirect(url_for("examiner.exams"))

    form = SlotForm()
    form.exam_id.choices = [(e.id, f"{e.course.code} — {e.name} ({e.duration_minutes} min)") for e in open_exams]
    pre = request.args.get("exam_id", type=int)
    if request.method == "GET" and pre in {e.id for e in open_exams}:
        form.exam_id.data = pre

    if form.validate_on_submit():
        exam = next(e for e in open_exams if e.id == form.exam_id.data)
        if _validate_slot(form, exam):
            slot = ExamSlot(
                exam_id=exam.id, examiner_id=me().id,
                date=form.date.data, start_time=form.start_time.data, end_time=form.end_time.data,
                capacity=form.capacity.data, available_seats=form.capacity.data,
                venue=(form.venue.data or "").strip() or None, status="Available",
            )
            db.session.add(slot)
            db.session.commit()
            flash("Slot created.", "success")
            return redirect(url_for("examiner.slots", exam_id=exam.id))
    return render_template("examiner/slot_form.html", form=form, title="Create Slot",
                           exams=open_exams, editing=False)


@bp.route("/slots/<int:slot_id>/edit", methods=["GET", "POST"])
def slot_edit(slot_id):
    slot = _own_slot(slot_id)
    reason = _lock_reason(slot)
    if reason:
        flash(f"This slot can't be edited: {reason}", "warning")
        return redirect(url_for("examiner.slots", exam_id=slot.exam_id))

    form = SlotForm(obj=slot)
    del form.exam_id                      # exam can't change on edit
    if form.validate_on_submit() and _validate_slot(form, slot.exam, slot):
        slot.date = form.date.data
        slot.start_time = form.start_time.data
        slot.end_time = form.end_time.data
        slot.capacity = form.capacity.data
        slot.available_seats = form.capacity.data    # no active bookings, so all seats free
        slot.venue = (form.venue.data or "").strip() or None
        slot.refresh_status()
        db.session.commit()
        flash("Slot updated.", "success")
        return redirect(url_for("examiner.slots", exam_id=slot.exam_id))
    return render_template("examiner/slot_form.html", form=form, title="Edit Slot",
                           exams=[slot.exam], editing=True, slot=slot)


@bp.route("/slots/<int:slot_id>/delete", methods=["POST"])
def slot_delete(slot_id):
    slot = _own_slot(slot_id)
    reason = _lock_reason(slot)
    if reason:
        flash(f"This slot can't be removed: {reason}", "danger")
    elif slot.bookings:                   # only cancelled bookings exist → keep history
        slot.status = "Cancelled"
        db.session.commit()
        flash("Slot cancelled (booking history retained).", "info")
    else:
        db.session.delete(slot)
        db.session.commit()
        flash("Slot removed.", "success")
    return redirect(url_for("examiner.slots", exam_id=slot.exam_id))


# ───────────────────────── Booked students ─────────────────────────
@bp.route("/students")
def booked_students():
    exam_id = request.args.get("exam_id", type=int)
    status = request.args.get("status", "active")
    q = request.args.get("q", "").strip()

    query = (Booking.query.join(Booking.slot).join(Booking.student).join(StudentProfile.user)
             .filter(ExamSlot.examiner_id == me().id))
    if exam_id:
        query = query.filter(Booking.exam_id == exam_id)
    if status == "active":
        query = query.filter(Booking.status.in_(["Booked", "Completed"]))
    elif status in Booking.STATUSES:
        query = query.filter(Booking.status == status)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(User.name.ilike(like), User.email.ilike(like),
                                 StudentProfile.roll_number.ilike(like)))

    page = (query.order_by(ExamSlot.date, ExamSlot.start_time, User.name)
            .paginate(per_page=PER_PAGE, error_out=False))
    return render_template("examiner/booked_students.html", page=page, slot=None,
                           exam_id=exam_id, status=status, q=q,
                           exams=_assigned_exams_query().order_by(Exam.name).all(),
                           eval_block=_eval_block_reason)


@bp.route("/slots/<int:slot_id>/students")
def slot_students(slot_id):
    slot = _own_slot(slot_id)
    bookings = sorted(slot.bookings, key=lambda b: (b.status == "Cancelled", b.student.user.name))
    return render_template("examiner/booked_students.html", slot=slot, bookings=bookings,
                           eval_block=_eval_block_reason)

# ───────────────────────── Evaluation ─────────────────────────
@bp.route("/evaluations")
def evaluations():
    tab = request.args.get("tab", "pending")
    exam_id = request.args.get("exam_id", type=int)

    if tab == "done":
        query = (Booking.query.join(Booking.slot).join(Booking.evaluation)
                 .filter(ExamSlot.examiner_id == me().id, Booking.status != "Cancelled")
                 .order_by(Evaluation.evaluated_at.desc()))
    elif tab == "upcoming":
        now = datetime.now()
        query = (Booking.query.join(Booking.slot)
                 .filter(ExamSlot.examiner_id == me().id, Booking.status == "Booked",
                         or_(ExamSlot.date > now.date(),
                             and_(ExamSlot.date == now.date(), ExamSlot.start_time > now.time())))
                 .order_by(ExamSlot.date, ExamSlot.start_time))
    else:
        tab = "pending"
        query = _pending_evaluations_query().order_by(ExamSlot.date, ExamSlot.start_time)

    if exam_id:
        query = query.filter(Booking.exam_id == exam_id)
    page = query.paginate(per_page=PER_PAGE, error_out=False)
    return render_template("examiner/evaluations.html", page=page, tab=tab, exam_id=exam_id,
                           exams=_assigned_exams_query().order_by(Exam.name).all(),
                           pending_count=_pending_evaluations_query().count(),
                           eval_block=_eval_block_reason)


@bp.route("/bookings/<int:booking_id>/evaluate", methods=["GET", "POST"])
def evaluate(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    if booking.slot.examiner_id != me().id:          # only students booked into own slots
        abort(403)

    exam = booking.exam
    rubrics = sorted(exam.rubrics, key=lambda r: r.id)
    evaluation = booking.evaluation
    reason = _eval_block_reason(booking)

    if reason and not evaluation:
        flash(f"Cannot evaluate: {reason}", "warning")
        return redirect(url_for("examiner.evaluations"))

    form = build_evaluation_form(rubrics, evaluation)

    if request.method == "POST":
        if reason:                                   # read-only view for locked evaluations
            flash(f"Cannot update: {reason}", "danger")
            return redirect(url_for("examiner.evaluate", booking_id=booking.id))
        if form.validate_on_submit():
            is_new = evaluation is None
            if is_new:
                evaluation = Evaluation(booking_id=booking.id)
                db.session.add(evaluation)

            existing = {sc.rubric_id: sc for sc in evaluation.scores}
            total = 0.0
            for r in rubrics:
                marks = float(form[f"r_{r.id}"].data)
                total += marks
                if r.id in existing:
                    existing[r.id].marks_awarded = marks
                else:
                    evaluation.scores.append(EvaluationScore(rubric_id=r.id, marks_awarded=marks))

            evaluation.examiner_id = me().id
            evaluation.total_marks = round(total, 2)
            evaluation.remarks = (form.remarks.data or "").strip() or None
            evaluation.evaluated_at = utcnow()
            booking.status = "Completed"

            db.session.add(BookingLog(booking_id=booking.id, action="evaluated" if is_new else "re-evaluated",
                                      performed_by=current_user.id,
                                      note=f"{evaluation.total_marks}/{exam.max_marks}"))
            db.session.flush()

            # Slot is Completed once every non-cancelled booking is evaluated
            slot = booking.slot
            if not any(b.status == "Booked" for b in slot.bookings):
                slot.status = "Completed"
            db.session.commit()

            flash(f"Evaluation saved for {booking.student.user.name}: "
                  f"{evaluation.total_marks}/{exam.max_marks}.", "success")
            return redirect(url_for("examiner.evaluations"))

    return render_template("examiner/evaluate.html", booking=booking, exam=exam, rubrics=rubrics,
                           form=form, evaluation=evaluation, locked=bool(reason), reason=reason)
