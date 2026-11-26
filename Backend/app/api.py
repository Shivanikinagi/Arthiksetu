"""Versioned API router. Every route here requires a signed-in user."""

from fastapi import APIRouter

from app.routers import ingest, ledger, me

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(me.router)
api_router.include_router(ledger.router)
api_router.include_router(ingest.router)
