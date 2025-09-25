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
class ListGameDTO: #en un futuro esto puede ser un GeneralGameDTO pq quizas lo usemos en mas endpoints, no es propio de listar
    id: int
    name: str
    is_public: bool
    num_players: int
    max_players: int
    status: GameStatus

    
    
