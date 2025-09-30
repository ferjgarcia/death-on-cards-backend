"""Defines data transfer objects for player (DTOs)"""

from dataclasses import dataclass
from datetime import date
from typing import Optional
from enum import Enum

class Rol(str, Enum):
    MURDERER = "MURDERER"
    DETECTIVE = "DETECTIVE"
    ACCOMPLICE = "ACCOMPLICE"

@dataclass
class PlayerDTO:
    name: str
    avatar_id: int
    birthday: date
    rol: Rol
    is_host: bool



    
