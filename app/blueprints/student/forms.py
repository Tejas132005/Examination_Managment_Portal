from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Length, Optional, EqualTo

from ..auth.forms import PASSWORD_RULE, PHONE_RULE


class ProfileForm(FlaskForm):
    name = StringField("Full Name", validators=[DataRequired(), Length(2, 100)])
    phone = StringField("Phone", validators=[Optional(), PHONE_RULE])
    submit = SubmitField("Save Profile")


class PasswordForm(FlaskForm):
    current_password = PasswordField("Current Password", validators=[DataRequired()])
    new_password = PasswordField("New Password", validators=[DataRequired(), Length(8, 128), PASSWORD_RULE])
    confirm = PasswordField("Confirm New Password",
                            validators=[DataRequired(), EqualTo("new_password", "Passwords must match.")])
    submit = SubmitField("Change Password")
