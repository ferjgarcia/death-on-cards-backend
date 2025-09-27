"""Defines API routers for the app."""

from fastapi import APIRouter
from app.player.endpoints import player_router

api_router = APIRouter()

api_router.include_router(player_router)