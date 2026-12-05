"""Manage official closure edges and candidate walking connections."""
from fastapi import APIRouter, Depends
from core.access import allow
from core.db import transaction
from domain import closures

router = APIRouter(tags=["Construction closures and walking detours"])


@router.post("/closures",status_code=201)
def permit(data: closures.PermitInput,_user=Depends(allow("admin"))):
    with transaction() as conn:
        return closures.register(conn,data)


@router.post("/detours",status_code=201)
def plan(data: closures.PlanInput,_user=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return closures.plan(conn,data)


@router.get("/detours/{code}")
def detail(code: closures.Code,_user=Depends(allow())):
    with transaction() as conn:
        row = closures.detour(conn,code)
        return {"detour":row,"permit":closures.permit(conn,row["permit"])}
