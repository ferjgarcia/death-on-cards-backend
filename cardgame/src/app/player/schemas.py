"""Player Schemas."""
from datetime import date
from app.player.dtos import PlayerDTO, Rol
from app.game.dtos import GameStatus
from pydantic import BaseModel, ConfigDict
from typing import List, Optional

class PlayerIn(BaseModel):
    """
    Schema for representing a inbound Player
    """
    name: str
    avatar_id: int
    birthday: date
    
    # Esto le permite a Pydantic leer los datos desde un objeto (ej: un modelo SQLAlchemy)
    model_config = ConfigDict(from_attributes=True)
        
class PlayerInGameResponse(BaseModel):
    id: int
    name: str
    is_host: bool
    rol: Optional[Rol] = None
    avatar_id: int
    birthday: date

    model_config = ConfigDict(from_attributes=True)

# Deberia tomarlo de GameDTO
class GameStateResponse(BaseModel):
    id: int
    name: str
    status: GameStatus
    player: List[PlayerInGameResponse]
    token: str

    model_config = ConfigDict(from_attributes=True)
