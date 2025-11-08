"""Card Services."""

from app.card.models import Card
from app.card.dtos import CardType
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
import random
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


class CardService:
    """Handles business logic related to Card entities."""

    def __init__(self, db: Session):
        self._db = db

    def get_deck_count(self, game_id: int) -> dict:
        """
        Retrieves the count of cards in the main DECK
        """

        # 1. Get Deck Count (Ubication = DECK)
        deck_count = (
            self._db.query(Card)
            .filter(Card.game_id == game_id, Card.ubication == "DECK")
            .count()
        )

        return {
            "deck_count": deck_count,
        }

    def get_top_discard(self, game_id: int) -> dict:

        last_discard_db = (
            self._db.query(Card)
            .filter(Card.game_id == game_id, Card.ubication == "DISCARD")
            .order_by(desc(Card.discard_order))
            .limit(5)
            .all()
        )

        top_discards_formatted = [
            {"name": card.name} for card in last_discard_db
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
            {"name": card.name} for card in top_discards_db
        ]

        return {"top_discards": top_discards_formatted}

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

        card_event = (
            self._db.query(Card)
            .filter(Card.id == card_event_id, Card.game_id == game_id)
            .first()
        )

        if not card_event:
            raise HTTPException(status_code=404, detail="Event card not found")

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

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")

        top_discards = self.get_last_five_discard(game_id)

        return top_discards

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

                # for spec in card_specs_to_assign:
                #     all_secret_cards.append(
                #         Card(
                #             name=spec["name"],
                #             type=spec["type"],
                #             ubication="SECRET",
                #             is_visible=False,
                #             player=player,
                #             game=game,
                #         )
                #     )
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
                # "ubication": c.ubication,
                # "is_visible": c.is_visible,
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
            # harleys = [c for c in cards if c.name == "Harley Quin Wildcard"]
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

        for c in selected_cards:
            c.ubication = "SET"
            c.is_visible = True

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

    def reindex_player_secret_hand(self, player_id: int):
        """
        Reajusta los valores de 'hand_secret_order' (0, 1, 2...), correcta indecion
        """
        # 1. Obtener las cartas secretas restantes, ordenadas por su posición actual
        remaining_secret_cards = self._db.query(Card).filter(
            Card.player_id == player_id,
            Card.ubication == "SECRET"
        ).order_by(Card.hand_secret_order).all()

        # 2. Reasignar el hand_secret_order de forma secuencial
        for new_index, card in enumerate(remaining_secret_cards):
            if card.hand_secret_order != new_index:
                card.hand_secret_order = new_index
                self._db.add(card)
        
        # 3. Guardar los cambios
        self._db.commit()


    def reveal_secret_card(self, game_id: int, revealer_player_id: int, target_player_id: int, card_index: int) -> Optional[Card]:
        """
        Busca una carta por su posición (hand_secret_order) de un jugador objetivo,
        la revela, y re-indexa la mano de cartas secretas restantes.
        """
        
        # 1. Verificar que el juego existe
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        # 2. Verificar que el jugador que revela existe y pertenece al juego
        revealer = (
            self._db.query(Player)
            .filter(Player.id == revealer_player_id, Player.game_id == game_id)
            .first()
        )
        if not revealer:
            raise HTTPException(
                 status_code=403, detail="Revealer player not in this game"
            )
        
        # 3. Verificar que el jugador objetivo existe y pertenece al juego
        target_player = (
            self._db.query(Player)
            .filter(Player.id == target_player_id, Player.game_id == game_id)
            .first()
        )
        if not target_player:
            raise HTTPException(
                status_code=404, detail="Target player not found in this game"
            )
        
        # 4. Encontrar la carta usando el hand_secret_order del jugador objetivo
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

        # 5. Actualizar el estado de la carta
        card_to_reveal.is_visible = True

        self._db.add(card_to_reveal)
        self._db.commit()

        # 6. NO re-indexar - mantener los índices originales para que transfer funcione
        # self.reindex_player_secret_hand(target_player_id)
        
        return card_to_reveal
    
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
        
        Argumentos:
            game_id: ID del juego
            player_id: ID del jugador que juega el set de Parker Pyne
            target_player_id: ID del jugador cuya carta se va a ocultar
            card_index: Índice de la carta revelada que se va a ocultar (0-2)
            
        Returns:
            Card: La carta ocultada
        """
        
        # 1. Verificar que el juego existe
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        
        # 2. Verificar que el jugador que juega el set pertenece al juego
        player = self._db.query(Player).filter(
            Player.id == player_id,
            Player.game_id == game_id
        ).first()
        if not player:
            raise HTTPException(status_code=404, detail="Player not in this game")
        
        # 3. Verificar que el jugador objetivo existe y pertenece al juego
        target_player = (
            self._db.query(Player)
            .filter(Player.id == target_player_id, Player.game_id == game_id)
            .first()
        )
        if not target_player:
            raise HTTPException(
                status_code=404, detail="Target player not found in this game"
            )
        
        # 4. Encontrar la carta usando el hand_secret_order del jugador objetivo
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
        
        # 5. Verificar que la carta está revelada (is_visible=True)
        if not card_to_hide.is_visible:
            raise HTTPException(
                status_code=400,
                detail="Card must be revealed to hide it"
            )

        # 6. Actualizar el estado de la carta (ocultar de nuevo)
        card_to_hide.is_visible = False
        
        self._db.add(card_to_hide)
        self._db.commit()
        
        return card_to_hide
    
    def transfer_revealed_secret(
        self, 
        game_id: int, 
        player_id: int,  # Este ID es del jugador qe juega el evento 
        card_event_id: int,
        source_player_id: int, 
        revealed_card_index: int,
        target_player_id: int
    ) -> Card:
        """
        Transfiere una carta secreta REVELADA de un jugador a los secretos de otro jugador.
        Evento: 'And Then There Was One More'.
        Entiendo que es el de robar secreto. 
        
        Argumentos:
            game_id: ID del juego
            player_id: ID del jugador que juega el evento
            card_event_id: ID de la carta de evento
            source_player_id: ID del jugador de quien se toma la carta revelada
            revealed_card_index: Índice de la carta revelada
            target_player_id: ID del jugador que recibirá la carta
            
        Returns:
            Card: La carta transferida
        """
        
        # 1. Verificar que el juego existe
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        
        # 2. Verificar que el jugador que juega el evento pertenece al juego
        player = self._db.query(Player).filter(
            Player.id == player_id,
            Player.game_id == game_id
        ).first()
        if not player:
            raise HTTPException(status_code=404, detail="Player not in this game")
        
        # 3. Verificar que la carta de evento existe y pertenece al jugador
        event_card = self._db.query(Card).filter(
            Card.id == card_event_id,
            Card.player_id == player_id,
            Card.type == CardType.EVENT
        ).first()
        if not event_card:
            raise HTTPException(status_code=404, detail="Event card not found")
        
        # 4. Verificar que el jugador origen existe
        source_player = self._db.query(Player).filter(
            Player.id == source_player_id,
            Player.game_id == game_id
        ).first()
        if not source_player:
            raise HTTPException(status_code=404, detail="Source player not found")
        
        # 5. Verificar que el jugador destino existe
        target_player = self._db.query(Player).filter(
            Player.id == target_player_id,
            Player.game_id == game_id
        ).first()
        if not target_player:
            raise HTTPException(status_code=404, detail="Target player not found")
        
        # 6. Obtener todas las cartas secretas del jugador origen (reveladas y no reveladas)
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
        
        # 7. Validar que el índice es válido
        if revealed_card_index < 0 or revealed_card_index >= len(source_secret_cards):
            raise HTTPException(
                status_code=400,
                detail=f"Invalid card index {revealed_card_index}. Player has {len(source_secret_cards)} secret cards"
            )
        
        # 8. Obtener la carta a transferir
        card_to_transfer = source_secret_cards[revealed_card_index]
        
        # 9. Validar que la carta está revelada
        if not card_to_transfer.is_visible:
            raise HTTPException(
                status_code=400,
                detail="Card must be revealed to transfer it"
            )
        
        # 10. Obtener las cartas secretas actuales del jugador destino
        target_secret_cards = (
            self._db.query(Card)
            .filter(
                Card.player_id == target_player_id,
                Card.ubication == "SECRET"
            )
            .all()
        )
        
        # 11. Asignar nuevo orden para la carta transferida. El orden nuevo es al final. 
        new_order = len(target_secret_cards)
        
        # 12. Transferir la carta: cambiar player_id y resetear estado
        card_to_transfer.player_id = target_player_id
        card_to_transfer.is_visible = False  # Vuelve a estar boca abajo
        card_to_transfer.hand_secret_order = new_order
        
        self._db.add(card_to_transfer)
        self._db.commit()
        
        # 13. Reindexar las cartas del jugador origen
        self.reindex_player_secret_hand(source_player_id)
        
        # 14. Descartar la carta de evento
        event_card.ubication = "DISCARD"
        event_card.player_id = None
        self._db.add(event_card)
        self._db.commit()
        
        return card_to_transfer
    
    # Puede llegar a servir para mostrar la mano secreta del jugador
    # def get_secret_hand(self, player_id: int) -> List[Card]:
    #     """
    #     Obtiene la mano secreta de un jugador, ordenada por hand_secret_order.
    #     """
    #     return self.db.query(Card).filter(
    #         Card.player_id == player_id,
    #         Card.ubication == "SECRET"
    #     ).order_by(Card.hand_secret_order).all()
    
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

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")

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