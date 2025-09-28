# backend/cardgame/src/app/game

"""Defines data transfer objects for game (DTOs)"""

from dataclasses import dataclass
from enum import Enum

class GameStatus(str, Enum):
    CREATED = "CREATED"
    IN_PROGRESS = "IN PROGRESS"
    FINISHED = "FINISHED"
    
#aca tomy

@dataclass
class CreateGameRequestDTO:
    """DTO de entrada: petición del frontend"""
    partyname: str
    maxplayer: str
 
@dataclass   
class CreateGameResponseDTO:
    """DTO de salida: respuesta al frontend"""
    party_id: int

    