"""Card Endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.models.db import get_db
from app.card.services import CardService
from app.card.models import Card 
from app.game.models import Game
from app.card.schemas import CardOut # <-- 1. IMPORTACIÓN DE PYDANTIC (CRUCIAL)
from app.websocket.manager import websocket_manager
import logging
from typing import List

logger = logging.getLogger(__name__)

card_router = APIRouter(prefix="/cards", tags=["Cards"])

# ====================================================================
# RUTAS GET (CORREGIDAS)
# ====================================================================

# 1. RUTA ESPECÍFICA (DEBE IR PRIMERO): /cards/player/{player_id}
@card_router.get("/player/{player_id}", response_model=List[CardOut])
def get_cards_by_player(player_id: int, db: Session = Depends(get_db)):
    """Obtiene SOLO las cartas en mano de un jugador específico."""
    
    cards_in_hand = db.query(Card).filter(
        Card.player_id == player_id,
        Card.ubication == "HAND"
    ).all()
    
    # FastAPI/Pydantic usa CardOut para convertir los objetos SQLAlchemy a JSON
    return cards_in_hand


# 2. RUTA GENÉRICA (DEBE IR DESPUÉS): /cards/{game_id}
@card_router.get("/{game_id}", response_model=List[CardOut])
def get_cards_by_game(game_id: int, db: Session = Depends(get_db)):
    """Obtiene TODAS las cartas de una partida."""
    
    # Validación 404
    game = db.query(Game).filter(Game.id == game_id).first()
    if not game:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Game with id {game_id} not found"
        )
        
    cards = db.query(Card).filter(Card.game_id == game_id).all()
    
    # FastAPI/Pydantic usa CardOut para convertir los objetos SQLAlchemy a JSON
    return cards

# ====================================================================
# RUTA POST (REPARTO)
# ====================================================================

@card_router.post("/deal/{game_id}", status_code=status.HTTP_202_ACCEPTED)
async def deal_cards(game_id: int, db: Session = Depends(get_db)):
    """
    Crea y reparte las cartas para una partida específica.
    """
    
    game = db.query(Game).filter(Game.id == game_id).first()
    if not game:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Game with id {game_id} not found"
        )

    if len(game.cards) > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cards have already been dealt for this game."
        )

    try:
        card_service = CardService(db)
        card_service.create_deck(game)
        logger.info(f"Deck created and cards dealt for game {game_id}. Transaction committed.")

    except Exception as e:
        db.rollback()
        logger.error(f"Error during card dealing for game {game_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred during card distribution."
        )

    await websocket_manager.notify_cards_dealt(game_id)
    
    return {"message": "Card dealing process initiated. Check WebSocket for 'cards_dealt' event."}
