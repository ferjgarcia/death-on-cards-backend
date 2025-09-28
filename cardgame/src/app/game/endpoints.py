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

games_router = APIRouter(prefix="/games", tags=["games"])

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
                "game_id": game_id,
                "name": request.name,
                "max_players": request.max_players
            }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error creating game"
        ) from e
        
        




















# from fastapi import Depends, APIRouter, HTTPException, status
# from sqlalchemy.orm import Session
# from app.game.schemas import CreateGameRequest, GameCreatedResponse
# from app.game.services import GameService
# from app.models.db import get_db

# router = APIRouter()

# @router.post(
#     "/partida",
#     status_code=status.HTTP_201_CREATED,
#     response_model=GameCreatedResponse,
# )
# def create_game_endpoint(
#     request: CreateGameRequest, 
#     db: Session = Depends(get_db)
# ):
#     try:
#         service = GameService(db)
#         game_id = service.create_game(
#             name=request.name, 
#             max_players=request.max_players
#         )
#         return {
#             "game_id": game_id,
#             "name": request.name,
#             "max_players": request.max_players
#         }
#     except Exception as e:
#         raise HTTPException(
#             status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
#             detail="Could not create game due to a server error."
#         ) from e
