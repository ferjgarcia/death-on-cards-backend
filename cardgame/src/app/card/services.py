"""Card Services."""

from app.card.models import Card
from app.card.dtos import CardType
from sqlalchemy.orm import Session
import random
from fastapi import HTTPException
from app.game.models import Game
from app.player.models import Player
from typing import List

#aca hay 61 cartas en total y luego se agrega 1 mas q es la del final del mazo
MASTER_CARD_SPECS = [
    ({"name": "Not so fast...", "type": "INSTANT", "ubication": "DECK"}, 10),
    ({"name": "Harley Quin Wildcard", "type": "DETECTIVE"}, 4),
    ({"name": "Adriane OLiver", "type": "DETECTIVE"}, 3),
    ({"name": "Miss Marple", "type": "DETECTIVE"}, 3),
    ({"name": "Parker Pyne", "type": "DETECTIVE"}, 3),
    ({"name": "Lady Eileen 'Bundle' Brent", "type": "DETECTIVE"}, 3),
    ({"name": "Hercule Poirot", "type": "DETECTIVE"}, 3),
    ({"name": "Tommy Beresford", "type": "DETECTIVE"}, 2),
    ({"name": "Tuppence Beresford", "type": "DETECTIVE"}, 2),
    ({"name": "Mr Satterthwaite", "type": "DETECTIVE"}, 2),
    ({"name": "Blackmailed", "type": "DEVIOUS"}, 1),
    ({"name": "Social Faux Pas", "type": "DEVIOUS"}, 3),
    ({"name": "Delay the murderer's escape!", "type": "EVENT"}, 3),
    ({"name": "Point your suspicions", "type": "EVENT"}, 3),
    ({"name": "Dead card folly", "type": "EVENT"}, 3),
    ({"name": "Another Victim", "type": "EVENT"}, 2),
    ({"name": "Look into the ashes", "type": "EVENT"}, 3),
    ({"name": "Card trade", "type": "EVENT"}, 3),
    ({"name": "And then there was one more...", "type": "EVENT"}, 2),
    ({"name": "Early train to paddington", "type": "EVENT"}, 2),
    ({"name": "Cards off the table", "type": "EVENT"}, 1)
]


