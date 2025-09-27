""" Defines Player endpoints. """

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.models.db import get_db
from app.player.schemas import PlayerIn, GameStateResponse
from app.player.services import PlayerService

player_router = APIRouter(prefix="/players", tags=["players"])

def get_player_service(db: Session = Depends(get_db)) -> PlayerService:
    return PlayerService(db)

@player_router.post("/", response_model=GameStateResponse, status_code=status.HTTP_201_CREATED)
async def create_player(
    player_in: PlayerIn,
    game_id: int,
    player_service: PlayerService = Depends(get_player_service)
):
    """
    Endpoint para crear un nuevo jugador y devolver el estado completo de la partida.
    """
    # El servicio ahora se encarga de crear el jugador
    new_player, player_token = player_service.create_player(player_dto=player_in, game_id=game_id)
    
    # Después de crear, usá tu nuevo método para obtener el estado actualizado
    game_state = player_service.get_info_game(game_id=game_id)
    
    if not game_state:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found after player creation")
    
    if len(game_state.player) > game_state.max_players:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Game is full")
    
    if game_state.status == "IN_PROGRESS":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Game already in progress")
    
    response_data = player_service.create_response_game_state(game=game_state, player_token=player_token)

    return response_data
