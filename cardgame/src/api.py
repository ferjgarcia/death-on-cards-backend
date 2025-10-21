#backend/src

"""Defines API routers for the app."""

from fastapi import APIRouter
from app.game.endpoints import games_router
from app.player.endpoints import player_router
from app.card.endpoints import card_router
from app.websocket.endpoints import websocket_router

api_router = APIRouter()
api_router.include_router(games_router)
api_router.include_router(player_router)
api_router.include_router(card_router)
api_router.include_router(websocket_router)

