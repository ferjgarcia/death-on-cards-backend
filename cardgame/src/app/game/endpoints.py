# backend/cardgame/src/app/game

"""Game Endpoints."""

from fastapi import Depends, APIRouter, HTTPException, status
from sqlalchemy.orm import Session
from app.game.schemas import CreateGameRequest, GameCreatedResponse
from app.game.services import GameService
from app.models.db import get_db

games_router = APIRouter(prefix="/games", tags=["games"])

# ACA TOMY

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
