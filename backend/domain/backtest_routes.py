"""Open, score and read permit-wide backtests of the censored slope estimate."""
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain import backtests, closures

router = APIRouter(prefix="/backtests", tags=["Backtest of the censored slope estimate"])


class BatchInput(BaseModel):
    permit: closures.Code
    cutoff_at: datetime | None = None


@router.post("", status_code=201)
def open_batch(data: BatchInput, user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return backtests.open_batch(conn, data, user["username"])


@router.get("")
def list_batches(permit: closures.Code | None = None, _user=Depends(allow())):
    with transaction() as conn:
        if permit is None:
            rows = conn.execute("SELECT * FROM backtest_batches ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM backtest_batches WHERE permit=%s ORDER BY id DESC", (permit,)
            ).fetchall()
        return {"batches": rows}


@router.get("/{batch_id}")
def read(batch_id: int, _user=Depends(allow())):
    with transaction() as conn:
        summary = backtests.summary(conn, batch_id)
        summary["samples"] = backtests.samples(conn, batch_id)
        return summary


@router.post("/{batch_id}/score")
def score(batch_id: int, _user=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        backtests.score(conn, batch_id)
        summary = backtests.summary(conn, batch_id)
        summary["samples"] = backtests.samples(conn, batch_id)
        return summary


@router.get("/{batch_id}/detours/{code}")
def detour(batch_id: int, code: closures.Code, _user=Depends(allow())):
    with transaction() as conn:
        backtests.batch_row(conn, batch_id)
        result = conn.execute(
            "SELECT * FROM backtest_detour_results WHERE batch_id=%s AND detour=%s",
            (batch_id, code),
        ).fetchone()
        if result is None:
            raise DomainError(404, "This detour is not part of the batch")
        return {
            "result": result,
            "legs": conn.execute(
                "SELECT * FROM backtest_leg_observations WHERE batch_id=%s AND detour=%s ORDER BY seq",
                (batch_id, code),
            ).fetchall(),
            "samples": backtests.samples(conn, batch_id, code),
        }
