from typing import Dict, Any
from fastapi import WebSocket, HTTPException, HTTPException
import logging

logger = logging.getLogger(__name__)


class GameWebSocketManager:
    """
    Manages WebSocket connections for multiple game rooms.
    """

    def __init__(self):
        self.active_connections: Dict[int, Dict[str, WebSocket]] = {}
        self.active_votes: Dict[int, Dict[int, int]] = {}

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

    async def notify_discard_not_so_fast(
        self, 
        game_id: int, 
        actor_player_id: int, 
        actor_player_name: str, 
        selected_player_id: int,
        selected_player_name: str,
        amount: int
    ):
        """
        Broadcasts a message to all players in a specific game.
        """
        message = {
            "type": "notify",
            "description": "cards_off_the_table",
            "actor_id": actor_player_id,
            "actor_name": actor_player_name,
            "selected_id": selected_player_id,
            "selected_name": selected_player_name,
            "amount": amount
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_delay_escape(
        self, game_id: int, actor_player_id: int, actor_player_name: str
    ):
        """
        Notify all players that a player is delaying their escape.
        """
        message = {
            "type": "notify",
            "description": "delay_the_murderer_escape",
            "actor_id": actor_player_id,
            "actor_name": actor_player_name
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
        
    async def notify_request_reveal_own_secret(
        self, game_id: int, requester_id: int, requester_name: str,
        target_player_id: int, target_player_name: str
    ):
        """
        Notify all players that a player has requested another player to reveal their own secret.
        Used by Satterthwaite/Bundle/Beresford in THEIR_CHOICE mode.
        
        The target player will receive this notification and open a modal to choose
        which of their secret cards to reveal.
        """
        message = {
            "type": "notify",
            "description": "request_reveal_own_secret",
            "requester_id": requester_id,
            "requester_name": requester_name,
            "target_player_id": target_player_id,
            "target_player_name": target_player_name,
        }
        await self.broadcast_to_game(message, game_id)
        
    async def notify_card_sent(
        self, game_id: int, sender_id: int, sender_name: str,
        recipient_id: int, recipient_name: str, card_id: int, card_name: str 
    ):
        """
        Notifica a todos que una carta fue enviada de un jugador a otro.
        (Versión corregida para el front-end)
        """
        message = {
            "type": "notify",
            "description": "card_sended",      
            "sender_id": sender_id,          
            "sender_name": sender_name,
            "recipient_id": recipient_id,
            "recipient_name": recipient_name,
            "card_name": card_name           
        }
        await self.broadcast_to_game(message, game_id)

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
    
    async def notify_card_taken_from_discard(
        self, game_id: int, player_id: int, player_name: str, card_name: str
    ):
        """
        Notifica que un jugador tomó una carta del descarte (ej. Look into the ashes).
        """
        message = {
            "type": "notify",
            "description": "taken_from_discard",
            "player_id": player_id,
            "player_name": player_name,
        }
        await self.broadcast_to_game(message, game_id)
    
    async def notify_card_taken_from_draft(
        self, game_id: int, player_id: int, player_name: str, card_name: str
    ):
        """
        Notifica que un jugador tomó una carta del draft.
        """
        message = {
            "type": "notify",
            "description": "taken_from_draft",
            "player_id": player_id,
            "player_name": player_name,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_draft_refilled(self, game_id: int, new_cards: list):
        """
        Notifica a todos qué nuevas cartas rellenaron el draft.
        'new_cards' es una lista de diccionarios de cartas (ej: [{"id": X, "name": "Y"}, ...])
        """
        message = {
            "type": "notify",
            "description": "draft_refilled",
            "game_id": game_id,
            "new_cards": new_cards,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_early_train_to_paddington(
        self, game_id: int, player_id: int, player_name: str, amount: int
    ):
        """
        Notifica que se jugó "Early Train To Paddington" y [amount] cartas se movieron.
        """
        message = {
            "type": "notify",
            "description": "early_train_to_paddington",
            "player_id": player_id,
            "player_name": player_name,
            "amount": amount,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_added_to_set(
        self, game_id: int, player_id: int, player_name: str, card_name: str, set_id: int
    ):
        """
        Notifica que un jugador añadió una carta a un set existente.
        """
        message = {
            "type": "notify",
            "description": "added_to_set",
            "player_id": player_id,
            "player_name": player_name,
            "card_name": card_name,
            "set_id": set_id,
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_murderer_reveal(self, game_id: int, player_id: int, player_name: str):
        """
        Notify all players that the murderer has been revealed.
        """
        message = {
            "type": "notify",
            "description": "murderer_reveal",
            "player_id": player_id,
            "player_name": player_name
        }
        await self.broadcast_to_game(message, game_id)
        
    async def notify_card_trade(
        self, 
        game_id: int, 
        sender_id: int, 
        sender_name: str,
        objetive_id: int,       
        objetive_name: str,     
        card_name: str
    ):
        """
        Notifica a todos que se inició un "Card Trade".
        """
        message = {
            "type": "notify",
            "description": "card_trade",     
            "sender_id": sender_id,
            "sender_name": sender_name,
            "objetive_id": objetive_id,
            "objetive_name": objetive_name,
            # "card_name": card_name  
        }
        await self.broadcast_to_game(message, game_id)


    async def notify_dead_card_folly_started(
        self, game_id: int, player_id: int, player_name: str, way: str
    ):
        """Notifica que se jugó 'Dead Card Folly'."""
        message = {
            "type": "notify",
            "description": "dead_card_folly", 
            "player_id": player_id,
            "player_name": player_name,
            "way": way,
        }
        await self.broadcast_to_game(message, game_id)

    def clear_votes(self, game_id: int):
        """Borra la mesa de votación para una partida."""
        self.active_votes[game_id] = {}

    def add_vote(self, game_id: int, voter_id: int, target_id: int):
        """Agrega un voto. Lanza error si ya votó."""
        if game_id not in self.active_votes:
            self.active_votes[game_id] = {}
            
        if voter_id in self.active_votes[game_id]:
            raise HTTPException(status_code=409, detail="Player has already voted")
            
        self.active_votes[game_id][voter_id] = target_id

    def get_votes(self, game_id: int) -> Dict[int, int]:
        return self.active_votes.get(game_id, {})

    async def notify_point_suspicious_started(
        self, game_id: int, player_id: int, player_name: str
    ):
        message = {
            "type": "notify",
            "description": "point_your_suspicion_started",
            "player_id": player_id,
            "player_name": player_name,
            #"message": f"{player_name} jugó 'Apunta tus Sospechas'. ¡Todos a votar!"
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_suspicion_result(
        self, game_id: int, target_id: int, target_name: str, votes_count: int
    ):
        message = {
            "type": "notify",
            "description": "point_your_suspicion_result",
            "player_id": target_id,
            #"target_name": target_name,
            "votes": votes_count,
            "player_selected": target_name,
        }
        await self.broadcast_to_game(message, game_id)
        
    async def notify_fallen_disgrace_social(self, game_id: int, player_id: int, player_name: str):
        """
        Notify all players that a player has fallen into disgrace social.
        """
        message = {
            "type": "notify",
            "description": "fallen_disgrace_social",
            "player_id": player_id,
            "player_name": player_name
        }
        await self.broadcast_to_game(message, game_id)

    async def notify_left_disgrace_social(self, game_id: int, player_id: int, player_name: str):
        """
        Notify all players that a player has left disgrace social.
        """
        message = {
            "type": "notify",
            "description": "left_disgrace_social",
            "player_id": player_id,
            "player_name": player_name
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