"""Run the altimeter estimate and expose bounds and per-leg evidence."""
from fastapi import APIRouter, Depends
from core.access import allow
from core.db import transaction
from domain import closures, grade_profiles

router = APIRouter(prefix="/detours/{code}/profile",tags=["Censored grade estimation"])


@router.post("",status_code=202)
def submit(code: closures.Code,_user=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return grade_profiles.enqueue_profile(conn,closures.detour(conn,code,lock=True,phase="mapping"))


@router.get("")
def read(code: closures.Code,_user=Depends(allow())):
    with transaction() as conn:
        closures.detour(conn,code)
        profile = grade_profiles.get(conn,code)
        measures = conn.execute(
            "SELECT l.seq,l.first_junction,l.last_junction,l.read_rise_cm,l.right_censored,p.evaluated_rise_cm "
            "FROM walking_legs l JOIN detour_leg_profiles p USING(detour,seq) "
            "WHERE l.detour=%s ORDER BY l.seq",(code,),
        ).fetchall()
        return {"profile":profile,"segments":measures}
