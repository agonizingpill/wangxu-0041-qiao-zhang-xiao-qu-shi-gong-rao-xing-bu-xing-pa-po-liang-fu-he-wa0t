"""Log a physical barrier check independent of the predicted grade profile."""
from pydantic import BaseModel, Field
from core.errors import DomainError
from domain import closures, walk_legs


class Recapture(BaseModel):
    seq: int = Field(ge=1,le=1000,strict=True)
    measured_cm: int = Field(ge=450,le=30_000,strict=True)


class WalkInput(BaseModel):
    ref: closures.Code
    observed_through: int = Field(ge=1,le=1000,strict=True)
    barrier_clear: bool
    recapture_rises: list[Recapture] = Field(default_factory=list,max_length=100)


def record(conn,row,data,actor):
    legs = walk_legs.list_legs(conn,row["code"])
    if data.observed_through > len(legs):
        raise DomainError(409,"Patrol checkpoint is outside the mapped detour")
    if data.barrier_clear and data.observed_through < len(legs):
        raise DomainError(409,"Declare clear only after walking all detour legs")
    censored_legs = {row["seq"]:row for row in legs if row["right_censored"] and row["seq"]<=data.observed_through}
    placed = {item.seq:item.measured_cm for item in data.recapture_rises}
    if len(placed) != len(data.recapture_rises) or not set(placed) <= set(censored_legs):
        raise DomainError(409,"Range-extension evidence must reference distinct observed clipped legs")
    if data.barrier_clear and set(placed) != set(censored_legs):
        raise DomainError(409,"Repeat each clipped reading with long-range equipment before clearing the walk")
    if any(measured>censored_legs[seq]["distance_m"]*30 for seq,measured in placed.items()):
        raise DomainError(409,"A replacement reading exceeds plausible rise for that leg")
    walk = conn.execute(
        "INSERT INTO closure_walks(ref,detour,observed_through,barrier_clear,escorted_by) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING *",
        (data.ref,row["code"],data.observed_through,data.barrier_clear,actor),
    ).fetchone()
    for seq,measured in placed.items():
        conn.execute("INSERT INTO recaptured_rises(walk_ref,detour,seq,measured_cm) VALUES (%s,%s,%s,%s)",
                     (data.ref,row["code"],seq,measured))
    return walk


def get(conn,code,ref):
    row = conn.execute("SELECT * FROM closure_walks WHERE detour=%s AND ref=%s",(code,ref)).fetchone()
    if row is None:
        raise DomainError(404,"Barrier walk does not belong to this detour")
    return row
