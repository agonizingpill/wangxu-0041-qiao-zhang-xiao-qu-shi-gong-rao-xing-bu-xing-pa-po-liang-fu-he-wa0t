"""Issue a construction notice with a separately walked and bounded route."""
from pydantic import BaseModel
from core.errors import DomainError
from domain import closure_walks,closures,grade_profiles


class NoticeInput(BaseModel):
    notice_ref: closures.Code
    walk_ref: closures.Code
    notice_note: closures.Label


def issue(conn,row,data,actor):
    walk = closure_walks.get(conn,row["code"],data.walk_ref)
    if not walk["barrier_clear"] or walk["escorted_by"] == actor:
        raise DomainError(409,"Notice needs an independent full barrier-free walk log")
    profile = grade_profiles.get(conn,row["code"])
    corrections = conn.execute(
        "SELECT r.measured_cm,p.evaluated_rise_cm FROM recaptured_rises r JOIN detour_leg_profiles p "
        "USING(detour,seq) WHERE r.walk_ref=%s",(data.walk_ref,),
    ).fetchall()
    reviewed_total = profile["total_rise_cm"] + sum(x["measured_cm"]-x["evaluated_rise_cm"] for x in corrections)
    if reviewed_total > row["rise_budget_cm"]:
        raise DomainError(409,"Assessed ascent exceeds the approved detour climb budget")
    record = conn.execute(
        "INSERT INTO signed_detour_notices(detour,notice_ref,credited_walk,total_rise_cm,notice_note,signed_by) "
        "VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
        (row["code"],data.notice_ref,data.walk_ref,reviewed_total,data.notice_note,actor),
    ).fetchone()
    conn.execute("UPDATE grade_detours SET phase='announced' WHERE code=%s",(row["code"],))
    return record
