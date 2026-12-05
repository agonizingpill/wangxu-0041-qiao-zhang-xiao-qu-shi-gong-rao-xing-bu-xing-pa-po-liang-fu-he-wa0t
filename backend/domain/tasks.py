"""Dispatch the censored grade profile worker."""
from core.errors import DomainError
from domain.grade_profiles import run as profile


def run(conn,kind,payload):
    if kind=="estimate_censored_walk":
        return profile(conn,payload["code"])
    raise DomainError(422,"Unknown detour worker request")
