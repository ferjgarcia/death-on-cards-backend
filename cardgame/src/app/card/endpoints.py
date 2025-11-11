"""Card Endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status, Response
from sqlalchemy.orm import Session
from sqlalchemy import func
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError

from app.models import db
from settings import SECRET_KEY, ALGORITHM
from app.models.db import get_db
from app.card.services import CardService
from app.card.models import Card, CardTrade
import logging
from typing import List
from app.game.models import Game
from app.game.services import GameService
from app.card.schemas import (
    CardOut,
    DiscardCardRequest,
    SetRequest,
    StealRequest,
    StolenResponse,
    LookIntoAshesRequest,
    TopDiscardsLastFiveResponse,
    DiscardNotSoFastRequest,
    DelayEscapeRequest,
    RevealSecretCardRequest,
    RevealSecretCardResponse,
    SendCardRequest,
    SendCardResponse,
    CardTradeRequest,
    #CardTradeChooseRequest,
    TransferRevealedSecretRequest,
    HideSecretCardRequest,
    DraftCardRequest,
    EarlyTrainRequest,
    AddToSetRequest,
    #CardTradeResponse
    DeadCardFollyRequest,
    PointSuspicionRequest,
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
    game = db.query(Game).filter(Game.id == game_id).first()
    if not game:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Game with id {game_id} not found",
        )
    cards = db.query(Card).filter(Card.game_id == game_id).all()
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


@card_router.post("/set")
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

@card_router.post("/event/discard-not-so-fast")
async def discard_not_so_fast(
    discard_request: DiscardNotSoFastRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")

        player_service = PlayerService(db)

        player = player_service.get_info_player(player_id)
        selected_player = player_service.get_info_player(discard_request.selected_player_id)

        card_service = CardService(db)
        discarded_cards = card_service.discard_not_so_fast(
            game_id, player_id, discard_request.event_card_id, discard_request.selected_player_id
        )

        amount = len(discarded_cards)

        await websocket_manager.notify_discard_not_so_fast(
            game_id, player_id, player.name, selected_player.id, selected_player.name, amount
        )

        # FOR TESTING
        return {"discarded_cards": discarded_cards}

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        )
    except Exception as e:
        logger.error(f"Error playing Discard Not So Fast: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error: {str(e)}",
        )
        
        
@card_router.post("/event/delay-escape")
async def delay_escape(
    delay_request: DelayEscapeRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")

        card_service = CardService(db)
        delayed_cards = card_service.delay_escape(
            game_id, player_id, delay_request.card_event_id
        )

        player_service = PlayerService(db)
        player = player_service.get_info_player(player_id)

        await websocket_manager.notify_delay_escape(
            game_id, player_id, player.name
        )

        return {"delayed_cards": delayed_cards}

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        )
    except Exception as e:
        logger.error(f"Error playing Delay the murderer's escape: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error: {str(e)}",
        )

@card_router.post(
    "/event/reveal-secret", response_model=RevealSecretCardResponse
)
async def reveal_secret_card_endpoint(
    reveal_request: RevealSecretCardRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    """
    Endpoint para que un jugador revele una carta secreta de otro jugador.
    Se usa cuando se juega un set de Poirot o Marple.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        revealer_player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        
        if not game_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, 
                detail="Game ID not found in token payload"
            )

        target_player_id = reveal_request.target_player_id
        card_index = reveal_request.card_index
        
        card_service = CardService(db)
        
        revealed_card = card_service.reveal_secret_card(
            game_id=game_id, 
            revealer_player_id=revealer_player_id,
            target_player_id=target_player_id,
            card_index=card_index
        )
        
        player_service = PlayerService(db)
        revealer = player_service.get_info_player(revealer_player_id)
        target = player_service.get_info_player(target_player_id)
        
        if revealed_card.name == "YOU'RE THE MURDERER!!":
            card_service.win_revealing_the_murderer(game_id)
            await websocket_manager.notify_murderer_reveal(game_id, target_player_id, target.name)
            return {
                "revealed_card": revealed_card,
                "target_player_id": target_player_id,
            }

        await websocket_manager.notify_reveal_secret(
            game_id=game_id,
            player_id=revealer_player_id,
            player_name=revealer.name,
            card_name=revealed_card.name,
            target_player_id=target_player_id,
            target_player_name=target.name,
            card_index=card_index
        )
        is_fallen = player_service.is_fallen_disgrace_social(game_id, target_player_id)
        if is_fallen:
            await websocket_manager.notify_fallen_disgrace_social(
                game_id=game_id,
                player_id=target_player_id,
                player_name=target.name
            )
        
        return {
            "revealed_card": revealed_card,
            "target_player_id": target_player_id,
        }
    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        )
    except Exception as e:
        logger.error(f"Error revealing secret card: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error: {str(e)}",
        )


