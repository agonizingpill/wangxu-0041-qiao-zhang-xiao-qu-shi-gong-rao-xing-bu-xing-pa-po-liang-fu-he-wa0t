"""Add and read surveyed sections of a proposed detour."""
from fastapi import APIRouter,Depends
from core.access import allow
from core.db import transaction
from domain import closures, walk_legs

router = APIRouter(prefix="/detours/{code}/legs",tags=["Connected walking legs"])


@router.post("",status_code=201)
def add(code: closures.Code,data: walk_legs.LegInput,_user=Depends(allow("operator","admin"))):
    with transaction() as conn:
        return walk_legs.add(conn,closures.detour(conn,code,lock=True,phase="mapping"),data)


@router.get("")
def list_legs(code: closures.Code,_user=Depends(allow())):
    with transaction() as conn:
        closures.detour(conn,code)
        return {"legs":walk_legs.list_legs(conn,code)}
