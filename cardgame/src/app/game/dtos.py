# backend/cardgame/src/app/game

"""Defines data transfer objects for game (DTOs)"""

from dataclasses import field as dataclass_field
from dataclasses import dataclass
from enum import Enum

class GameStatus(str, Enum):
    CREATED = "CREATED"
    IN_PROGRESS = "IN PROGRESS"
    FINISHED = "FINISHED"
    
@dataclass
class ListGameDTO: 
    id: int
    name: str
    is_public: bool
    num_players: int
    max_players: int
    status: GameStatus

@dataclass
class CreateGameRequestDTO:
    """DTO de entrada: petición del frontend"""
    game_name: str
    max_players: int
 
@dataclass   
class CreateGameResponseDTO:
    """DTO de salida: respuesta al frontend"""
    game_id: int

    