@card_router.post("/event/request-reveal-secret")
async def request_reveal_secret_endpoint(
    request: dict,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    """
    Endpoint para solicitar a un jugador que revele uno de sus secretos.
    Usado por Satterthwaite/Bundle/Beresford en modo THEIR_CHOICE.
    
    Este endpoint NO revela la carta directamente, solo notifica al jugador
    seleccionado para que elija cuál de sus cartas secretas revelar.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        requester_player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        
        if not game_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, 
                detail="Game ID not found in token payload"
            )

        target_player_id = request.get("target_player_id")
        
        if not target_player_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="target_player_id is required"
            )
        
        # Obtener información de los jugadores
        player_service = PlayerService(db)
        requester = player_service.get_info_player(requester_player_id)
        target = player_service.get_info_player(target_player_id)
        
        # Enviar notificación WebSocket a todos los jugadores del juego
        await websocket_manager.notify_request_reveal_own_secret(
            game_id=game_id,
            requester_id=requester_player_id,
            requester_name=requester.name,
            target_player_id=target_player_id,
            target_player_name=target.name
        )
        
        return {
            "message": "Solicitud enviada exitosamente",
            "target_player_id": target_player_id,
            "target_player_name": target.name
        }
        
    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        )
    except Exception as e:
        logger.error(f"Error requesting reveal secret: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error: {str(e)}",
        )


@card_router.post(
    "/event/hide-secret", response_model=CardOut
)
async def hide_secret_card_endpoint(
    hide_request: HideSecretCardRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    """
    Endpoint para que un jugador oculte una carta secreta revelada.
    Se usa cuando se juega un set de Parker Pyne.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        
        if not game_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, 
                detail="Game ID not found in token payload"
            )

        target_player_id = hide_request.target_player_id
        card_index = hide_request.card_index

        card_service = CardService(db)
        hidden_card = card_service.hide_secret_card(
            game_id=game_id, 
            player_id=player_id,
            target_player_id=target_player_id,
            card_index=card_index
        )
        
        player_service = PlayerService(db)
        player = player_service.get_info_player(player_id)
        target = player_service.get_info_player(target_player_id)

        await websocket_manager.notify_hide_secret(
            game_id=game_id,
            player_id=player_id,
            player_name=player.name,
            card_name=hidden_card.name,
            target_player_id=target_player_id,
            target_player_name=target.name,
            card_index=card_index
        )
        is_left = player_service.is_left_disgrace_social(target_player_id)
        if is_left:
            await websocket_manager.notify_left_disgrace_social(
                game_id=game_id,
                player_id=target_player_id,
                player_name=target.name
            )

        return hidden_card
    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
        )
    except Exception as e:
        logger.error(f"Error hiding secret card: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error: {str(e)}",
        )


