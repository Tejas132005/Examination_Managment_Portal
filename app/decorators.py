from functools import wraps
from flask import abort, redirect, url_for
from flask_login import current_user, login_required


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return f(*args, **kwargs)
        return wrapped
    return decorator


def approved_examiner_required(f):
    @wraps(f)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_examiner:
            abort(403)
        profile = current_user.examiner_profile
        if not profile or not profile.is_approved:
            return redirect(url_for("auth.pending"))
        return f(*args, **kwargs)
    return wrapped