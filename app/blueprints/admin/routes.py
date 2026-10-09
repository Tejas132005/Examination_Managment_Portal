from flask import render_template
from . import bp
from ...decorators import role_required


@bp.route("/dashboard")
@role_required("admin")
def dashboard():
    return render_template("admin/dashboard.html")