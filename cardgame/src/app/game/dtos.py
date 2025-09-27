"""Defines data transfer objects for game (DTOs)"""

from dataclasses import dataclass
from dataclasses import field as dataclass_field
from enum import Enum

class GameStatus(str, Enum):
    CREATED = "CREATED"
    IN_PROGRESS = "IN_PROGRESS"
    FINISHED = "FINISHED"

    
    
