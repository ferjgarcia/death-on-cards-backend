""" Defines Player endpoints. """

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.models.db import get_db
from app.player.schemas import PlayerIn, GameStateResponse
from app.player.services import PlayerService
from app.websocket.manager import websocket_manager

player_router = APIRouter(prefix="/player", tags=["player"])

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

    # Notify all connected clients about the new player joining
    try:
        # Convert the game state to a format suitable for WebSocket notification
        game_state_dict = {
            "id": game_state.id,
            "name": game_state.name,
            "status": game_state.status,
            "players": [
                {
                    "id": player.id,
                    "name": player.name,
                    "is_host": player.is_host,
                    "rol": player.rol,
                    "avatar_id": player.avatar_id,
                    "birthday": player.birthday.isoformat() if player.birthday else None
                } for player in game_state.player
            ],
            "max_players": getattr(game_state, 'max_players', 0),
            "current_players": len(game_state.player)
        }
        
        # Get the new player data
        new_player_dict = {
            "id": new_player.id,
            "name": new_player.name,
            "is_host": new_player.is_host,
            "avatar_id": new_player.avatar_id,
            "birthday": new_player.birthday.isoformat() if new_player.birthday else None
        }
        
        # Send WebSocket notification to all clients in the game room
        await websocket_manager.notify_player_joined(
            game_id=game_id,
            player_data=new_player_dict,
            game_state=game_state_dict
        )
    except Exception as e:
        # Log the error but don't fail the request
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error sending WebSocket notification: {e}")

    return response_data
