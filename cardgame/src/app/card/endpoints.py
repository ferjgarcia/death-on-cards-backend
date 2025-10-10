"""Card Endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.models.db import get_db
from app.card.services import CardService
from app.card.models import Card 
from app.game.models import Game
from app.card.schemas import CardOut 
from app.websocket.manager import websocket_manager
import logging
from typing import List
from jose import jwt
from settings import SECRET_KEY, ALGORITHM
from fastapi.security import OAuth2PasswordBearer


logger = logging.getLogger(__name__)

card_router = APIRouter()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")  

@card_router.get("/player/getcards", response_model=List[CardOut])
def get_cards_by_player(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    """Obtiene SOLO las cartas en mano de un jugador específico."""
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        if player_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials"
            )
        cards_in_hand = db.query(Card).filter(
                Card.player_id == player_id,
                Card.ubication == "HAND"
            ).all()
    
        return cards_in_hand
    except jwt.JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials"
        )
    except Exception as e:
        logger.error(f"Error retrieving cards for player {player_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@card_router.get("/cards/{game_id}", response_model=List[CardOut])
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
