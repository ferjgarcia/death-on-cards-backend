# backend/cardgame/src/app/game

"""Game Schemas."""

from pydantic import BaseModel, Field

# ACA TOMY

class CreateGameRequest(BaseModel):
    name: str = Field(..., max_length=20)
    max_players: int = Field(..., ge=2, le=6)

class GameCreatedResponse(BaseModel):
    game_id: int
    max_players: int
    name: str



