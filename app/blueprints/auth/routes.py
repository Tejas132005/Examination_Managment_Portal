from urllib.parse import urlsplit

from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from sqlalchemy.exc import IntegrityError

from . import bp
from .forms import LoginForm, StudentRegisterForm, ExaminerRegisterForm
from ...extensions import db
from ...models import User, StudentProfile, ExaminerProfile

HOME = {"admin": "admin.dashboard", "examiner": "examiner.dashboard", "student": "student.dashboard"}


def home_for(user):
    return url_for(HOME[user.role])


def _safe_next(target):
    return bool(target) and target.startswith("/") and "\\" not in target and not urlsplit(target).netloc


@bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(home_for(current_user))
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(home_for(current_user))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()
        if not user or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
        elif not user.is_active:
            flash("Your account has been deactivated. Please contact the admin.", "danger")
        else:
            login_user(user, remember=form.remember.data)
            flash(f"Welcome, {user.name}!", "success")
            nxt = request.args.get("next")
            return redirect(nxt if _safe_next(nxt) else home_for(user))
    return render_template("auth/login.html", form=form)


@bp.route("/register/student", methods=["GET", "POST"])
def register_student():
    if current_user.is_authenticated:
        return redirect(home_for(current_user))

    form = StudentRegisterForm()
    if form.validate_on_submit():
        user = User(name=form.name.data.strip(), email=form.email.data, role="student")
        user.set_password(form.password.data)
        user.student_profile = StudentProfile(roll_number=form.roll_number.data,
                                              phone=form.phone.data or None)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Email or roll number already exists.", "danger")
            return render_template("auth/register_student.html", form=form)
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register_student.html", form=form)


@bp.route("/register/examiner", methods=["GET", "POST"])
def register_examiner():
    if current_user.is_authenticated:
        return redirect(home_for(current_user))

    form = ExaminerRegisterForm()
    if form.validate_on_submit():
        user = User(name=form.name.data.strip(), email=form.email.data, role="examiner")
        user.set_password(form.password.data)
        user.examiner_profile = ExaminerProfile(
            contact=form.contact.data,
            department=form.department.data.strip(),
            designation=(form.designation.data or "").strip() or None,
            status="Pending",
        )
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("This email is already registered.", "danger")
            return render_template("auth/register_examiner.html", form=form)
        flash("Registration submitted. You can log in, but the dashboard unlocks after admin approval.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/register_examiner.html", form=form)


@bp.route("/pending")
@login_required
def pending():
    if not current_user.is_examiner:
        return redirect(home_for(current_user))
    profile = current_user.examiner_profile
    if profile and profile.is_approved:
        return redirect(url_for("examiner.dashboard"))
    return render_template("examiner/pending_approval.html", profile=profile)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))