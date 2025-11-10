"""Card Schemas"""

from pydantic import BaseModel, ConfigDict
from app.card.dtos import CardType, Ubication
from typing import List, Optional


class CardOut(BaseModel):
    """Schema for card data exposed to the user (minimal information)."""

    id: int
    name: str
    type: CardType
    # ubication: Ubication
    # is_visible: bool


class DiscardCardRequest(BaseModel):
    cards_id: List[int]


class DiscardCardName(BaseModel):
    """Model to represent only the name of a discarded card."""

    name: str


class DeckStateResponse(BaseModel):
    """
    Response model for the deck state.
    Shows the main deck count and the top discard cards.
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
    """Request to play the 'Look into the Ashes' event card."""
    card_event_id: int
    selected_card_id: Optional[int] = None


class RevealSecretCardRequest(BaseModel):
    """Model to hold the target player and card index to reveal."""
    target_player_id: int
    # set_player_id: int  
    card_index: int
    
class RevealSecretCardResponse(BaseModel):
    """Response model for revealing a secret card."""
    revealed_card: CardOut
    target_player_id: int
    card_index: Optional[int] = None 


class TransferRevealedSecretRequest(BaseModel):
    """
    Model for 'And Then There Was One More' event.
    Transfers a revealed secret card to another player's secrets (face down).
    """
    card_event_id: int  # ID de la carta de evento que se está jugando
    source_player_id: int  # ID del jugador de quien se toma la carta revelada
    revealed_card_index: int  # Índice de la carta revelada que se va a transferir
    target_player_id: int  # ID del jugador que recibirá la carta en sus secretos 


class HideSecretCardRequest(BaseModel):
    """
    Model for 'Parker Pyne' detective set.
    Hides a revealed secret card (makes it secret again).
    """
    target_player_id: int  # ID del jugador cuya carta se va a ocultar
    card_index: int  # Índice de la carta revelada que se va a ocultar

class SendCardRequest(BaseModel):
    card_id: int
    player_id: int

class SendCardResponse(BaseModel):
    sent_card: CardOut

class DraftCardRequest(BaseModel):
    card_id: int

class EarlyTrainRequest(BaseModel):
    card_event_id: int

class AddToSetRequest(BaseModel):
    card_id: int 
    set_id: int

class TopDiscardItem(BaseModel):
    """Model for a single item in the top discard list."""
    id: int
    name: str


class TopDiscardsLastFiveResponse(BaseModel):
    """Response that privately returns the last 5 cards of the discard pile."""

    top_discards: List[TopDiscardItem]


class DiscardNotSoFastRequest(BaseModel):
    """Response for the 'Discard Not So Fast' event."""

    event_card_id: int
    selected_player_id: int

class DelayEscapeRequest(BaseModel):
    """Request to play the 'Delay Escape' event card."""

    card_event_id: int
    
#class CardTradeResponse(BaseModel):
#    """"Respose for the 'CardTrade' event."""
#    
#    player_id: int
#    event_card_id: int


class CardTradeRequest(BaseModel):
    """Request to initiate a Card Trade event.

    Fields:
    - player_id: id of the selected player (the objective/recipient)
    - event_card_id: id of the event card being played
    """
    player_id: int
    event_card_id: int


#class CardTradeChooseRequest(BaseModel):
#    """Used by sender and recipient to choose which card participates in the trade."""
#    event_card_id: int
#    selected_card_id: int
