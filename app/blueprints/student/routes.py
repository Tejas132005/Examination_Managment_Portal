from flask import render_template
from . import bp
from ...decorators import role_required


@bp.route("/dashboard")
@role_required("student")
def dashboard():
    return render_template("student/dashboard.html")