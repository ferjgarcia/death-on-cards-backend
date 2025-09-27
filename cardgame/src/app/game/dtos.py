# backend/src/app/game/dtos.py

"""Defines data transfer objects for game (DTOs)"""

from dataclasses import dataclass
from dataclasses import field as dataclass_field
from enum import Enum

class GameStatus(str, Enum):
    CREATED = "CREATED"
    IN_PROGRESS = "IN PROGRESS"
    FINISHED = "FINISHED"
    # CANCELED = 4 proxima funcionalidad

@dataclass
class ListGameDTO:
    name: str
    is_public: bool
    players: int
    status: GameStatus


@dataclass
class InGameDTO:
    player_turn: int
    status: GameStatus
    # players: int PREGUNTAR A FRONTEND SI QUIERE
  
@dataclass
class CreateGameRequestDTO:
    """DTO de entrada: petición del frontend"""
    partyname: str
    maxplayer: str
 
@dataclass   
class CreateGameResponseDTO:
    """DTO de salida: respuesta al frontend"""
    party_id: int

@dataclass
class CreateGame:
    name: str
    is_public: bool
    max_players: int
    status: GameStatus  
    