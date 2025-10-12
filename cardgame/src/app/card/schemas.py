# backend/cardgame/src/app/card

"""Card Schemas"""

from pydantic import BaseModel
from app.card.dtos import CardType
from typing import List

class CardOut(BaseModel):
    id: int
    name: str
    type: CardType
    # ubication: Ubication
    # is_visible: bool
    
class DiscardCardName(BaseModel):
    """Modelo para representar solo el nombre de una carta descartada."""
    name: str

class DeckStateResponse(BaseModel):
    """
    Modelo de respuesta para el estado del mazo.
    Muestra el conteo del mazo principal y las tres cartas superiores del descarte.
    """
    deck_count: int
    top_discards: List[DiscardCardName]
    