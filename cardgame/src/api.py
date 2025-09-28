#backend/src

"""Defines API routers for the app."""

from fastapi import APIRouter
from app.game.endpoints import games_router

api_router = APIRouter()
api_router.include_router(games_router)