from typing import Dict, Any
from fastapi import WebSocket
import logging

logger = logging.getLogger(__name__)


class GameWebSocketManager:
    """
    Manages WebSocket connections for multiple game rooms.
    """

    def __init__(self):
        self.active_connections: Dict[int, Dict[str, WebSocket]] = {}

    async def connect(self, websocket: WebSocket,
                      game_id: int, player_id: str):
        """
        Adds a new WebSocket connection for a specific game and player.
        """
        await websocket.accept()

        if game_id not in self.active_connections:
            self.active_connections[game_id] = {}

        self.active_connections[game_id][player_id] = websocket
        logger.info(f"Player {player_id} connected to game {game_id}.")

    def disconnect(self, game_id: int, player_id: str):
        """
        Removes a WebSocket connection for a specific game and player.
        """
        if (
            game_id in self.active_connections
            and player_id in self.active_connections[game_id]
        ):
            del self.active_connections[game_id][player_id]
            logger.info(
                f"Player {player_id} disconnected from game {game_id}."
                )

            # If no players left in the game, remove the game entry
            if not self.active_connections[game_id]:
                del self.active_connections[game_id]
                logger.info(
                    f"Game room {game_id} is now empty "
                    f"and has been cleaned up."
                )

    async def send_message_to_player(self, message: Any,
                                     game_id: int,
                                     player_id: str):
        """
        Sends a message to a specific player in a game.
        """
        if (
            game_id in self.active_connections
            and player_id in self.active_connections[game_id]
        ):
            websocket = self.active_connections[game_id][player_id]
            await websocket.send_json(message)
        else:
            logger.warning(
                f"Player {player_id} not found in game {game_id} "
                f"for personal message."
            )

    async def notify_player_joined(
        self, game_id: int, player_data: dict, game_state: dict
    ):
        """
        Notify all clients in a game room that a new player has joined.
        """
        message = {
            "type": "player_joined",
            "game_id": game_id,
            "player": player_data,
            "game_state": game_state,
            "timestamp": None,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_game_start(self, game_id: int, game_state: dict):
        """
        Notify all clients in a game room that the game start.
        """
        message = {
            "type": "game_start",
            "game_id": game_id,
            "game_state": game_state,
            "timestamp": None,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_game_update(self, game_id: int, game_state: dict):
        """
        Notify all clients in a game room about a game state update.
        """
        message = {
            "type": "game_update",
            "game_id": game_id,
            "game_state": game_state,
            "timestamp": None,  # You can add timestamp if needed
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_cards_dealt(self, game_id: int):
        """
        Notifies all players that the initial card deal has ended.
        This triggers the frontend to request personal cards.
        """
        message = {
            "event": "cards_dealt",
            "game_id": game_id,
            "message": "The initial card distribution is complete.",
        }
        logger.info(f"Broadcasting 'cards_dealt' event for game {game_id}.")
        await self.broadcast_to_game(message, game_id)

    async def notify_cards_discard(
        self, game_id: int, player_id: int, player_name: str, amount: int
    ):
        """
        Discard Cards
        """
        message = {
            "type": "notify",
            "description": "discard_card",
            "player_id": player_id,
            "player_name": player_name,
            "amount": amount,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_play_set(
        self, game_id: int, player_id: int, player_name: str, amount: int
    ):
        """
        Play Set
        """
        message = {
            "type": "notify",
            "description": "play_set",
            "player_id": player_id,
            "player_name": player_name,
            "amount": amount,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_drawn_cards(
        self, game_id: int, player_id: int, player_name: str, amount: int
    ):
        """
        Notify all players that a player has drawn cards.
        """
        message = {
            "type": "notify",
            "description": "drawn_cards",
            "player": {"id": player_id, "name": player_name},
            "amount": amount,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_stolen_set(
        self, game_id: int, player_id: int, player_name: str, amount: int
    ):
        """
        Stolen Set
        """
        message = {
            "type": "notify",
            "description": "steal_set",
            "player_id": player_id,
            "player_name": player_name,
            "amount": amount,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_drawn_cards(self, game_id: int, player_id: int, player_name: str, amount: int):
        """
        Notifica a todos los jugadores que un jugador robó cartas.
        """
        message = {
            "type": "notify",
            "description": "drawn_cards",
            "player": {
                "id": player_id,
                "name": player_name
            },
            "amount": amount
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_reveal_secret(
        self, game_id: int, player_id: int, player_name: str, card_name: str,
        target_player_id: int = None, target_player_name: str = None,
        card_index: int = None
    ):
        """
        Notify all players that a player has revealed a secret card.
        Includes card_index to help frontend update the correct card.
        """
        message = {
            "type": "notify",
            "description": "reveal_secret",
            "player_id": player_id,
            "player_name": player_name,
            "card_name": card_name,
            "target_player_id": target_player_id,
            "target_player_name": target_player_name,
            "card_index": card_index,
        }
        await self.broadcast_to_game(message, game_id)
        
    # async def send_to_player(self, message: dict, game_id: int, player_id: int):
    #     """Envía un mensaje privado a un jugador específico."""
    #     # Lógica de envío privado real
    #     print(f"PRIVADO a Jugador {player_id} en Juego {game_id}: {message['type']}")
    #     pass
        
    # async def notify_private_forced_choice(self, game_id: int, target_player_id: int):
    #     """
    #     Envía un mensaje PRIVADO al jugador TARGET (P2) para indicarle que debe
    #     seleccionar una carta secreta para revelar.
    #     """
    #     message = {
    #         "type": "ACTION_REQUIRED",
    #         "action_id": "SELECT_SECRET_TO_REVEAL",
    #         "message": "Fuiste obligado a revelar un secreto. Por favor, selecciona una de tus cartas.",
    #     }
    #     await self.send_to_player(message, game_id, target_player_id) 
        
    async def notify_card_sent(
        self, game_id: int, sender_id: int, sender_name: str,
        receiver_id: int, receiver_name: str, card_id: int, card_name: str
    ):
        """
        Notify all players that a card has been sent from one player to another.
        """
        message = {
            "type": "notify",
            "description": "card_sent",
            "sender": {
                "id": sender_id,
                "name": sender_name
            },
            "receiver": {
                "id": receiver_id,
                "name": receiver_name
            },
            "card": {
                "id": card_id,
                "name": card_name
            }
        }

    async def notify_hide_secret(
        self, game_id: int, player_id: int, player_name: str, card_name: str,
        target_player_id: int = None, target_player_name: str = None,
        card_index: int = None
    ):
        """
        Notify all players that a player has hidden a revealed secret card.
        Set: 'Parker Pyne'
        Includes card_index to help frontend update the correct card.
        """
        message = {
            "type": "notify",
            "description": "hide_secret",
            "player_id": player_id,
            "player_name": player_name,
            "card_name": card_name,
            "target_player_id": target_player_id,
            "target_player_name": target_player_name,
            "card_index": card_index,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_transfer_revealed_secret(
        self,
        game_id: int,
        player_id: int,
        player_name: str,
        source_player_id: int,
        source_player_name: str,
        target_player_id: int,
        target_player_name: str,
        card_name: str,
        card_index: int
    ):
        """
        Notify all players that a revealed secret card has been transferred.
        Event: 'And Then There Was One More'
        Args:
            game_id: ID del juego
            player_id: ID del jugador que jugó el evento
            player_name: Nombre del jugador que jugó el evento
            source_player_id: ID del jugador de quien se tomó la carta
            source_player_name: Nombre del jugador de quien se tomó la carta
            target_player_id: ID del jugador que recibe la carta
            target_player_name: Nombre del jugador que recibe la carta
            card_name: Nombre de la carta transferida
            card_index: Índice de la carta en las secretas del origen
        """
        message = {
            "type": "notify",
            "description": "transfer_revealed_secret",
            "player_id": player_id,
            "player_name": player_name,
            "source_player_id": source_player_id,
            "source_player_name": source_player_name,
            "target_player_id": target_player_id,
            "target_player_name": target_player_name,
            "card_name": card_name,
            "card_index": card_index
        }
        await self.broadcast_to_game(message, game_id)

    async def broadcast_to_game(self, message: Any, game_id: int):
        """
        Broadcasts a message to all players in a specific game.
        """
        if game_id in self.active_connections:
            # Iterate over a copy of the connections
            # to avoid modification during iteration
            for player_id, websocket in (
                self.active_connections[game_id].items()
            ):
                try:
                    await websocket.send_json(message)
                except Exception:
                    # If sending fails, log the error but do not crash.
                    logger.error(
                        f"Failed to send message to player {player_id} "
                        f"in game {game_id}."
                    )

websocket_manager = GameWebSocketManager()
