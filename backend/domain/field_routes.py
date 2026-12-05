"""Walk-check the route and publish the signed notice."""
from fastapi import APIRouter, Depends
from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain import closure_walks,closures,notice_gate

router=APIRouter(prefix="/detours/{code}",tags=["Physical walking evidence and notice"])


@router.post("/walks",status_code=201)
def walk(code: closures.Code,data: closure_walks.WalkInput,user=Depends(allow("operator"))):
    with transaction() as conn:
        return closure_walks.record(conn,closures.detour(conn,code,lock=True,phase="scored"),data,user["username"])


@router.get("/walks")
def walks(code: closures.Code,_user=Depends(allow())):
    with transaction() as conn:
        closures.detour(conn,code)
        return {"walks":conn.execute("SELECT * FROM closure_walks WHERE detour=%s ORDER BY ref",(code,)).fetchall(),
                "recaptured_rises":conn.execute(
                    "SELECT * FROM recaptured_rises WHERE detour=%s ORDER BY walk_ref,seq",(code,)
                ).fetchall()}


@router.post("/notice",status_code=201)
def publish(code: closures.Code,data: notice_gate.NoticeInput,user=Depends(allow("admin"))):
    with transaction() as conn:
        return notice_gate.issue(conn,closures.detour(conn,code,lock=True,phase="scored"),data,user["username"])


@router.get("/notice")
def notice(code: closures.Code,_user=Depends(allow())):
    with transaction() as conn:
        closures.detour(conn,code)
        row = conn.execute("SELECT * FROM signed_detour_notices WHERE detour=%s",(code,)).fetchone()
        if row is None:
            raise DomainError(404,"No detour notice has been signed")
        return row