class CardService:
    """Handles business logic related to Card entities."""

    def __init__(self, db: Session):
        self._db = db

    def create_deck_and_deal(self, game_id):
        """
        Crea todas las cartas para la partida, las reparte (1 NSF + 5 regulares)
        y almacena el orden del mazo.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        
        num_players = len(game.player)

        # Listas para almacenar y segregar las cartas
        regular_deck_cards: List[Card] = []
        nsf_deck_cards: List[Card] = []
        hand_cards: List[Card] = []

        # 1. Creación y Segregación de Cartas
        for card_spec, count in MASTER_CARD_SPECS:
            
            is_fast_card = card_spec["name"] == "Not so fast..."
            current_count = count
            
            if is_fast_card:
                # 1.1. Asignar 1 'Not so fast...' a la mano de cada jugador (3 total)
                for player in game.player:
                    hand_cards.append(
                        Card(
                            name="Not so fast...",
                            type="INSTANT",
                            ubication="HAND",
                            is_visible=False,
                            player=player,
                            game=game
                        )
                    )
                # 1.2. Calcular cuántas 'Not so fast...' quedan para el mazo central
                remaining_for_deck = count - num_players
                current_count = remaining_for_deck if remaining_for_deck > 0 else 0
                
                # 1.3. Crear las restantes NSF y añadirlas al pool del mazo
                for _ in range(current_count):
                    nsf_deck_cards.append(
                        Card(
                            name=card_spec["name"],
                            type=card_spec["type"],
                            ubication="DECK",
                            is_visible=False,
                            game=game
                        )
                    )
            else:
                # 1.4. Crear todas las cartas regulares y añadirlas al pool regular del mazo
                for _ in range(current_count):
                    regular_deck_cards.append(
                        Card(
                            name=card_spec["name"],
                            type=card_spec["type"],
                            ubication="DECK", # Ubicación inicial
                            is_visible=False,
                            game=game
                        )
                    )

        # 2. Repartir 5 cartas REGULARES a cada jugador
        # Garantizamos que la distribución de 5 cartas NO incluye más NSF.
        random.shuffle(regular_deck_cards)
        
        cards_to_deal_count = num_players * 5
        
        # 2.1. Separar las 5 * N cartas para repartir
        cards_for_hand_update = regular_deck_cards[:cards_to_deal_count]
        remaining_regular_deck_cards = regular_deck_cards[cards_to_deal_count:]
        
        # 2.2. Asignar las 5 cartas regulares a cada jugador
        player_index = 0
        cards_per_player_counter = 0

        for card in cards_for_hand_update:
            # Seleccionar jugador cíclicamente (0, 1, 2, 0, 1, 2, ...)
            player = game.player[player_index % num_players]
            
            card.ubication = "HAND"
            card.is_visible = False
            card.player = player
            
            # Las cartas ya están en la lista original 'regular_deck_cards',
            # pero las agrupamos para la llamada final a add_all.
            hand_cards.append(card)
            
            cards_per_player_counter += 1
            if cards_per_player_counter % 5 == 0:
                player_index += 1
                
        # 3. Reconstruir el mazo final (Regulares restantes + NSF restantes)
        final_deck = remaining_regular_deck_cards + nsf_deck_cards
        random.shuffle(final_deck)
        final_deck.append(
                        Card(
                            name="Murderer escapes!",
                            type="EVENT",
                            ubication="DECK",
                            is_visible=True,
                            game=game
                        ))
        
        # 4. Asignar orden de mazo
        all_new_cards = hand_cards + final_deck
        
        for order, card in enumerate(final_deck):
            # Asignamos el orden a las cartas que quedan en DECK
            card.deck_order = order + 1
            card.ubication = "DECK" # Asegurar que tengan la ubicación final de DECK

        # 5. Guardar en la base de datos (todas las cartas creadas o modificadas)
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

        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn") 
        
        cards_in_hand = (
            self._db.query(Card)
            .filter(Card.player_id == player_id, Card.ubication == "HAND")
            .count()
        )
        if count < 1 or count > (6 - cards_in_hand):
            raise HTTPException(status_code=400, detail="Invalid card quantity")

        deck_cards = (
            self._db.query(Card)
            .filter(Card.ubication == "DECK", Card.game_id == game_id)
            .limit(count)
            .all()
        )

        if len(deck_cards) < count:
            raise HTTPException(status_code=409, detail="Not enough cards in deck")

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
                "ubication": c.ubication,
                "is_visible": c.is_visible,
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
            "new_deck_count": [{"count": new_deck_count}]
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
            raise HTTPException(status_code=403, detail="Player not in this game")

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn") 

        if not cards_id or not isinstance(cards_id, list):
            raise HTTPException(status_code=400, detail="Invalid card ID list")

        hand_cards = (
            self._db.query(Card)
            .filter(Card.player_id == player_id, Card.ubication == "HAND", Card.id.in_(cards_id))
            .all()
        )

        if len(hand_cards) != len(cards_id):
            raise HTTPException(status_code=400, detail="One or more cards not in your hand")

        # 1. Identificar la ID de la última carta en el proceso de descarte.
        last_card_id = cards_id[-1]

        for card in hand_cards:
            card.ubication = "DISCARD"
            card.player_id = None
            
            # 2. La visibilidad depende de si es la última carta descartada
            if card.id == last_card_id:
                card.is_visible = True # Carta superior del descarte (visible)
            else:
                card.is_visible = False # Cartas que van debajo (ocultas)

        self._db.commit()

        discarded_cards = [
            {
                "id": c.id,
                "name": c.name,
                "type": c.type,
                "ubication": c.ubication,
                "is_visible": c.is_visible,
            }
            for c in hand_cards
        ]

        return discarded_cards