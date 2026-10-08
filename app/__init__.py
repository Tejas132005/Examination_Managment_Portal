from flask import Flask
from sqlalchemy import event
from sqlalchemy.engine import Engine

from config import Config
from .extensions import db, login_manager, csrf


@event.listens_for(Engine, "connect")
def _enable_sqlite_fk(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Register blueprints as you build them
    # from .blueprints.auth import bp as auth_bp;         app.register_blueprint(auth_bp)
    # from .blueprints.admin import bp as admin_bp;       app.register_blueprint(admin_bp, url_prefix="/admin")
    # from .blueprints.examiner import bp as examiner_bp; app.register_blueprint(examiner_bp, url_prefix="/examiner")
    # from .blueprints.student import bp as student_bp;   app.register_blueprint(student_bp, url_prefix="/student")
    # from .blueprints.api import bp as api_bp;           app.register_blueprint(api_bp, url_prefix="/api")

    with app.app_context():
        from . import models  # noqa: F401  (register tables)
        from .seed import seed_admin
        db.create_all()       # DB created programmatically
        seed_admin()

    return app