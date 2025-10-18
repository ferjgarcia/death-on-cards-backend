# backend/cardgame/src/app/game

"""Game Endpoints."""

from fastapi import Depends, APIRouter, HTTPException, status
from sqlalchemy.orm import Session
from app.game.schemas import CreateGameRequest, GameCreatedResponse, ListGameOut
from app.game.services import GameService
from app.models.db import get_db
from typing import List
from app.game.utils import db_game_2_game_out
from jose import jwt, JWTError
from settings import SECRET_KEY, ALGORITHM
from app.player.services import PlayerService
from fastapi.security import OAuth2PasswordBearer
from app.card.services import CardService

games_router = APIRouter(prefix="/games", tags=["games"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login") 

@games_router.get("/deck/state")
async def get_deck_and_discard_piles(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
):
    try:
        # 1. Decodificar el token para obtener game_id
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        game_id = int(payload.get("game_id"))

        # 2. Llamar al servicio
        service = CardService(db)
                
        return {
        "deck_count": service.get_deck_count(game_id)["deck_count"],
        "top_discards": service.get_top_discard(game_id)["top_discards"]
    }
        
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error retrieving deck state: {str(e)}")
 

@games_router.get(path="")
async def list_games(db=Depends(get_db)) -> List[ListGameOut]:
    (
        """
        Retrieve a list of all games.

        Returns
        -------
        List[ListGameOut]
            A list of games with their status, player count, and visibility.
        """
    )
    return [
        db_game_2_game_out(game)
        for game in GameService(db).get_games_with_host(1)
    ]

@games_router.post(
    path="",
    status_code=status.HTTP_201_CREATED,
    response_model=GameCreatedResponse,
)
def create_game_endpoint(
    request: CreateGameRequest, 
    db: Session = Depends(get_db)
):
    try:
        service = GameService(db)
        game_id = service.create_game(
            name=request.name, 
            max_players=request.max_players
        )
        return {
                "game_id": game_id
            }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error creating game"
        ) from e


@games_router.post("/start")
async def start_game(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
):
    """
    Start a game if the requesting player (identified by the token in Authorization header)
    is the host and the game is in 'CREATED' status.

    The token must contain:
      - "sub": player ID
      - "game_id": ID of the game to start

    Raises
    ------
    HTTPException
        - 401: Invalid or missing token
        - 404: Game not found or player not part of the game
        - 403: Player is not the host
        - 409: Game already started
    Returns
    -------
    dict
        Message confirming the game has started
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = int(payload.get("game_id"))

        service = GameService(db)
        game = service.start_game(game_id, player_id)  # start the game
        
        game = service.create_first_turn(game) # assign first turn and roles
        card_service = CardService(db)
        
        deck = card_service.create_deck_and_deal(game_id)
        if not deck:
            raise HTTPException(status_code=500, detail="Error creating and dealing cards")
        
        # 3. DEAL SECRET ROLE CARDS
        secret_cards = card_service.deal_secret_roles(game) 
        if not secret_cards:
            raise HTTPException(status_code=500, detail="Error assigning and dealing secret role cards")


        # Notify all players via WebSocket about the game start
        game_state_dict = {
            "id": game.id,
            "name": game.name,
            "status": game.status,
            "players": [
                {
                    "id": player.id,
                    "name": player.name,
                    "is_host": player.is_host,
                    "rol": player.rol,
                    "avatar_id": player.avatar_id,
                    "birthday": player.birthday.isoformat() if player.birthday else None
                } for player in game.player
            ],
            "max_players": getattr(game, 'max_players', 0),
            "current_players": len(game.player),
            "current_turn": game.current_turn
        }

        from app.websocket.manager import websocket_manager

        await websocket_manager.notify_game_start(
            game_id=game_id,
            game_state=game_state_dict
        )

        return {"message": "Game started successfully"}

    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    # except Exception as e:

@games_router.get("/status")
async def get_current_status(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
):
    """
    Get the current status of a specific game.

    The player identified by the token must be part of the requested game.

    Args
    ----
    game_id : int
        The ID of the game to get the status from.

    Raises
    ------
    HTTPException
        - 401: Invalid or missing token
        - 404: Game not found or player not part of the requested game
    Returns
    -------
    dict
        Current game status information
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = payload.get("sub")
        game_id = payload.get("game_id")

        if player_id is None or game_id is None:
            raise HTTPException(status_code=401, detail="Invalid token: no player ID or game ID")

        game_service = GameService(db)
        game = game_service.get_info_game(game_id)

        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        player_service = PlayerService(db)
        player = player_service.get_info_player(player_id)

        if not player or player.game_id != game_id:
            raise HTTPException(status_code=404, detail="Player not found in this game")
        
        current_turn_response = game_service.create_response_game_current_state(game, player)

        return current_turn_response

    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

@games_router.post("/EndTurn")
async def end_turn(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = int(payload.get("sub"))
        game_id = int(payload.get("game_id"))

        service = GameService(db)
        next_player = service.end_turn(game_id, player_id)

        from app.websocket.manager import websocket_manager
        await websocket_manager.broadcast_to_game(
                {
                    "type": "notify",
                    "description": "turn_changed",
                    "game_id": game_id,
                    "next_player_id": next_player.id
                },
                game_id
        )
        game = service.get_info_game(game_id)
        finished = await service.check_and_finish_game(game)

        if finished:
            return {"message": "Game finished. Winner: Murderer", "game_id": game_id}

        return {
            "message": "Turn ended successfully",
            "next_player_id": next_player.id,
            "game_id": game_id
        }

    except HTTPException as e:
        raise e
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        print(e)
        raise HTTPException(status_code=500, detail="Internal server error")

@games_router.get("/card-draft")
async def get_card_draft(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
):
    """
    Returns the 3 draft cards (ubication='DRAFT') for the current game.

    The JWT token must contain a valid 'game_id'.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        game_id = int(payload.get("game_id"))

        card_service = CardService(db)
        draft_cards = card_service.get_draft_cards(game_id)

        return {
            "card_draft": [{"id": c.id, "name": c.name} for c in draft_cards]
        }

    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error retrieving draft cards: {str(e)}"
        )
