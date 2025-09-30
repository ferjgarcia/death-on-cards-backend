"""WebSocket Endpoints."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.websocket.manager import websocket_manager as manager
from jose import JWTError
from app.websocket.services import TokenService
import logging

logger = logging.getLogger(__name__)                                       # Cree un logger para poder debuger cosas raras

token_service = TokenService()

websocket_router = APIRouter()  

@websocket_router.websocket("/ws/{player_token}")
async def websocket_endpoint(
    websocket: WebSocket,
    player_token: str
):
    """
    WebSocket endpoint for real-time communication.
    """
    # --- Player authentication using the token ---
    try:
        # 1. Decode and validate the token signature and expiration
        payload = token_service.decode_access_token(player_token)
        
        # We use 'sub' as it is the standard for the subject (player) ID
        player_id = payload.get("sub") 
        game_id = payload.get("game_id")
        
        # 2. Verify that the token contains the expected data
        if player_id is None or game_id is None:
            # If the token is missing required fields, close the connection
            await websocket.close(code=4001)
            return

    except JWTError:
        # If the token is invalid or expired, close the connection
        await websocket.close(code=4001)
        return

    await manager.connect(websocket, game_id, player_id)

    try:
        # Listen for incoming messages from the client
        while True:
            data = await websocket.receive_json() 
            await manager.broadcast_to_game(
                message={"event": "chat_message", "sender": player_id, "message": data},
                game_id=game_id
            )

    except WebSocketDisconnect:
        # When a player disconnects, notify others in the same game
        await manager.broadcast_to_game(
            message={"event": "player_disconnected", "player_id": player_id},
            game_id=game_id 
        )
        manager.disconnect(game_id, player_id)