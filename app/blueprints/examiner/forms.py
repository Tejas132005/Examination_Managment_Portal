from flask_wtf import FlaskForm
from wtforms import (SelectField, DateField, TimeField, IntegerField, StringField, SubmitField,
                     FloatField, TextAreaField)
from wtforms.validators import InputRequired, NumberRange, Optional, Length


class SlotForm(FlaskForm):
    exam_id = SelectField("Examination", coerce=int, validators=[InputRequired()])
    date = DateField("Date", validators=[InputRequired()])
    start_time = TimeField("Start Time", validators=[InputRequired()])
    end_time = TimeField("End Time", validators=[InputRequired()])
    capacity = IntegerField("Maximum Students", default=1, validators=[InputRequired(), NumberRange(1, 100)])
    venue = StringField("Venue / Meeting Link", validators=[Optional(), Length(max=150)])
    submit = SubmitField("Save Slot")

class EvaluationForm(FlaskForm):
    remarks = TextAreaField("Remarks / Feedback", validators=[Optional(), Length(max=2000)])
    submit = SubmitField("Submit Evaluation")


def build_evaluation_form(rubrics, evaluation=None):
    """Create a form with one marks field per rubric criterion (field name: r_<rubric_id>)."""
    class _Form(EvaluationForm):
        pass

    for r in rubrics:
        setattr(_Form, f"r_{r.id}", FloatField(
            r.criterion_name,
            validators=[InputRequired(message="Marks required."),
                        NumberRange(0, r.max_marks, message=f"Must be between 0 and {r.max_marks}.")],
            render_kw={"type": "number", "step": "0.5", "min": 0, "max": r.max_marks},
        ))

    data = {}
    if evaluation:
        data["remarks"] = evaluation.remarks
        for sc in evaluation.scores:
            data[f"r_{sc.rubric_id}"] = sc.marks_awarded
    return _Form(data=data)
