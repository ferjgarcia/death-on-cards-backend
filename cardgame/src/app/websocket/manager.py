from typing import Dict, List
from fastapi import WebSocket, WebSocketDisconnect
import json
import logging

logger = logging.getLogger(__name__)

# Este manager es el qeu gaurda y organiza las conexiones de ws para cada partida, y el que nos permite enviar los mensajes y notificar a todos de ese mensaje

class GameWebSocketManager:
    """Manager for WebSocket connections organized by game rooms."""
    
    def __init__(self):
        # Dictionary to store active connections by game_id
        self.active_connections: Dict[int, List[WebSocket]] = {}
    
    async def connect(self, websocket: WebSocket, game_id: int):
        """Accept a new WebSocket connection and add it to the game room."""
        await websocket.accept()
        
        if game_id not in self.active_connections:
            self.active_connections[game_id] = []
        
        self.active_connections[game_id].append(websocket)
        logger.info(f"WebSocket connected for game {game_id}. Total connections: {len(self.active_connections[game_id])}")
    
    def disconnect(self, websocket: WebSocket, game_id: int):
        """Remove a WebSocket connection from the game room."""
        if game_id in self.active_connections:
            if websocket in self.active_connections[game_id]:
                self.active_connections[game_id].remove(websocket)
                logger.info(f"WebSocket disconnected from game {game_id}. Remaining connections: {len(self.active_connections[game_id])}")
            
            # Clean up empty game rooms
            if not self.active_connections[game_id]:
                del self.active_connections[game_id]
                logger.info(f"Game room {game_id} cleaned up (no active connections)")
    
    async def send_personal_message(self, message: str, websocket: WebSocket):
        """Send a message to a specific WebSocket connection."""
        try:
            await websocket.send_text(message)
        except Exception as e:
            logger.error(f"Error sending personal message: {e}")
    
    async def broadcast_to_game(self, message: dict, game_id: int):
        """Broadcast a message to all connections in a specific game room."""
        if game_id not in self.active_connections:
            logger.warning(f"No active connections for game {game_id}")
            return
        
        message_str = json.dumps(message)
        disconnected_websockets = []
        
        for websocket in self.active_connections[game_id]:
            try:
                await websocket.send_text(message_str)
            except Exception as e:
                logger.error(f"Error broadcasting to websocket: {e}")
                disconnected_websockets.append(websocket)
        
        # Remove disconnected websockets
        for websocket in disconnected_websockets:
            self.disconnect(websocket, game_id)
        
        logger.info(f"Broadcasted message to {len(self.active_connections[game_id])} connections in game {game_id}")
    
    async def notify_player_joined(self, game_id: int, player_data: dict, game_state: dict):
        """Notify all clients in a game room that a new player has joined."""
        message = {
            "type": "player_joined",
            "game_id": game_id,
            "player": player_data,
            "game_state": game_state,
            "timestamp": None  # You can add timestamp if needed
        }
        await self.broadcast_to_game(message, game_id)
    
    async def notify_game_update(self, game_id: int, game_state: dict):
        """Notify all clients in a game room about a game state update."""
        message = {
            "type": "game_update",
            "game_id": game_id,
            "game_state": game_state,
            "timestamp": None  # You can add timestamp if needed
        }
        await self.broadcast_to_game(message, game_id)
    
    # FUnciones usadas para el ws/status se puede elimianr tmb 
    def get_connection_count(self, game_id: int) -> int:
        """Get the number of active connections for a specific game."""
        return len(self.active_connections.get(game_id, []))
    
    def get_all_games_with_connections(self) -> List[int]:
        """Get a list of all game IDs that have active WebSocket connections."""
        return list(self.active_connections.keys())

# Global WebSocket manager instance
websocket_manager = GameWebSocketManager()