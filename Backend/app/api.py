"""Versioned API router. Every route here requires a signed-in user."""

from fastapi import APIRouter

from app.routers import me

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(me.router)
