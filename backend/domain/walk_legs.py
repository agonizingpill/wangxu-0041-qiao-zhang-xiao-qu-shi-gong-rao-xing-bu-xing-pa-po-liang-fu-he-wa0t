"""Build a connected path while preserving the instrument ceiling on field readings."""
from pydantic import BaseModel, Field
from core.errors import DomainError
from domain import closures

CAP_CM = 450


class LegInput(BaseModel):
    first_junction: closures.Code
    last_junction: closures.Code
    distance_m: int = Field(ge=5,le=1000,strict=True)
    drawing_grade_bp: int = Field(ge=0,le=3000,strict=True)
    read_rise_cm: int = Field(ge=0,le=CAP_CM,strict=True)
    right_censored: bool


def list_legs(conn, code):
    return conn.execute("SELECT * FROM walking_legs WHERE detour=%s ORDER BY seq",(code,)).fetchall()


def add(conn, detour, data):
    legs = list_legs(conn,detour["code"])
    first = legs[-1]["last_junction"] if legs else detour["origin"]
    prior = {x["first_junction"] for x in legs} | {first}
    if first != data.first_junction or data.last_junction in prior or first == detour["destination"]:
        raise DomainError(409,"Route legs must connect in sequence without revisiting a junction")
    work = closures.permit(conn,detour["permit"])
    if {data.first_junction,data.last_junction} == {work["closed_from"],work["closed_to"]}:
        raise DomainError(409,"Detour cannot use the barricaded closure edge")
    if data.right_censored != (data.read_rise_cm == CAP_CM):
        raise DomainError(409,"An altimeter ceiling reading must be marked right-censored")
    if data.read_rise_cm > data.distance_m*30:
        raise DomainError(409,"Observed rise conflicts with the plausible grade range")
    return conn.execute(
        "INSERT INTO walking_legs(detour,seq,first_junction,last_junction,distance_m,drawing_grade_bp,read_rise_cm,"
        "right_censored) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (detour["code"],len(legs)+1,data.first_junction,data.last_junction,data.distance_m,
         data.drawing_grade_bp,data.read_rise_cm,data.right_censored),
    ).fetchone()
