"""Game Schemas."""

from typing import List, Optional

from pydantic import BaseModel 

from app.game.dtos import ListGameDTO, GameStatus

class ListGameOut(BaseModel):
    """
    Schema for representing a list game
    """
    id: int
    name: str
    is_public: bool
    num_players: int
    max_players: int