@card_router.get("/player/secret-cards", response_model=List[CardOut])
def get_secret_cards_by_player(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
):
    """Obtiene las cartas secretas de un jugador específico."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")

        if not game_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Game ID not found in token payload"
            )
            
        secret_cards = (
            db.query(Card)
            .filter(
                Card.player_id == player_id,
                Card.ubication == "SECRET"
            )
            .order_by(Card.hand_secret_order)
            .all()
        )
        return secret_cards
    except jwt.JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )
    except Exception as e:
        logger.error(f"Error getting secret cards: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        )

@card_router.post("/event/transfer-revealed-secret", response_model=CardOut)
async def transfer_revealed_secret_endpoint(
    transfer_request: TransferRevealedSecretRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    """
    Endpoint para el evento 'And Then There Was One More'.
    Transfiere una carta secreta revelada a los secretos de otro jugador (boca abajo).
    Tambien corresponde al requerimiento de "Robar Secreto"
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        
        if not game_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Game ID not found in token payload"
            )
        
        card_event_id = transfer_request.card_event_id
        source_player_id = transfer_request.source_player_id
        revealed_card_index = transfer_request.revealed_card_index
        target_player_id = transfer_request.target_player_id
        
        logger.info(f"Transfer secret: player={player_id}, source={source_player_id}, "
                   f"index={revealed_card_index}, target={target_player_id}")
        
        card_service = CardService(db)
        transferred_card = card_service.transfer_revealed_secret(
            game_id=game_id,
            player_id=player_id,
            card_event_id=card_event_id,
            source_player_id=source_player_id,
            revealed_card_index=revealed_card_index,
            target_player_id=target_player_id
        )
        
        player_service = PlayerService(db)
        player_info = player_service.get_info_player(player_id)
        source_info = player_service.get_info_player(source_player_id)
        target_info = player_service.get_info_player(target_player_id)
        
        await websocket_manager.notify_transfer_revealed_secret(
            game_id=game_id,
            player_id=player_id,
            player_name=player_info.name,
            source_player_id=source_player_id,
            source_player_name=source_info.name,
            target_player_id=target_player_id,
            target_player_name=target_info.name,
            card_name=transferred_card.name,
            card_index=revealed_card_index
        )
        
        return transferred_card
    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )
    except Exception as e:
        logger.error(f"Error transferring revealed secret: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal error: {str(e)}"
        )

@card_router.post("/event/send-card", status_code=status.HTTP_204_NO_CONTENT)
async def send_card(
    send_card_request: SendCardRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        
        sender_id = int(payload.get("sub"))
        game_id = payload.get("game_id")
        
        recipient_id = send_card_request.player_id
        
        card_service = CardService(db)
        sent_card = card_service.send_card(
            game_id, 
            sender_id,
            send_card_request.card_id,
            recipient_id 
        )
        
        player_service = PlayerService(db)
        sender = player_service.get_info_player(sender_id)
        
        recipient = player_service.get_info_player(recipient_id)
    
        await websocket_manager.notify_card_sent(
            game_id=game_id,
            sender_id=sender.id,
            sender_name=sender.name,
            recipient_id=recipient.id,
            recipient_name=recipient.name,
            card_id=sent_card.id,
            card_name=sent_card.name,
        )

        return

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")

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

@card_router.post("/event/card-trade", status_code=status.HTTP_204_NO_CONTENT)
async def card_trade(
    request: CardTradeRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    """
    Maneja el evento "Card Trade".
    Solo consume la carta y notifica a todos.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")

        card_service = CardService(db)
        
        await card_service.play_card_trade(
            game_id,
            player_id,
            request.event_card_id,
            request.player_id,
        )
        
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Error playing Card Trade: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )
    
@card_router.post("/event/dead-card-folly", status_code=status.HTTP_204_NO_CONTENT)
async def dead_card_folly(
    request: DeadCardFollyRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    """
    Maneja el evento "Dead Card Folly".
    Solo consume la carta y notifica a todos.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")

        card_service = CardService(db)
        
        await card_service.play_dead_card_folly(
            game_id, player_id, request.card_event_id, request.way
        )
        
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Error playing Dead Card Folly: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )

@card_router.post("/event/point-suspicion")
async def point_suspicion(
    request: PointSuspicionRequest,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme),
):
    """
    Maneja el evento "Point your suspicions".
    - Phase 1: Inicia la votación (requiere card_event_id)
    - Phase 2: Recibe el voto de un jugador (requiere player_selected_id)
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = payload.get("game_id")

        card_service = CardService(db)
        
        if request.phase == 1:
            # --- FASE 1: Iniciar la votación ---
            if request.card_event_id is None:
                raise HTTPException(status_code=400, detail="Missing card_event_id for phase 1")
                
            result = await card_service.start_suspicion_vote(
                game_id, player_id, request.card_event_id
            )
            return result

        elif request.phase == 2:
            # --- FASE 2: Recibir un voto ---
            if request.player_selected_id is None:
                raise HTTPException(status_code=400, detail="Missing player_selected_id for phase 2")
                
            result = await card_service.receive_suspicion_vote(
                game_id, player_id, request.player_selected_id
            )
            return result
        
        else:
            raise HTTPException(status_code=400, detail="Invalid phase number")

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        logger.error(f"Error playing Point Suspicion: {e}")
        raise HTTPException(
            status_code=500, detail=f"Internal error: {str(e)}"
        )