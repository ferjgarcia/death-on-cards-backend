# backend/cardgame/src/app/game

"""Game Schemas."""

from pydantic import BaseModel, Field
from app.game.dtos import ListGameDTO, GameStatus
from typing import List

class ListGameOut(BaseModel):
    """
    Schema for representing a list game
    """
    id: int
    name: str
    is_public: bool
    num_players: int
    max_players: int

class CreateGameRequest(BaseModel):
    name: str = Field(..., max_length=20)
    max_players: int = Field(..., ge=2, le=6)

class GameCreatedResponse(BaseModel):
    game_id: int
    max_players: int
    name: str



