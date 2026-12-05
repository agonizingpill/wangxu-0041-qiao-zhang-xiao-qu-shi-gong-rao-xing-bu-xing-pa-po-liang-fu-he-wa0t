"""Evaluate one uninterrupted survey while keeping raw and inferred rises distinct."""
from hashlib import sha256
import json

from core.errors import DomainError
from core.jobs import enqueue
from domain import closures, tobit_grade, walk_legs


def enqueue_profile(conn, row):
    legs = walk_legs.list_legs(conn,row["code"])
    if not legs or legs[-1]["last_junction"] != row["destination"]:
        raise DomainError(409,"Trace the detour to its destination before scoring")
    conn.execute("UPDATE grade_detours SET phase='scoring' WHERE code=%s",(row["code"],))
    return enqueue(conn,"estimate_censored_walk",{"code":row["code"]})


def run(conn,code):
    closures.detour(conn,code,lock=True,phase="scoring")
    segments = walk_legs.list_legs(conn,code)
    calibration = conn.execute("SELECT * FROM altimeter_calibration ORDER BY ref").fetchall()
    model = tobit_grade.fit(calibration) if any(s["right_censored"] for s in segments) else None
    digest = sha256(json.dumps(calibration,sort_keys=True,separators=(",",":")).encode()).hexdigest() if model else None
    corrected = [s["read_rise_cm"] if not s["right_censored"] else tobit_grade.censored_rise(
        model,s["distance_m"]*s["drawing_grade_bp"]/100,s["distance_m"]*30) for s in segments]
    summary = conn.execute(
        "INSERT INTO detour_profiles(detour,fitted_sigma_cm,checked_samples,training_digest,total_rise_cm) "
        "VALUES (%s,%s,%s,%s,%s) RETURNING *",
        (code,model[2]*100 if model else None,len(calibration) if model else 0,digest,sum(corrected)),
    ).fetchone()
    for s,estimate in zip(segments,corrected,strict=True):
        conn.execute("INSERT INTO detour_leg_profiles(detour,seq,evaluated_rise_cm) VALUES (%s,%s,%s)",
                     (code,s["seq"],estimate))
    conn.execute("UPDATE grade_detours SET phase='scored' WHERE code=%s",(code,))
    return summary


def get(conn,code):
    row = conn.execute("SELECT * FROM detour_profiles WHERE detour=%s",(code,)).fetchone()
    if row is None:
        raise DomainError(404,"Detour grade profile has not been scored")
    return row
