from flask_wtf import FlaskForm
from wtforms import SelectField, DateField, TimeField, IntegerField, StringField, SubmitField
from wtforms.validators import InputRequired, NumberRange, Optional, Length


class SlotForm(FlaskForm):
    exam_id = SelectField("Examination", coerce=int, validators=[InputRequired()])
    date = DateField("Date", validators=[InputRequired()])
    start_time = TimeField("Start Time", validators=[InputRequired()])
    end_time = TimeField("End Time", validators=[InputRequired()])
    capacity = IntegerField("Maximum Students", default=1, validators=[InputRequired(), NumberRange(1, 100)])
    venue = StringField("Venue / Meeting Link", validators=[Optional(), Length(max=150)])
    submit = SubmitField("Save Slot")