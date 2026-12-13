"""Versioned API v1 router."""

from fastapi import APIRouter

from app.api.v1 import auth, github, health, repositories, settings, tasks

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(github.router)
api_router.include_router(repositories.router)
api_router.include_router(tasks.router)
api_router.include_router(settings.router)
