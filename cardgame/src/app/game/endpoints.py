# backend/cardgame/src/app/game

"""Game Endpoints."""

from fastapi import Depends, APIRouter, HTTPException, status
from sqlalchemy.orm import Session
from app.game.schemas import CreateGameRequest, GameCreatedResponse
from app.game.services import GameService
from app.models.db import get_db
from typing import List, Optional
from app.game.models import Game
from app.game.schemas import ListGameOut
from app.game.utils import db_game_2_game_out
from jose import jwt
from settings import SECRET_KEY, ALGORITHM
from jose import JWTError
from app.player.services import PlayerService
from fastapi.security import OAuth2PasswordBearer
from app.card.services import CardService

games_router = APIRouter(prefix="/games", tags=["games"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")  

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
        player_id = payload.get("sub")
        game_id = payload.get("game_id")

        game_service = GameService(db)
        card_service = CardService(db)
        
        # deal_cards se encargará de crear las cartas, guardarlas en DB y llamar a 
        # websocket_manager.notify_cards_dealt()
        
        game = game_service.start_game(game_id, player_id)  # cambia estado en DB a IN_PROGRESS
        
        deck = card_service.create_deck_and_deal(game_id)
        if not deck:
            raise HTTPException(status_code=500, detail="Error creating and dealing cards")

        # Construir el nuevo estado del juego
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
            "current_players": len(game.player)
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
    #     raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")