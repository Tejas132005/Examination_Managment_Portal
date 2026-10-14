from flask_wtf import FlaskForm
from wtforms import (StringField, TextAreaField, IntegerField, SelectField, SubmitField,
                     EmailField, PasswordField, DateField, FloatField, SelectMultipleField)
from wtforms.widgets import ListWidget, CheckboxInput
from wtforms.validators import (DataRequired, InputRequired, Length, Optional,
                                NumberRange, Regexp, EqualTo, ValidationError)

from ...models import Course, User, Exam
from ...utils import is_valid_staff_email
from ..auth.forms import PASSWORD_RULE, PHONE_RULE


class CourseForm(FlaskForm):
    code = StringField("Course Code", validators=[
        DataRequired(), Length(2, 20),
        Regexp(r"^[A-Za-z0-9\-]+$", message="Only letters, digits and hyphens.")])
    name = StringField("Course Name", validators=[DataRequired(), Length(2, 150)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=2000)])
    credits = IntegerField("Credits", default=4, validators=[InputRequired(), NumberRange(1, 20)])
    status = SelectField("Status", choices=[(s, s) for s in Course.STATUSES])
    submit = SubmitField("Save Course")

    def __init__(self, *args, course_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._course_id = course_id

    def validate_code(self, field):
        field.data = field.data.strip().upper()
        q = Course.query.filter(Course.code == field.data)
        if self._course_id:
            q = q.filter(Course.id != self._course_id)
        if q.first():
            raise ValidationError("Course code already exists.")


class ExaminerCreateForm(FlaskForm):
    name = StringField("Full Name", validators=[DataRequired(), Length(2, 100)])
    email = EmailField("Email", validators=[DataRequired(), Length(max=120)],
                       render_kw={"pattern": r"[^@\s]+@([A-Za-z0-9\-]+\.)*iitm\.ac\.in"})
    contact = StringField("Contact Number", validators=[DataRequired(), PHONE_RULE])
    department = StringField("Department", validators=[DataRequired(), Length(max=100)])
    designation = StringField("Designation", validators=[Optional(), Length(max=100)])
    password = PasswordField("Temporary Password",
                             validators=[DataRequired(), Length(8, 128), PASSWORD_RULE])
    confirm = PasswordField("Confirm Password",
                            validators=[DataRequired(), EqualTo("password", "Passwords must match.")])
    submit = SubmitField("Add Examiner")

    def validate_email(self, field):
        field.data = field.data.strip().lower()
        if not is_valid_staff_email(field.data):
            raise ValidationError("Examiner email must end with iitm.ac.in and cannot be a student email.")
        if User.query.filter_by(email=field.data).first():
            raise ValidationError("This email is already registered.")


class MultiCheckboxField(SelectMultipleField):
    widget = ListWidget(prefix_label=False)
    option_widget = CheckboxInput()


class ExamForm(FlaskForm):
    course_id = SelectField("Course", coerce=int, validators=[InputRequired()])
    name = StringField("Examination Name", validators=[DataRequired(), Length(2, 150)])
    exam_type = SelectField("Examination Type", choices=[(t, t) for t in Exam.TYPES])
    description = TextAreaField("Description / Instructions", validators=[Optional(), Length(max=2000)])
    duration_minutes = IntegerField("Duration (minutes)", validators=[InputRequired(), NumberRange(5, 600)])
    max_marks = IntegerField("Maximum Marks", validators=[InputRequired(), NumberRange(1, 1000)])

    slot_creation_start = DateField("Slot Creation Start", validators=[InputRequired()])
    slot_creation_end = DateField("Slot Creation End", validators=[InputRequired()])
    booking_start = DateField("Slot Booking Start", validators=[InputRequired()])
    booking_end = DateField("Slot Booking End", validators=[InputRequired()])

    examiner_ids = MultiCheckboxField("Assigned Examiners", coerce=int, validators=[Optional()])
    submit = SubmitField("Save Examination")

    def validate(self, extra_validators=None):
        if not super().validate(extra_validators):
            return False
        ok = True
        if self.slot_creation_end.data < self.slot_creation_start.data:
            self.slot_creation_end.errors.append("Must be on or after slot creation start.")
            ok = False
        if self.booking_start.data < self.slot_creation_end.data:
            self.booking_start.errors.append("Booking must start on or after slot creation ends.")
            ok = False
        if self.booking_end.data < self.booking_start.data:
            self.booking_end.errors.append("Must be on or after booking start.")
            ok = False
        return ok


class RubricForm(FlaskForm):
    criterion_name = StringField("Criterion Name", validators=[DataRequired(), Length(2, 150)])
    max_marks = FloatField("Maximum Marks", validators=[InputRequired(), NumberRange(min=0.5, max=1000)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Save Criterion")

class RescheduleForm(FlaskForm):
    slot_id = SelectField("New Slot", coerce=int, validators=[InputRequired()])
    reason = TextAreaField("Reason", validators=[DataRequired(), Length(3, 255)])
    submit = SubmitField("Reschedule Booking")


class ChangeExaminerForm(FlaskForm):
    examiner_id = SelectField("New Examiner", coerce=int, validators=[InputRequired()])
    reason = TextAreaField("Reason", validators=[DataRequired(), Length(3, 255)])
    submit = SubmitField("Change Examiner")
