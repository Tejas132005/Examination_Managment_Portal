from flask import current_app
from .extensions import db
from .models import User
from .utils import is_valid_staff_email

def seed_admin():
    if User.query.filter_by(role="admin").first():
        return
    cfg = current_app.config
    email = cfg["ADMIN_EMAIL"].strip().lower()
    if not is_valid_staff_email(email):
        raise ValueError("ADMIN_EMAIL must end with iitm.ac.in (and not be a student address).")
    admin = User(name=cfg["ADMIN_NAME"], email=email, role="admin")
    admin.set_password(cfg["ADMIN_PASSWORD"])
    db.session.add(admin)
    db.session.commit()