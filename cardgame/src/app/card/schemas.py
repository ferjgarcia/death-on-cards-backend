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
    Muestra el conteo del mazo principal y las cinco cartas superiores del descarte.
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
    player_id: int | None = None

    model_config = ConfigDict(from_attributes=True) 

class SetResponse(BaseModel):
    Cards: List[CardSchema]
    
class StealRequest(BaseModel):
    card_event_id: int 
    cards_id: List[int] 

class StolenResponse(BaseModel):
    stolen_cards: List[CardSchema]

class SetSchema(BaseModel):
    id: int
    name: str
    
class LookIntoAshesRequest(BaseModel):
    """Solicitud para jugar la carta Look into the Ashes."""
    card_event_id: int 

class TopDiscardItem(BaseModel):
    """Modelo para un elemento individual en la lista de descarte superior."""
    name: str

class TopDiscardsLastFiveResponse(BaseModel):
    """Respuesta que retorna de manera privada las ultimas 5 cartas del mazo de descarte."""
    top_discards: List[TopDiscardItem]

