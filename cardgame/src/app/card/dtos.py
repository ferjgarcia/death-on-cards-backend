"""Defines data transfer objects for cards (DTOs)"""

from dataclasses import dataclass
from enum import Enum

class CardType(str, Enum):
    DETECTIVE = "DETECTIVE"
    EVENT = "EVENT"
    SECRET = "SECRET"
    DEVIOUS = "DEVIOUS"
    INSTANT = "INSTANT"
    FINAL_CARD = "FINAL CARD"

class Ubication(str, Enum):
    DECK = "DECK"
    SECRET = "SECRET"
    DISCARD = "DISCARD"
    HAND = "HAND"
    #proximamente en algun set

@dataclass
class CardDTO:
    id: int
    name: str
    type: CardType
    ubication: Ubication
    is_visible: bool