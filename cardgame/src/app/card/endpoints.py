"""Card Endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError

from settings import SECRET_KEY, ALGORITHM
from app.models.db import get_db
from app.card.services import CardService
from app.card.models import Card
import logging
from typing import List
from app.game.models import Game
from app.card.schemas import (
    CardOut,
    DiscardCardRequest,
    SetRequest,
    StealRequest,
    StolenResponse,
    LookIntoAshesRequest,
    TopDiscardsLastFiveResponse,
    DraftCardRequest,
    EarlyTrainRequest,
    AddToSetRequest,
)
from app.player.models import Player
from app.player.services import PlayerService
from app.websocket.manager import websocket_manager


card_router = APIRouter(prefix="/card", tags=["cards"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


@card_router.post("/add")
async def add_cards(
    request: dict,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        count = request.get("count", 0)

        service = CardService(db)
        cards = service.add_card(game_id, player_id, count)
        
        player = db.query(Player).filter(Player.id == player_id).first()
        player_name = player.name if player else "Unknown"

        await websocket_manager.notify_drawn_cards(
            game_id=game_id,
            player_id=player_id,
            player_name=player_name,
            amount=count
        )

        player = db.query(Player).filter(Player.id == player_id).first()
        player_name = player.name if player else "Unknown"

        await websocket_manager.notify_drawn_cards(
            game_id=game_id,
            player_id=player_id,
            player_name=player_name,
            amount=count,
        )

        return {"cards": cards}

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )


logger = logging.getLogger(__name__)


@card_router.get("/player/getcards", response_model=List[CardOut])
def get_cards_by_player(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
):
    """Obtiene SOLO las cartas en mano de un jugador específico."""

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        cards_in_hand = (
            db.query(Card)
            .filter(Card.player_id == player_id, Card.ubication == "HAND")
            .all()
        )

        return cards_in_hand
    except jwt.JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )


@card_router.get("/cards/{game_id}", response_model=List[CardOut])
def get_cards_by_game(game_id: int, db: Session = Depends(get_db)):
    """Obtiene TODAS las cartas de una partida."""

    # Validación 404
    game = db.query(Game).filter(Game.id == game_id).first()
    if not game:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Game with id {game_id} not found",
        )

    cards = db.query(Card).filter(Card.game_id == game_id).all()

    # FastAPI/Pydantic usa CardOut para convertir los objetos SQLAlchemy a JSON
    return cards


@card_router.post("/discard")
async def discard_card(
    discard_request: DiscardCardRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        cards_id = discard_request.cards_id

        card_service = CardService(db)
        discard_card = card_service.discard_card(game_id, player_id, cards_id)

        player_service = PlayerService(db)
        player = player_service.get_info_player(player_id)

        amount = len(discard_card)

        await websocket_manager.notify_cards_discard(
            game_id, player_id, player.name, amount
        )

        return {"discarded_cards": discard_card}

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Error discarding card: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )


@card_router.post("/set")  # , response_model=SetResponse
async def play_set(
    set_request: SetRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        cards_id = set_request.cards_id

        card_service = CardService(db)
        play_set = card_service.play_set(game_id, player_id, cards_id)

        player_service = PlayerService(db)
        player = player_service.get_info_player(player_id)

        amount = len(play_set)

        await websocket_manager.notify_play_set(
            game_id, player_id, player.name, amount
        )

        # return {"set": play_set}

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Error playing set: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )


@card_router.post("/event/steal-set", response_model=StolenResponse)
async def steal_set(
    steal_request: StealRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        cards_id = steal_request.cards_id
        card_event_id = steal_request.card_event_id

        card_service = CardService(db)
        stolen_cards = card_service.steal_set(
            game_id, player_id, cards_id, card_event_id
        )

        player_service = PlayerService(db)
        player = player_service.get_info_player(player_id)

        amount = len(stolen_cards)

        await websocket_manager.notify_stolen_set(
            game_id, player_id, player.name, amount
        )

        return {"stolen_cards": stolen_cards}

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Error playing set: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )

@card_router.post(
    "/event/last-five-discard", 
    response_model=TopDiscardsLastFiveResponse 
)
async def look_into_ashes_endpoint(
    ashes_request: LookIntoAshesRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        card_service = CardService(db)
        
        if ashes_request.selected_card_id is None:
            top_discards = card_service.look_into_the_ashes_event(
                game_id, player_id, ashes_request.card_event_id
            )
            return top_discards
        
        else:
            player_service = PlayerService(db)
            player = player_service.get_info_player(player_id)
            
            taken_card = card_service.add_card_from_discard_to_hand(
                game_id, 
                player_id, 
                ashes_request.card_event_id, 
                ashes_request.selected_card_id
            )
            
            await websocket_manager.notify_card_taken_from_discard(
                game_id, player_id, player.name, taken_card.name
            )

            return TopDiscardsLastFiveResponse(top_discards=[])

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        )
    except Exception as e:
        logger.error(f"Error playing Look into the ashes: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error: {str(e)}",
        )

@card_router.post("/get-draft", response_model=CardOut)
async def draw_from_draft(
    draft_request: DraftCardRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")

        card_service = CardService(db)
        
        taken_card = await card_service.add_card_from_draft_to_hand(
            game_id,
            player_id,
            draft_request.card_id
        )
        
        return taken_card

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Error drawing from draft: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )

@card_router.post("/event/early-train")
async def play_early_train(
    request: EarlyTrainRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")

        card_service = CardService(db)
        
        result = await card_service.play_early_train_to_paddington(
            game_id,
            player_id,
            request.card_event_id
        )
        
        return {"detail": f"{result['moved_cards']} cards moved to discard."}

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Error playing Early Train: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )

@card_router.post("/set/add-card", response_model=CardOut)
async def add_to_set_endpoint(
    request: AddToSetRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")

        card_service = CardService(db)
        
        added_card = await card_service.add_to_set(
            game_id,
            player_id,
            request.card_id,
            request.set_id
        )

        return added_card

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Error adding to set: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )