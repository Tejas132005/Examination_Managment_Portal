import os
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, ".env"))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///emp.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    ADMIN_NAME = os.environ.get("ADMIN_NAME", "Administrator")
    ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@iitm.ac.in")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "Admin@12345")

    # Only SQLite is permitted
    if not SQLALCHEMY_DATABASE_URI.startswith("sqlite"):
        raise RuntimeError("Only SQLite is allowed for this project.")