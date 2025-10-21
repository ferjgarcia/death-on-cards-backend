"""WebSocket Endpoints."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.websocket.manager import websocket_manager as manager
from jose import JWTError
from app.websocket.services import TokenService
import logging

# Create a logger to debug weird things
logger = logging.getLogger(__name__)

token_service = TokenService()

websocket_router = APIRouter()


@websocket_router.websocket("/ws/{player_token}")
async def websocket_endpoint(websocket: WebSocket, player_token: str):
    """
    WebSocket endpoint for real-time communication.
    """
    # --- Player authentication using the token ---
    try:
        payload = token_service.decode_access_token(player_token)

        # We use 'sub' as it is the standard for the subject (player) ID
        player_id = payload.get("sub")
        game_id = payload.get("game_id")

        if player_id is None or game_id is None:
            await websocket.close(code=4001)
            return

    except JWTError:
        await websocket.close(code=4001)
        return

    await manager.connect(websocket, game_id, player_id)

    try:
        # Listen for incoming messages from the client
        while True:
            data = await websocket.receive_json()
            await manager.broadcast_to_game(
                message={"event": "chat_message",
                         "sender": player_id,
                         "message": data},
                game_id=game_id,
            )

    except WebSocketDisconnect:
        # Notify others in the same game
        await manager.broadcast_to_game(
            message={"event": "player_disconnected", "player_id": player_id},
            game_id=game_id,
        )
        manager.disconnect(game_id, player_id)
