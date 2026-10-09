from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField, EmailField
from wtforms.validators import DataRequired, Length, EqualTo, Optional, Regexp, ValidationError

from ...models import User, StudentProfile
from ...utils import is_valid_student_email, is_valid_staff_email

PASSWORD_RULE = Regexp(r"^(?=.*[A-Za-z])(?=.*\d).+$",
                       message="Password must contain at least one letter and one digit.")
PHONE_RULE = Regexp(r"^\+?\d{10,13}$", message="Enter a valid phone number (10–13 digits).")


class LoginForm(FlaskForm):
    email = EmailField("Email", validators=[DataRequired(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Remember me")
    submit = SubmitField("Login")


class _RegisterBase(FlaskForm):
    name = StringField("Full Name", validators=[DataRequired(), Length(2, 100)])
    email = EmailField("Email", validators=[DataRequired(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(8, 128), PASSWORD_RULE])
    confirm = PasswordField("Confirm Password",
                            validators=[DataRequired(), EqualTo("password", "Passwords must match.")])

    def _check_unique_email(self, field):
        field.data = field.data.strip().lower()
        if User.query.filter_by(email=field.data).first():
            raise ValidationError("This email is already registered.")


class StudentRegisterForm(_RegisterBase):
    email = EmailField(
        "Email", validators=[DataRequired(), Length(max=120)],
        description="Must end with .study.iitm.ac.in (e.g. 23f1000001@ds.study.iitm.ac.in)",
        render_kw={"pattern": r"[^@\s]+@[A-Za-z0-9.\-]+\.study\.iitm\.ac\.in",
                   "title": "Use your IITM student email (…@xx.study.iitm.ac.in)"},
    )
    roll_number = StringField("Roll Number", validators=[
        DataRequired(), Length(max=30),
        Regexp(r"^[A-Za-z0-9]+$", message="Roll number must be alphanumeric.")])
    phone = StringField("Phone", validators=[Optional(), PHONE_RULE])
    submit = SubmitField("Register as Student")

    def validate_email(self, field):
        if not is_valid_student_email(field.data):
            raise ValidationError("Student email must end with .study.iitm.ac.in")
        self._check_unique_email(field)

    def validate_roll_number(self, field):
        field.data = field.data.strip().upper()
        if StudentProfile.query.filter_by(roll_number=field.data).first():
            raise ValidationError("This roll number is already registered.")


class ExaminerRegisterForm(_RegisterBase):
    email = EmailField(
        "Email", validators=[DataRequired(), Length(max=120)],
        description="Must be an IITM faculty email ending with iitm.ac.in (not a student email)",
        render_kw={"pattern": r"[^@\s]+@([A-Za-z0-9\-]+\.)*iitm\.ac\.in",
                   "title": "Use your IITM faculty email (…@iitm.ac.in)"},
    )
    contact = StringField("Contact Number", validators=[DataRequired(), PHONE_RULE])
    department = StringField("Department", validators=[DataRequired(), Length(max=100)])
    designation = StringField("Designation", validators=[Optional(), Length(max=100)])
    submit = SubmitField("Register as Examiner")

    def validate_email(self, field):
        if not is_valid_staff_email(field.data):
            raise ValidationError("Examiner email must end with iitm.ac.in and cannot be a student email.")
        self._check_unique_email(field)