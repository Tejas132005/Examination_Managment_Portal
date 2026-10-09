from flask import render_template
from . import bp
from ...decorators import approved_examiner_required


@bp.route("/dashboard")
@approved_examiner_required
def dashboard():
    return render_template("examiner/dashboard.html")