"""Declare the closure, its prohibited edge, and a bounded detour study."""
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints
from core.errors import DomainError

Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9-]{2,35}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True,min_length=3,max_length=150)]


class PermitInput(BaseModel):
    permit: Code
    street_label: Label
    closed_from: Code
    closed_to: Code


class PlanInput(BaseModel):
    code: Code
    permit: Code
    origin: Code
    destination: Code
    rise_budget_cm: int = Field(ge=100,le=100000,strict=True)


def permit(conn, code):
    row = conn.execute("SELECT * FROM work_closures WHERE permit=%s",(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Work closure permit not registered")
    return row


def register(conn, data):
    if data.closed_from == data.closed_to:
        raise DomainError(422,"Closure endpoints must be different")
    return conn.execute(
        "INSERT INTO work_closures(permit,street_label,closed_from,closed_to) VALUES (%s,%s,%s,%s) RETURNING *",
        (data.permit,data.street_label,data.closed_from,data.closed_to),
    ).fetchone()


def plan(conn, data):
    permit(conn,data.permit)
    if data.origin == data.destination:
        raise DomainError(422,"Detour must serve two distinct access points")
    return conn.execute(
        "INSERT INTO grade_detours(code,permit,origin,destination,rise_budget_cm) VALUES (%s,%s,%s,%s,%s) RETURNING *",
        (data.code,data.permit,data.origin,data.destination,data.rise_budget_cm),
    ).fetchone()


def detour(conn, code, *, lock=False, phase=None):
    suffix = " FOR UPDATE" if lock else " FOR SHARE"
    row = conn.execute("SELECT * FROM grade_detours WHERE code=%s"+suffix,(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Detour study is not registered")
    if phase is not None and row["phase"]!=phase:
        raise DomainError(409,f"This operation requires {phase} detour")
    return row
