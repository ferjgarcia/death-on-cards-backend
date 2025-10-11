# backend/cardgame/src/app/card

"""Card Schemas"""

from pydantic import BaseModel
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