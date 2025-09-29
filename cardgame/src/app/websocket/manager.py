from typing import Dict, List, Any
from fastapi import WebSocket
import logging

logger = logging.getLogger(__name__)

class GameWebSocketManager:
    """Maneja las conexiones WebSocket mapeando player_id a WebSocket dentro de cada partida."""
    
    def __init__(self):
        # La estructura ahora es: { game_id: { player_id: WebSocket } }
        self.active_connections: Dict[int, Dict[str, WebSocket]] = {}
    
    async def connect(self, websocket: WebSocket, game_id: int, player_id: str):
        """Acepta y registra una nueva conexión para un jugador específico en una partida."""
        # Aceptamos la conexión aquí, después de que el endpoint haya validado el token.
        await websocket.accept()
        
        if game_id not in self.active_connections:
            self.active_connections[game_id] = {}
        
        # Mapeamos el player_id al objeto WebSocket
        self.active_connections[game_id][player_id] = websocket
        logger.info(f"Player {player_id} connected to game {game_id}.")
    
    def disconnect(self, game_id: int, player_id: str):
        """Elimina la conexión de un jugador específico."""
        if game_id in self.active_connections and player_id in self.active_connections[game_id]:
            del self.active_connections[game_id][player_id]
            logger.info(f"Player {player_id} disconnected from game {game_id}.")
            
            # Limpiar el room de la partida si queda vacío
            if not self.active_connections[game_id]:
                del self.active_connections[game_id]
                logger.info(f"Game room {game_id} is now empty and has been cleaned up.")
    
    async def send_personal_message(self, message: Any, websocket: WebSocket):
        """Envía un mensaje a una conexión específica."""
        await websocket.send_json(message)

    async def send_message_to_player(self, message: Any, game_id: int, player_id: str):
        """Envía un mensaje a un jugador específico por su ID."""
        if game_id in self.active_connections and player_id in self.active_connections[game_id]:
            websocket = self.active_connections[game_id][player_id]
            await websocket.send_json(message)
        else:
            logger.warning(f"Player {player_id} not found in game {game_id} for personal message.")
            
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

    async def broadcast_to_game(self, message: Any, game_id: int):
        """Envía un mensaje a todos los jugadores en una partida."""
        if game_id in self.active_connections:
            # Iteramos sobre los objetos WebSocket en el diccionario de jugadores
            for player_id, websocket in self.active_connections[game_id].items():
                try:
                    await websocket.send_json(message)
                except Exception:
                    # Si falla el envío, es probable que el cliente se haya desconectado.
                    # El bloque try/except del endpoint se encargará de llamar a disconnect().
                    logger.error(f"Failed to send message to player {player_id} in game {game_id}.")

# Instancia global (singleton) del manager
websocket_manager = GameWebSocketManager()