"""Detour mapping, censored scoring and notice endpoints."""
from fastapi import APIRouter
from domain import backtest_routes,field_routes,leg_routes,permit_routes,scoring_routes

router=APIRouter()
for module in (permit_routes,leg_routes,scoring_routes,field_routes,backtest_routes):
    router.include_router(module.router)
