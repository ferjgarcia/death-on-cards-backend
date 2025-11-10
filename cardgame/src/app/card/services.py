"""Card Services."""

from app.card.models import Card, CardTrade
from app.card.dtos import CardType
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
import random
from typing import Dict
from fastapi import HTTPException
from app.game.models import Game
from app.player.models import Player
from typing import List, Optional
from app.player.dtos import Rol
from app.card.constants import (
    VALID_PLAY,
    MASTER_CARD_SPECS,
    VALID_COMBINATIONS,
)
from app.card.schemas import TopDiscardsLastFiveResponse, TopDiscardItem
from app.websocket.manager import websocket_manager
from app.player.services import PlayerService

class CardService:
    """Handles business logic related to Card entities."""

    def __init__(self, db: Session):
        self._db = db

    def get_deck_count(self, game_id: int) -> dict:
        """
        Retrieves the count of cards in the main DECK
        """
        deck_count = (
            self._db.query(Card)
            .filter(Card.game_id == game_id, Card.ubication == "DECK")
            .count()
        )
        return {"deck_count": deck_count}

    def get_top_discard(self, game_id: int) -> dict:
        last_discard_db = (
            self._db.query(Card)
            .filter(Card.game_id == game_id, Card.ubication == "DISCARD")
            .order_by(desc(Card.discard_order))
            .limit(5)
            .all()
        )
        top_discards_formatted = [
            {"id": card.id, "name": card.name} for card in last_discard_db
        ]
        return {"last_discard": top_discards_formatted}

    def get_last_five_discard(self, game_id: int) -> dict:
        top_discards_db = (
            self._db.query(Card)
            .filter(Card.game_id == game_id, Card.ubication == "DISCARD")
            .order_by(desc(Card.discard_order))
            .limit(5)
            .all()
        )
        top_discards_formatted = [
            {"id": card.id, "name": card.name} for card in top_discards_db
        ]
        return TopDiscardsLastFiveResponse(top_discards=top_discards_formatted).model_dump()

    def look_into_the_ashes_event(
        self, game_id: int, player_id: int, card_event_id: int
    ) -> dict:
        """
        Trigger the 'Look into the Ashes' event: reveal the top 5 cards
        of the discard pile and consume the event card.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(
                status_code=403, detail="Player not in this game"
            )
        
        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")

        player_service = PlayerService(self._db)
        if player_service.get_attribute_player(player_id, "is_disgrace_social"):
            raise HTTPException(status_code=403, detail="Player is in social disgrace")

        card_event = (
            self._db.query(Card)
            .filter(Card.id == card_event_id, Card.player_id == player_id)
            .first()
        )

        if not card_event:
            raise HTTPException(status_code=404, detail="Event card not found in your hand")

        if card_event.name != "Look into the ashes":
            raise HTTPException(
                status_code=400,
                detail="The provided card ID is not 'Look into the ashes'",
            )

        if card_event.ubication != "HAND":
            raise HTTPException(
                status_code=400,
                detail="You can only play event cards from your hand.",
            )


        top_discards = self.get_last_five_discard(game_id)
        return top_discards

    def _transfer_card_to_hand(self, player: Player, card: Card) -> Card:
        """
        Función helper privada para mover una carta a la mano de un jugador.
        Resetea los estados de la carta.
        """
        current_hand_count = self._db.query(Card).filter(Card.player_id == player.id, Card.ubication == "HAND").count()
        if current_hand_count >= 6:
            raise HTTPException(status_code=400, detail="Hand is full")

        card.ubication = "HAND"
        card.player_id = player.id
        card.is_visible = False
        card.discard_order = None
        card.deck_order = None
        card.set_id = None
        
        self._db.add(card)
        return card

    def add_card_from_discard_to_hand(
        self, game_id: int, player_id: int, card_event_id: int, selected_card_id: int
    ) -> Card:
        """
        Validar y mover la carta seleccionada del descarte a la mano
        y consumir la carta de evento.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        
        player_service = PlayerService(self._db)
        if player_service.get_attribute_player(player_id, "is_disgrace_social"):
            raise HTTPException(status_code=403, detail="Player is in social disgrace")

        card_event = (
            self._db.query(Card)
            .filter(Card.id == card_event_id)
            .first()
        )

        top_5_ids = [
            c.id for c in self._db.query(Card.id)
            .filter(Card.game_id == game_id, Card.ubication == "DISCARD")
            .order_by(desc(Card.discard_order))
            .limit(6) 
            .all()
        ]
        
        if selected_card_id not in top_5_ids:
            raise HTTPException(status_code=400, detail="Selected card is not in the top 5 of the discard pile")
            
        card_to_take = self._db.get(Card, selected_card_id) 
        
        if not card_to_take or card_to_take.ubication != "DISCARD":
            raise HTTPException(status_code=404, detail="Selected card not found in discard")

        max_order = (
            self._db.query(func.max(Card.discard_order))
            .filter(Card.game_id == game_id, Card.ubication == "DISCARD")
            .scalar()
        )
        
        card_event.ubication = "DISCARD"
        card_event.player_id = None
        card_event.discard_order = (max_order or 0) + 1
        card_event.is_visible = False 
        self._db.add(card_event)
        
        self._db.flush() 

        taken_card = self._transfer_card_to_hand(player, card_to_take)
        
        self._db.commit()
        return taken_card

    # --- Card Trade logic ---
    def initiate_card_trade(self, game_id: int, sender_id: int, recipient_id: int, event_card_id: int) -> dict:
        """Create a CardTrade entry and consume the event card. Returns recipient hand options."""
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        sender = (
            self._db.query(Player)
            .filter(Player.id == sender_id, Player.game_id == game_id)
            .first()
        )
        recipient = (
            self._db.query(Player)
            .filter(Player.id == recipient_id, Player.game_id == game_id)
            .first()
        )

        if not sender or not recipient:
            raise HTTPException(status_code=404, detail="Player not found in this game")

        if sender_id == recipient_id:
            raise HTTPException(status_code=400, detail="Cannot target yourself")

        card_event = (
            self._db.query(Card)
            .filter(Card.id == event_card_id, Card.player_id == sender_id, Card.ubication == "HAND")
            .first()
        )
        if not card_event or card_event.name != "Card trade":
            raise HTTPException(status_code=400, detail="Invalid event card")

        # consume event card to discard (same behavior as other events)
        max_order = self._db.query(func.max(Card.discard_order)).filter(Card.game_id == game_id).scalar() or 0
        next_discard_order = max_order + 1
        card_event.ubication = "DISCARD"
        card_event.player_id = None
        card_event.discard_order = next_discard_order
        card_event.is_visible = True
        self._db.add(card_event)

        # create trade record
        trade = CardTrade(
            game_id=game_id,
            sender_id=sender_id,
            recipient_id=recipient_id,
            event_card_id=event_card_id,
            status="AWAITING_SENDER_CHOICE",
        )
        self._db.add(trade)
        self._db.commit()

        # prepare recipient hand options
        recipient_hand = (
            self._db.query(Card)
            .filter(Card.player_id == recipient_id, Card.ubication == "HAND")
            .all()
        )
        cards = [{"id": c.id, "name": c.name} for c in recipient_hand]
        return {"trade_id": trade.id, "cards": cards, "recipient": {"id": recipient.id, "name": recipient.name}}

    def sender_choose_card(self, game_id: int, sender_id: int, event_card_id: int, selected_card_id: int) -> dict:
        """Records sender's choice (card to take from recipient) and reserves the card."""
        trade = (
            self._db.query(CardTrade)
            .filter(CardTrade.event_card_id == event_card_id, CardTrade.game_id == game_id)
            .first()
        )
        if not trade:
            raise HTTPException(status_code=404, detail="Trade not found")
        if trade.sender_id != sender_id:
            raise HTTPException(status_code=403, detail="Not the trade initiator")
        if trade.status != "AWAITING_SENDER_CHOICE":
            raise HTTPException(status_code=400, detail="Trade not in correct state")

        # selected card must belong to recipient and be in hand
        card = self._db.query(Card).filter(Card.id == selected_card_id, Card.player_id == trade.recipient_id, Card.ubication == "HAND").with_for_update().first()
        if not card:
            raise HTTPException(status_code=404, detail="Selected card not found in recipient's hand")

        # reserve card to avoid being moved
        card.ubication = "PENDING_TRADE"
        self._db.add(card)

        trade.sender_choice_card_id = selected_card_id
        trade.status = "AWAITING_RECIPIENT_CHOICE"
        self._db.add(trade)
        self._db.commit()

        return {"trade_id": trade.id, "reserved_card_id": selected_card_id}

    def recipient_complete_trade(self, game_id: int, recipient_id: int, event_card_id: int, recipient_selected_card_id: int) -> dict:
        """Recipient selects which card to give (from sender). Perform atomic swap and finalize trade."""
        trade = (
            self._db.query(CardTrade)
            .filter(CardTrade.event_card_id == event_card_id, CardTrade.game_id == game_id)
            .first()
        )
        if not trade:
            raise HTTPException(status_code=404, detail="Trade not found")
        if trade.recipient_id != recipient_id:
            raise HTTPException(status_code=403, detail="Not the recipient for this trade")
        if trade.status != "AWAITING_RECIPIENT_CHOICE":
            raise HTTPException(status_code=400, detail="Trade not in correct state to complete")
        if not trade.sender_choice_card_id:
            raise HTTPException(status_code=400, detail="Sender choice not present")

        # reserve recipient's chosen card (must belong to sender)
        sender_card = self._db.query(Card).filter(Card.id == trade.sender_choice_card_id).with_for_update().first()
        if not sender_card or sender_card.ubication != "PENDING_TRADE":
            raise HTTPException(status_code=400, detail="Reserved sender card not available")

        recipient_card = self._db.query(Card).filter(Card.id == recipient_selected_card_id, Card.player_id == trade.sender_id, Card.ubication == "HAND").with_for_update().first()
        if not recipient_card:
            raise HTTPException(status_code=404, detail="Selected recipient card not found in sender's hand")

        # mark recipient_card as pending too
        recipient_card.ubication = "PENDING_TRADE"
        self._db.add(recipient_card)
        self._db.flush()

        # final safety: ensure both players won't exceed hand limits after swap (swap keeps counts equal)
        hand_count_sender = self._db.query(Card).filter(Card.player_id == trade.sender_id, Card.ubication == "HAND").count()
        hand_count_recipient = self._db.query(Card).filter(Card.player_id == trade.recipient_id, Card.ubication == "HAND").count()
        if hand_count_sender > 6 or hand_count_recipient > 6:
            raise HTTPException(status_code=400, detail="Hand size constraint violated")

        # perform swap: sender takes sender_card (which currently belonged to recipient), recipient takes recipient_card (which belonged to sender)
        card_from_recipient = sender_card
        card_from_sender = recipient_card

        card_from_recipient.player_id = trade.sender_id
        card_from_recipient.ubication = "HAND"
        card_from_recipient.is_visible = False

        card_from_sender.player_id = trade.recipient_id
        card_from_sender.ubication = "HAND"
        card_from_sender.is_visible = False

        trade.recipient_choice_card_id = recipient_selected_card_id
        trade.status = "COMPLETED"
        self._db.add(card_from_recipient)
        self._db.add(card_from_sender)
        self._db.add(trade)
        self._db.commit()

        # refresh names for notifications
        player_service = PlayerService(self._db)
        sender_info = player_service.get_info_player(trade.sender_id)
        recipient_info = player_service.get_info_player(trade.recipient_id)

        return {
            "sender_id": trade.sender_id,
            "sender_name": sender_info.name,
            "recipient_id": trade.recipient_id,
            "recipient_name": recipient_info.name,
            "card_taken": {"id": card_from_recipient.id, "name": card_from_recipient.name},
            "card_given": {"id": card_from_sender.id, "name": card_from_sender.name},
        }

    def _refill_draft(self, game_id: int) -> list[Card]: 
        """
        Función helper privada para reponer el draft.
        Toma 1 carta del DECK y la mueve a DRAFT.
        """
        current_draft_count = (
            self._db.query(Card)
            .filter(Card.game_id == game_id, Card.ubication == "DRAFT")
            .count()
        )
        
        if current_draft_count >= 3:
            return [] 

        needed = 3 - current_draft_count

        new_draft_cards = (
            self._db.query(Card)
            .filter(
                Card.game_id == game_id,
                Card.ubication == "DECK",
                Card.name != "Murderer escapes!",
            )
            .order_by(Card.deck_order)
            .limit(needed)
            .all()
        )

        if not new_draft_cards:
            return [] 

        for card in new_draft_cards:
            card.ubication = "DRAFT"
            card.deck_order = None
            self._db.add(card)
        
        return new_draft_cards 

    async def add_card_from_draft_to_hand( 
        self, game_id: int, player_id: int, selected_card_id: int
    ) -> Card:
        """
        Permite al jugador en turno tomar una carta del DRAFT.
        ¡Ahora también maneja AMBAS notificaciones WS!
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")
        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        player_service = PlayerService(self._db)

        card_to_take = self._db.get(Card, selected_card_id)
        if (
            not card_to_take 
            or card_to_take.game_id != game_id 
            or card_to_take.ubication != "DRAFT"
        ):
            raise HTTPException(status_code=404, detail="Card not found in draft")
            
        taken_card = self._transfer_card_to_hand(player, card_to_take)
        
        player_service = PlayerService(self._db)
        player_name = player_service.get_info_player(player_id).name

        await websocket_manager.notify_card_taken_from_draft( 
            game_id, player_id, player_name, taken_card.name
        )
        self._db.flush()
        
        refilled_cards = self._refill_draft(game_id)
        
        if refilled_cards:
            new_cards_data = [
                {"id": c.id, "name": c.name, "type": c.type} for c in refilled_cards 
            ]
            await websocket_manager.notify_draft_refilled(game_id, new_cards_data) 
        
        self._db.commit()
        return taken_card

    def deal_secret_roles(self, game: Game) -> List[Card]:
        """
        Assign the role (Murderer, Accomplice, Innocent) to each player,
        update their role in the DB, and create the 3 secret cards each
        receives.
        """

        num_players = len(game.player)

        try:
            NORMAL_SECRET_CARD = {"name": "S", "type": CardType.SECRET}
            MURDERER_CARD = {
                "name": "YOU'RE THE MURDERER!!",
                "type": CardType.SECRET,
            }
            ACCOMPLICE_CARD = {
                "name": "YOU'RE THE ACCOMPLICE!",
                "type": CardType.SECRET,
            }

            player_ids = [p.id for p in game.player]

            murderer_id = random.sample(player_ids, 1)[0]

            accomplice_id: Optional[int] = None

            if num_players >= 5:
                remaining_ids = [
                    pid for pid in player_ids if pid != murderer_id
                ]
                if remaining_ids:
                    accomplice_id = random.sample(remaining_ids, 1)[0]

            all_secret_cards: List[Card] = []

            for player in game.player:
                player_id = player.id
                card_specs_to_assign: List[dict] = []

                if player_id == murderer_id:
                    player.rol = Rol.MURDERER
                    card_specs_to_assign.append(MURDERER_CARD)
                    filler_count = 2
                elif player_id == accomplice_id:
                    player.rol = Rol.ACCOMPLICE
                    card_specs_to_assign.append(ACCOMPLICE_CARD)
                    filler_count = 2
                else:
                    player.rol = Rol.DETECTIVE
                    filler_count = 3

                self._db.add(player)

                for _ in range(filler_count):
                    card_specs_to_assign.append(NORMAL_SECRET_CARD)

                for index, spec in enumerate(card_specs_to_assign):
                    all_secret_cards.append(
                        Card(
                            name=spec["name"],
                            type=spec["type"],
                            ubication="SECRET",
                            is_visible=False,
                            player=player,
                            game=game,
                            hand_secret_order=index,
                        )
                    )

            self._db.add_all(all_secret_cards)
            self._db.commit()
            return all_secret_cards

        except HTTPException:
            self._db.rollback()
            raise
        except Exception as e:
            self._db.rollback()
            raise HTTPException(
                status_code=500,
                detail=f"Error al repartir roles y cartas secretas: {str(e)}",
            )

    def create_deck_and_deal(self, game_id):
        """
        Creates all the cards for the game, deals them
        (1 NSF + 5 additional cards) and stores the deck order.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        num_players = len(game.player)
        deck_pool_cards: List[Card] = []
        nsf_count = 0
        for card_spec, count in MASTER_CARD_SPECS:
            if card_spec["name"] == "Not so fast...":
                nsf_count = count
                continue
            for _ in range(count):
                deck_pool_cards.append(
                    Card(
                        name=card_spec["name"],
                        type=card_spec["type"],
                        ubication="DECK",
                        is_visible=False,
                        game=game,
                    )
                )
        hand_cards: List[Card] = []
        for player in game.player:
            hand_cards.append(
                Card(
                    name="Not so fast...",
                    type="INSTANT",
                    ubication="HAND",
                    is_visible=False,
                    player=player,
                    game=game,
                )
            )
        remaining_nsf = nsf_count - num_players
        for _ in range(remaining_nsf):
            deck_pool_cards.append(
                Card(
                    name="Not so fast...",
                    type="INSTANT",
                    ubication="DECK",
                    is_visible=False,
                    game=game,
                )
            )
        random.shuffle(deck_pool_cards)
        cards_to_deal_count = num_players * 5
        cards_for_hand_update = deck_pool_cards[:cards_to_deal_count]
        remaining_deck_cards = deck_pool_cards[cards_to_deal_count:]
        for i, card in enumerate(cards_for_hand_update):
            player = game.player[i % num_players]
            card.ubication = "HAND"
            card.is_visible = False
            card.player = player
            hand_cards.append(card)
        final_deck = remaining_deck_cards
        random.shuffle(final_deck)
        draft_cards = final_deck[:3]
        for card in draft_cards:
            card.ubication = "DRAFT"
        final_deck = final_deck[3:]
        final_deck.append(
            Card(
                name="Murderer escapes!",
                type="EVENT",
                ubication="DECK",
                is_visible=True,
                game=game,
            )
        )
        all_new_cards = hand_cards + draft_cards + final_deck
        for order, card in enumerate(final_deck):
            card.deck_order = order + 1
            card.ubication = "DECK"
        self._db.add_all(all_new_cards)
        self._db.commit()
        return all_new_cards

    def add_card(self, game_id: int, player_id: int, count: int):
        """
        Allows a player to draw 'count' cards from the regular deck.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        if game.status == "FINISHED" or game.status == "CREATED":
            raise HTTPException(status_code=409, detail="Game not active")
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(
                status_code=403, detail="Player not in this game"
            )
        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        cards_in_hand = (
            self._db.query(Card)
            .filter(Card.player_id == player_id, Card.ubication == "HAND")
            .count()
        )
        if count < 1 or count > (6 - cards_in_hand):
            raise HTTPException(status_code=400,
                                detail="Invalid card quantity")
        deck_cards = (
            self._db.query(Card)
            .filter(
                Card.ubication == "DECK",
                Card.game_id == game_id,
                Card.name != "Murderer escapes!",
            )
            .limit(count)
            .all()
        )
        if len(deck_cards) < count:
            raise HTTPException(
                status_code=409, detail="Not enough cards in deck"
            )
        for card in deck_cards:
            card.ubication = "HAND"
            card.player_id = player_id
            card.is_visible = False
        self._db.commit()
        drawn_cards = [
            {
                "id": c.id,
                "name": c.name,
                "type": c.type,
            }
            for c in deck_cards
        ]
        new_deck_count = (
            self._db.query(Card)
            .filter(Card.ubication == "DECK", Card.game_id == game_id)
            .count()
        )
        return {
            "drawn_cards": drawn_cards,
            "new_deck_count": [{"count": new_deck_count}],
        }

    def discard_card(self, game_id: int, player_id: int, cards_id: List[int]):
        """
        Allows a player to discard one or more cards from their hand.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(
                status_code=403, detail="Player not in this game"
            )
        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        if not cards_id or not isinstance(cards_id, list):
            raise HTTPException(status_code=400, detail="Invalid card ID list")
        hand_cards = (
            self._db.query(Card)
            .filter(
                Card.player_id == player_id,
                Card.ubication == "HAND",
                Card.id.in_(cards_id),
            )
            .order_by(Card.id)
            .all()
        )
        if len(hand_cards) != len(cards_id):
            raise HTTPException(
                status_code=400, detail="One or more cards not in your hand"
            )
        max_order = (
            self._db.query(func.max(Card.discard_order))
            .filter(Card.game_id == game_id, Card.ubication == "DISCARD")
            .scalar()
        )
        next_discard_order = (max_order or 0) + 1
        self._db.query(Card).filter(
            Card.game_id == game_id,
            Card.ubication == "DISCARD",
            Card.is_visible == True,
        ).update({Card.is_visible: False}, synchronize_session="fetch")
        for card in hand_cards:
            card.ubication = "DISCARD"
            card.player_id = None
            card.discard_order = next_discard_order
            next_discard_order += 1
            if card.id == cards_id[-1]:
                card.is_visible = True
            else:
                card.is_visible = False
        self._db.commit()
        discarded_cards = [
            {
                "id": c.id,
                "name": c.name,
                "type": c.type,
                "ubication": c.ubication,
                "is_visible": c.is_visible,
                "discard_order": c.discard_order,
            }
            for c in hand_cards
        ]
        return discarded_cards

    def get_draft_cards(self, game_id: int):
        """
        Returns the 3 draft cards for the given game.
        """
        cards = (
            self._db.query(Card)
            .filter(Card.game_id == game_id, Card.ubication == "DRAFT")
            .limit(3)
            .all()
        )
        return cards

    def play_set(self, game_id: int, player_id: int, cards_id: List[int]):
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(
                status_code=403, detail="Player not in this game"
            )
        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        
        player_service = PlayerService(self._db)
        if player_service.get_attribute_player(player_id, "is_disgrace_social"):
            raise HTTPException(status_code=403, detail="Player is in social disgrace")
        
        if not cards_id or not isinstance(cards_id, list):
            raise HTTPException(status_code=400, detail="Invalid card ID list")
        selected_cards = (
            self._db.query(Card)
            .filter(
                Card.player_id == player_id,
                Card.ubication == "HAND",
                Card.id.in_(cards_id),
            )
            .all()
        )
        if len(selected_cards) != len(cards_id):
            raise HTTPException(
                status_code=400, detail="One or more cards not in your hand"
            )

        def is_valid_set(cards: List[Card]) -> bool:
            real_cards = [c for c in cards if c.name != "Harley Quin Wildcard"]
            if not real_cards:
                return False
            real_names = set(c.name for c in real_cards)
            beresford_names = {"Tommy Beresford", "Tuppence Beresford"}
            if real_names <= beresford_names:
                if len(cards) != 2:
                    return False
                return set(c.name for c in cards) in VALID_COMBINATIONS
            if len(real_names) != 1:
                return False
            detective_name = real_cards[0].name
            required_count = next(
                (
                    count
                    for d, count in VALID_PLAY
                    if d["name"] == detective_name
                ),
                None,
            )
            if required_count is None:
                return False
            if not any(c.name == detective_name for c in cards):
                return False
            if len(cards) != required_count:
                return False
            return True

        if not is_valid_set(selected_cards):
            raise HTTPException(
                status_code=400,
                detail="Invalid set: check detective, Wildcards,"
                "and count rules",
            )
        
        last_set_id = self._db.query(func.max(Card.set_id)).filter(Card.game_id == game_id).scalar()
        new_set_id = (last_set_id or 0) + 1
        for c in selected_cards:
            c.ubication = "SET"
            c.is_visible = True
            c.set_id = new_set_id 
        self._db.commit()
        return selected_cards

    def steal_set(
        self,
        game_id: int,
        player_id: int,
        cards_id: List[int],
        card_event_id: int,
    ):
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        card = (
            self._db.query(Card)
            .filter(Card.id == card_event_id, Card.game_id == game_id)
            .first()
        )
        if not card and card.name != "ANOTHER VICTIM":
            raise HTTPException(
                status_code=400,
                detail="This card can't steal a set,"
                "use the card: Another Victim"
            )
        if not player:
            raise HTTPException(
                status_code=403, detail="Player not in this game"
            )
        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        
        player_service = PlayerService(self._db)
        if player_service.get_attribute_player(player_id, "is_disgrace_social"):
            raise HTTPException(status_code=403, detail="Player is in social disgrace")
        
        if not cards_id or not isinstance(cards_id, list):
            raise HTTPException(status_code=400, detail="Invalid card ID list")
        stolen_cards = self._db.query(Card).filter(Card.id.in_(cards_id)).all()
        if len(stolen_cards) != len(cards_id):
            raise HTTPException(
                status_code=404, detail="One or more cards not found"
            )
        victim_id = stolen_cards[0].player_id
        if not victim_id:
            raise HTTPException(
                status_code=400, detail="The selected set has no owner"
            )
        if victim_id == player_id:
            raise HTTPException(
                status_code=400, detail="You cannot steal from yourself"
            )
        for card in stolen_cards:
            if card.ubication != "SET":
                raise HTTPException(
                    status_code=400,
                    detail="You can only steal cards that are part of a set",
                )
            if card.player_id != victim_id:
                raise HTTPException(
                    status_code=400,
                    detail="The selected cards do not belong"
                    "to the same player",
                )
            card.player_id = player_id
        self._db.commit()
        return stolen_cards

    def discard_not_so_fast(
        self,
        game_id: int,
        player_id: int,
        event_card_id: int,
        selected_player_id: int,
    ):
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(
                status_code=403, detail="Player not in this game"
            )

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        
        player_service = PlayerService(self._db)
        if player_service.get_attribute_player(player_id, "is_disgrace_social"):
            raise HTTPException(status_code=403, detail="Player is in social disgrace")

        event_card = (
            self._db.query(Card)
            .filter(Card.id == event_card_id, Card.game_id == game_id)
            .first()
        )
        if not event_card:
            raise HTTPException(status_code=404, detail="Event card not found")

        if event_card.name != "Cards off the table":
            raise HTTPException(
                status_code=400,
                detail="Invalid event card"
            )

        selected_player = (
            self._db.query(Player)
            .filter(Player.id == selected_player_id, Player.game_id == game_id)
            .first()
        )
        if not selected_player:
            raise HTTPException(status_code=404, detail="Selected player not found")

        cards_not_so_fast = (
            self._db.query(Card)
            .filter(
                Card.player_id == selected_player_id,
                Card.name == "Not so fast...",
                Card.ubication == "HAND"
            )
            .all()
        )

        if not cards_not_so_fast:
            return []

        cards_not_so_fast_ids = [card.id for card in cards_not_so_fast]

        max_order = (
            self._db.query(func.max(Card.discard_order))
            .filter(Card.game_id == game_id, Card.ubication == "DISCARD")
            .scalar()
        )

        next_discard_order = (max_order or 0) + 1

        self._db.query(Card).filter(
            Card.game_id == game_id,
            Card.ubication == "DISCARD",
            Card.is_visible == True,
        ).update({Card.is_visible: False}, synchronize_session="fetch")

        for card in cards_not_so_fast:
            card.ubication = "DISCARD"
            card.player_id = None

            card.discard_order = next_discard_order
            next_discard_order += 1

            if card.id == cards_not_so_fast_ids[-1]:
                card.is_visible = True
            else:
                card.is_visible = False

        self._db.commit()

        discarded_cards = [
            {
                "id": c.id,
                "name": c.name,
                "type": c.type,
                "ubication": c.ubication,
                "is_visible": c.is_visible,
                "discard_order": c.discard_order,
            }
            for c in cards_not_so_fast
        ]

        self._db.commit()
        return discarded_cards


    def delay_escape(self, game_id: int, player_id: int, event_card_id: int):
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(
                status_code=403, detail="Player not in this game"
            )

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        
        player_service = PlayerService(self._db)
        if player_service.get_attribute_player(player_id, "is_disgrace_social"):
            raise HTTPException(status_code=403, detail="Player is in social disgrace")

        event_card = (
            self._db.query(Card)
            .filter(Card.id == event_card_id,
                    Card.game_id == game_id,
                    Card.player_id == player_id)
            .first()
        )
        if not event_card:
            raise HTTPException(status_code=404, detail="Event card not found")

        if event_card.name != "Delay the murderer's escape!":
            raise HTTPException(
                status_code=400,
                detail="Invalid event card"
            )

        last_five_discarded = (
            self._db.query(Card)
            .filter(Card.game_id == game_id,
                    Card.ubication == "DISCARD")
            .order_by(Card.discard_order.desc())
            .limit(5)
            .all()
        )

        for card in last_five_discarded:
            card.is_visible = False
            card.discard_order = None
            card.ubication = "DECK"

        self._db.commit()
        return last_five_discarded

    def reindex_player_secret_hand(self, player_id: int):
        """
        Reajusta los valores de 'hand_secret_order' (0, 1, 2...), correcta indecion
        """
        remaining_secret_cards = self._db.query(Card).filter(
            Card.player_id == player_id,
            Card.ubication == "SECRET"
        ).order_by(Card.hand_secret_order).all()
        for new_index, card in enumerate(remaining_secret_cards):
            if card.hand_secret_order != new_index:
                card.hand_secret_order = new_index
                self._db.add(card)
        self._db.commit()

    def reveal_secret_card(self, game_id: int, revealer_player_id: int, target_player_id: int, card_index: int) -> Optional[Card]:
        """
        Busca una carta por su posición (hand_secret_order) de un jugador objetivo,
        la revela, y re-indexa la mano de cartas secretas restantes.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        revealer = (
            self._db.query(Player)
            .filter(Player.id == revealer_player_id, Player.game_id == game_id)
            .first()
        )
        if not revealer:
            raise HTTPException(
                 status_code=403, detail="Revealer player not in this game"
            )
        target_player = (
            self._db.query(Player)
            .filter(Player.id == target_player_id, Player.game_id == game_id)
            .first()
        )
        if not target_player:
            raise HTTPException(
                status_code=404, detail="Target player not found in this game"
            )
        card_to_reveal = self._db.query(Card).filter(
            Card.player_id == target_player_id,
            Card.ubication == "SECRET",
            Card.hand_secret_order == card_index
        ).first()
        if not card_to_reveal:
            raise HTTPException(
                status_code=404,
                detail=f"No secret card found for Player {target_player_id} at index {card_index}"
            )
        card_to_reveal.is_visible = True
        self._db.add(card_to_reveal)
        self._db.commit()
        return card_to_reveal

    def win_revealing_the_murderer(self, game_id: int):
        """
        Handle the win condition when the murderer is revealed.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
            
        game.status = "FINISHED"
        
        self._db.add(game)
        self._db.commit()
        
    def hide_secret_card(
        self,
        game_id: int,
        player_id: int,
        target_player_id: int,
        card_index: int
    ) -> Card:
        """
        Oculta una carta secreta REVELADA (la convierte de vuelta a secreta).
        Set de detective: 'Parker Pyne'.
        """
        player = self._db.query(Player).filter(
            Player.id == player_id,
            Player.game_id == game_id
        ).first()
        if not player:
            raise HTTPException(status_code=404, detail="Player not in this game")
        target_player = (
            self._db.query(Player)
            .filter(Player.id == target_player_id, Player.game_id == game_id)
            .first()
        )
        if not target_player:
            raise HTTPException(
                status_code=404, detail="Target player not found in this game"
            )
        card_to_hide = self._db.query(Card).filter(
            Card.player_id == target_player_id,
            Card.ubication == "SECRET",
            Card.hand_secret_order == card_index
        ).first()
        if not card_to_hide:
            raise HTTPException(
                status_code=404,
                detail=f"No secret card found for Player {target_player_id} at index {card_index}"
            )
        if not card_to_hide.is_visible:
            raise HTTPException(
                status_code=400,
                detail="Card must be revealed to hide it"
            )
        card_to_hide.is_visible = False
        self._db.add(card_to_hide)
        self._db.commit()
        return card_to_hide
    
    def transfer_revealed_secret(
        self, 
        game_id: int, 
        player_id: int, 
        card_event_id: int,
        source_player_id: int, 
        revealed_card_index: int,
        target_player_id: int
    ) -> Card:
        """
        Transfiere una carta secreta REVELADA de un jugador a los secretos de otro jugador.
        Evento: 'And Then There Was One More'.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        player = self._db.query(Player).filter(
            Player.id == player_id,
            Player.game_id == game_id
        ).first()
        if not player:
            raise HTTPException(status_code=404, detail="Player not in this game")
        event_card = self._db.query(Card).filter(
            Card.id == card_event_id,
            Card.player_id == player_id,
            Card.type == CardType.EVENT
        ).first()
        if not event_card:
            raise HTTPException(status_code=404, detail="Event card not found")
        source_player = self._db.query(Player).filter(
            Player.id == source_player_id,
            Player.game_id == game_id
        ).first()
        if not source_player:
            raise HTTPException(status_code=404, detail="Source player not found")
        target_player = self._db.query(Player).filter(
            Player.id == target_player_id,
            Player.game_id == game_id
        ).first()
        if not target_player:
            raise HTTPException(status_code=404, detail="Target player not found")
        source_secret_cards = (
            self._db.query(Card)
            .filter(
                Card.player_id == source_player_id,
                Card.ubication == "SECRET"
            )
            .order_by(Card.hand_secret_order)
            .all()
        )
        if not source_secret_cards:
            raise HTTPException(
                status_code=400,
                detail="Source player has no secret cards"
            )
        if revealed_card_index < 0 or revealed_card_index >= len(source_secret_cards):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid card index {revealed_card_index}. Player has {len(source_secret_cards)} secret cards"
            )
        card_to_transfer = source_secret_cards[revealed_card_index]
        if not card_to_transfer.is_visible:
            raise HTTPException(
                status_code=400,
                detail="Card must be revealed to transfer it"
            )
        target_secret_cards = (
            self._db.query(Card)
            .filter(
                Card.player_id == target_player_id,
                Card.ubication == "SECRET"
            )
            .all()
        )
        new_order = len(target_secret_cards)
        card_to_transfer.player_id = target_player_id
        card_to_transfer.is_visible = False
        card_to_transfer.hand_secret_order = new_order
        self._db.add(card_to_transfer)
        self._db.commit()
        self.reindex_player_secret_hand(source_player_id)
        event_card.ubication = "DISCARD"
        event_card.player_id = None
        self._db.add(event_card)
        self._db.commit()
        return card_to_transfer
    
    def send_card(
        self,
        game_id: int,
        player_id: int,
        card_id: int,
        target_player_id: int,
    ):
        
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(
                status_code=403, detail="Player not in this game"
            )

        #if game.current_turn != player_id:
        #    raise HTTPException(status_code=403, detail="Not your turn")
        
        player_service = PlayerService(self._db)
        if player_service.get_attribute_player(player_id, "is_disgrace_social"):
            raise HTTPException(status_code=403, detail="Player is in social disgrace")

        if player_id == target_player_id:
             raise HTTPException(status_code=400, detail="Cannot send card to yourself")

        card = (
            self._db.query(Card)
            .filter(
                Card.id == card_id,
                Card.player_id == player_id,
                Card.ubication == "HAND",
                Card.game_id == game_id
            )
            .first()
        )

        if not card:
            raise HTTPException(
                status_code=404, detail="Card not found in your hand"
            )

        target_player = (
            self._db.query(Player)
            .filter(Player.id == target_player_id, Player.game_id == game_id)
            .first()
        )
        if not target_player:
            raise HTTPException(
                status_code=404, detail="Target player not found in this game"
            )

        card.player_id = target_player_id
        card.ubication = "HAND"

        self._db.commit()
        self._db.refresh(card)
        return card
    
    async def play_early_train_to_paddington(
        self, game_id: int, player_id: int, card_event_id: int
    ):
        """
        Permite a CUALQUIER jugador jugar "Early Train To Paddington".
        Mueve la carta de evento y HASTA 6 cartas del mazo al descarte.
        No mueve la carta "Murderer escapes!".
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
            
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        
        player_service = PlayerService(self._db)
        if player_service.get_attribute_player(player_id, "is_disgrace_social"):
            raise HTTPException(status_code=403, detail="Player is in social disgrace")

        card_event = self._db.query(Card).filter(
            Card.id == card_event_id, 
            Card.player_id == player_id, 
            Card.ubication == "HAND"
        ).first()
        
        if not card_event or card_event.name != "Early train to paddington": 
            raise HTTPException(status_code=400, detail="Invalid event card")

        cards_to_move = (
            self._db.query(Card)
            .filter(
                Card.game_id == game_id,
                Card.ubication == "DECK",
                Card.name != "Murderer escapes!", 
            )
            .order_by(Card.deck_order)
            .limit(6) 
            .all()
        )

        self._db.query(Card).filter(
            Card.game_id == game_id,
            Card.ubication == "DISCARD",
            Card.is_visible == True,
        ).update({Card.is_visible: False}, synchronize_session="fetch")

        max_order = (
            self._db.query(func.max(Card.discard_order))
            .filter(Card.game_id == game_id)
            .scalar() or 0
        )
        
        next_discard_order = max_order + 1
        card_event.ubication = "DISCARD"
        card_event.player_id = None
        card_event.discard_order = next_discard_order
        card_event.is_visible = False 
        self._db.add(card_event)
        
        if cards_to_move:
            for card in cards_to_move:
                next_discard_order += 1
                card.ubication = "DISCARD"
                card.player_id = None
                card.deck_order = None
                card.discard_order = next_discard_order
                card.is_visible = False
                self._db.add(card)

            cards_to_move[-1].is_visible = True
        
        else:
            card_event.is_visible = True
        
        player_service = PlayerService(self._db)
        player_name = player_service.get_info_player(player_id).name
        
        num_moved = len(cards_to_move) 
        
        await websocket_manager.notify_early_train_to_paddington(
            game_id, player_id, player_name, num_moved
        )
        
        self._db.commit()
        
        return {"moved_cards": num_moved}
    
    async def add_to_set(
        self, game_id: int, player_id: int, card_id: int, set_id: int
    ) -> Card:
        """
        Añade una carta (Detective o Adriane OLiver) de la mano del jugador
        a uno de sus sets ya existentes.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
            
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        
        player_service = PlayerService(self._db)
        if player_service.get_attribute_player(player_id, "is_disgrace_social"):
            raise HTTPException(status_code=403, detail="Player is in social disgrace")

        card_to_add = self._db.query(Card).filter(
            Card.id == card_id, 
            Card.player_id == player_id, 
            Card.ubication == "HAND"
        ).first()
        
        if not card_to_add:
            raise HTTPException(status_code=404, detail="Card not found in your hand")

        if card_to_add.name == "Harley Quin Wildcard":
            raise HTTPException(
                status_code=400, 
                detail="Cannot add a Harley Quin Wildcard to an existing set"
            )

        target_set_cards = self._db.query(Card).filter(
            Card.game_id == game_id,
            Card.player_id == player_id, 
            Card.set_id == set_id,
            Card.ubication == "SET"
        ).all()
        
        if not target_set_cards:
            raise HTTPException(status_code=404, detail="Set not found or does not belong to you")

        principal_detective_name = None
        for card in target_set_cards:
            if card.name != "Harley Quin Wildcard":
                principal_detective_name = card.name
                break
        
        if not principal_detective_name:
            raise HTTPException(status_code=500, detail="Set has no principal detective")

        card_to_add_name = card_to_add.name
        is_valid_add = False

        if card_to_add_name == "Adriane OLiver":
            is_valid_add = True

        beresford_names = {"Tommy Beresford", "Tuppence Beresford"}
        if principal_detective_name in beresford_names:
            if card_to_add_name in beresford_names:
                is_valid_add = True

        elif card_to_add_name == principal_detective_name:
            is_valid_add = True

        if not is_valid_add:
            raise HTTPException(
                status_code=400, 
                detail=f"Cannot add '{card_to_add_name}' to a set of '{principal_detective_name}'"
            )

        card_to_add.ubication = "SET"
        card_to_add.set_id = set_id
        card_to_add.is_visible = True
        self._db.add(card_to_add)
        
        player_service = PlayerService(self._db)
        player_name = player_service.get_info_player(player_id).name
        
        await websocket_manager.notify_added_to_set(
            game_id, player_id, player_name, card_to_add.name, set_id
        )
        
        self._db.commit()
        return card_to_add

    async def play_card_trade(
        self, game_id: int, player_id: int, card_event_id: int, target_player_id: int
    ):
        """
        Valida y consume "Card Trade".
        Solo notifica a todos que la acción comenzó.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
            
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")

        #if game.current_turn != player_id:
        #    raise HTTPException(status_code=403, detail="Not your turn")

        target_player = (
            self._db.query(Player)
            .filter(Player.id == target_player_id, Player.game_id == game_id)
            .first()
        )
        if not target_player:
            raise HTTPException(status_code=404, detail="Target player not found")

        card_event = self._db.query(Card).filter(
            Card.id == card_event_id, 
            Card.player_id == player_id, 
            Card.ubication == "HAND"
        ).first()
        
        if not card_event or card_event.name != "Card trade": 
            raise HTTPException(status_code=400, detail="Invalid event card")

        max_order = (self._db.query(func.max(Card.discard_order)).filter(Card.game_id == game_id).scalar() or 0)
        card_event.ubication = "DISCARD"
        card_event.player_id = None
        card_event.discard_order = max_order + 1
        card_event.is_visible = True
        self._db.add(card_event)
        
        player_service = PlayerService(self._db)
        player_name = player_service.get_info_player(player_id).name
        target_name = player_service.get_info_player(target_player_id).name
        
        await websocket_manager.notify_card_trade(
            game_id, player_id, player_name, target_player_id, target_name, card_event.name
        )
        
        self._db.commit()
        return {"detail": "Card Trade event played."}    
    def _calculate_vote_results(self, votes: Dict[int, int]) -> dict:
        """
        Helper para contar los votos y encontrar al más votado.
        Maneja empates (devuelve el primero que haya alcanzado ese nro).
        """
        vote_counts = {}
        for target_id in votes.values():
            vote_counts[target_id] = vote_counts.get(target_id, 0) + 1

        if not vote_counts:
            return {"target_id": None, "votes_count": 0}

        sorted_votes = sorted(vote_counts.items(), key=lambda item: item[1], reverse=True)
        
        most_voted_id = sorted_votes[0][0]
        most_votes_count = sorted_votes[0][1]
        
        return {"target_id": most_voted_id, "votes_count": most_votes_count}


    async def start_suspicion_vote(
        self, game_id: int, player_id: int, card_event_id: int
    ):
        """
        FASE 1: Valida y consume la carta "Point your suspicions".
        Limpia los votos y notifica a todos que la votación comenzó.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")

        card_event = self._db.query(Card).filter(
            Card.id == card_event_id, 
            Card.player_id == player_id, 
            Card.ubication == "HAND"
        ).first()

        if not card_event or card_event.name != "Point your suspicions": 
            raise HTTPException(status_code=400, detail="Invalid event card")

        max_order = (
            self._db.query(func.max(Card.discard_order))
            .filter(Card.game_id == game_id)
            .scalar() or 0
        )
        card_event.ubication = "DISCARD"
        card_event.player_id = None
        card_event.discard_order = max_order + 1
        card_event.is_visible = True 
        self._db.add(card_event)
        
        websocket_manager.clear_votes(game_id)
        
        player_service = PlayerService(self._db)
        player_name = player_service.get_info_player(player_id).name
        
        await websocket_manager.notify_point_suspicious_started(
            game_id, player_id, player_name
        )
        
        self._db.commit()
        return {"detail": "Suspicion event started. Waiting for votes."}


    async def receive_suspicion_vote(
        self, game_id: int, player_id: int, target_player_id: int
    ):
        """
        FASE 2: Recibe un voto, lo guarda en memoria y chequea si la votación terminó.
        """
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")

        target_player = (
            self._db.query(Player)
            .filter(Player.id == target_player_id, Player.game_id == game_id)
            .first()
        )
        if not target_player:
            raise HTTPException(status_code=404, detail="Target player not found")

        try:
            websocket_manager.add_vote(game_id, player_id, target_player_id)
        except HTTPException as e:
            raise e 

        current_votes = websocket_manager.get_votes(game_id)
        total_votes = len(current_votes)
        
        total_players_in_game = self._db.query(Player).filter(Player.game_id == game_id).count()

        if total_votes < total_players_in_game:
            return {"detail": "Vote received. Waiting for other players."}

        results = self._calculate_vote_results(current_votes)
        
        websocket_manager.clear_votes(game_id)
        
        if results["target_id"] is None:
             return {"detail": "Vote complete. No target."}

        target_voted_player = self._db.get(Player, results["target_id"])
        
        await websocket_manager.notify_suspicion_result(
            game_id,
            target_voted_player.id,
            target_voted_player.name,
            results["votes_count"]
        )
        
        return {"detail": "Vote complete. Result notified."}


    async def play_dead_card_folly(
        self, game_id: int, player_id: int, card_event_id: int, way: str
    ):
        """
        FASE 1: Valida y consume "Dead Card Folly".
        Solo notifica a todos que la acción comenzó.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")

        #if game.current_turn != player_id:
        #    raise HTTPException(status_code=403, detail="Not your turn")

        card_event = self._db.query(Card).filter(
            Card.id == card_event_id, 
            Card.player_id == player_id, 
            Card.ubication == "HAND"
        ).first()
        
        if not card_event or card_event.name != "Dead card folly": 
            raise HTTPException(status_code=400, detail="Invalid event card")
            
        if way not in ["left", "right"]:
            raise HTTPException(status_code=400, detail="Invalid 'way' parameter. Must be 'left' or 'right'.")

        max_order = (self._db.query(func.max(Card.discard_order)).filter(Card.game_id == game_id).scalar() or 0)
        card_event.ubication = "DISCARD"
        card_event.player_id = None
        card_event.discard_order = max_order + 1
        card_event.is_visible = True
        self._db.add(card_event)

        player_service = PlayerService(self._db)
        player_name = player_service.get_info_player(player_id).name
        
        await websocket_manager.notify_dead_card_folly_started(
            game_id, player_id, player_name, way
        )
        
        self._db.commit()
        return {"detail": "Dead Card Folly event played."}