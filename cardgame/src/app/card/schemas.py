# backend/cardgame/src/app/card

"""Card Schemas"""

from pydantic import BaseModel, ConfigDict
from app.card.dtos import CardType, Ubication
from typing import List

class CardOut(BaseModel):
    id: int
    name: str
    type: CardType
    # ubication: Ubication
    # is_visible: bool
    
    
class DiscardCardRequest(BaseModel):
    cards_id: List[int]
    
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
    
class SetRequest(BaseModel):
    cards_id: List[int]

class CardSchema(BaseModel):
    id: int
    name: str
    type: CardType
    ubication: Ubication
    is_visible: bool
    game_id: int
    player_id: int | None = None # Puede ser None si no tiene dueño

    model_config = ConfigDict(from_attributes=True) 

class SetResponse(BaseModel):
    Cards: List[CardSchema]
    
class StealRequest(BaseModel):
    cards_id: List[int] #ID de las cartas que componen al set

class StolenResponse(BaseModel):
    stolen_cards: List[CardSchema]

class SetSchema:
    id: int
    name: str

