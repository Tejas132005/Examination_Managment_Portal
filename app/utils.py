import re

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$")
STUDENT_SUFFIX = ".study.iitm.ac.in"
STAFF_ROOT = "iitm.ac.in"


def _split(email: str):
    email = (email or "").strip().lower()
    if not _EMAIL_RE.match(email) or email.count("@") != 1:
        return None, None
    return email.split("@")


def is_valid_student_email(email: str) -> bool:
    """e.g. 23f1000001@ds.study.iitm.ac.in"""
    _, domain = _split(email)
    return bool(domain) and domain.endswith(STUDENT_SUFFIX)


def is_valid_staff_email(email: str) -> bool:
    """Examiner/Admin: iitm.ac.in or any *.iitm.ac.in, but NOT the student domain."""
    _, domain = _split(email)
    if not domain:
        return False
    if domain == "study.iitm.ac.in" or domain.endswith(STUDENT_SUFFIX):
        return False
    return domain == STAFF_ROOT or domain.endswith("." + STAFF_ROOT)