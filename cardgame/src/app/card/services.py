# # backend/cardgame/src/app/card

# """Card Services."""

# from app.card.models import Card
# from app.card.dtos import CardType
# import random



# MASTER_CARD_SPECS = [
#     ({"name": "Not so fast...", "type": "INSTANT", "ubication": "HAND"}, 10),
#     ({"name": "Harley Quin Wildcard", "type": "DETECTIVE"}, 4),
#     ({"name": "Adriane OLiver", "type": "DETECTIVE"}, 3),
#     ({"name": "Miss Marple", "type": "DETECTIVE"}, 3),
#     ({"name": "Parker Pyne", "type": "DETECTIVE"}, 3),
#     ({"name": "Lady Eileen 'Bundle' Brent", "type": "DETECTIVE"}, 3),
#     ({"name": "Hercule Poirot", "type": "DETECTIVE"}, 3),
#     ({"name": "Tommy Beresford", "type": "DETECTIVE"}, 2),
#     ({"name": "Tuppence Beresford", "type": "DETECTIVE"}, 2),
#     ({"name": "Mr Satterthwaite", "type": "DETECTIVE"}, 2),
#     ({"name": "Blackmailed", "type": "DEVIOUS", "ubication": "DECK"}, 1),
#     ({"name": "Social Faux Pas", "type": "DEVIOUS", "ubication": "DECK"}, 3),
#     ({"name": "Delay the murderer's espace!", "type": "EVENT", "ubication": "DECK"}, 3),
#     ({"name": "Point your suspicions", "type": "EVENT", "ubication": "DECK"}, 3),
#     ({"name": "Dead card folly", "type": "EVENT", "ubication": "DECK"}, 3),
#     ({"name": "Another Victim", "type": "EVENT"}, 2),
#     ({"name": "Look into the ashes", "type": "EVENT", "ubication": "DECK"}, 3),
#     ({"name": "Card trade", "type": "EVENT", "ubication": "DECK"}, 3),
#     ({"name": "And then there was one more...", "type": "EVENT", "ubication": "DECK"}, 2),
#     ({"name": "Early train to paddington", "type": "EVENT", "ubication": "DECK"}, 2),
#     ({"name": "Cards off the table", "type": "EVENT", "ubication": "DECK"}, 1)
# ]
    
# class CardService:
#     """Handles business logic related to Card entities."""
#     def __init__(self, db):
#         self._db = db
    
#     def create_deck(self, game):
#         num_players = len(game.players)
#         new_cards = []
#         for card, count in MASTER_CARD_SPECS:
#             if card["name"] == "Not so fast...":
#                 count = count - num_players
#             for _ in range(count):
#                 new_cards.append(
#                     Card(
#                         name=card["name"],
#                         type=card["type"],
#                         ubication=card.get("ubication", "DECK"),
#                         is_visible=card.get("is_visible", False),
#                         game=game
#                     )
#                 )

#         for i in range(num_players - 1):
#             new_cards.append(
#                 Card(
#                     name="Not so fast...",
#                     type="INSTANT",
#                     ubication="HAND", # Se dan directamente a la mano de un jugador (luego las asignaremos)
#                     is_visible=True,
#                     player=game.players[i],
#                     game=game
#                 )
#                 player.car
#             )
            
            
            
        
    
    
# from sqlalchemy.orm import Session
# from app.game.models import Game
# from app.card.models import Card

# # Definición de Tipos de Cartas y Nombres
# # Estos roles deben coincidir con los que usarás al asignar jugadores
# ROLE_CARDS = {
#     "MURDERER": 1, 
#     "ACCOMPLICE": 1, # Se incluirá solo si hay suficientes jugadores
#     "DETECTIVE": 0, # Se calculará el resto
# }

# # Cartas especiales que se distribuyen por jugador
# SPECIAL_CARD_NAME = "Not So Fast..."
# SPECIAL_CARD_TYPE = "INSTANT"
# SPECIAL_CARD_DESCRIPTION = "Cancela la acción del último jugador."

# def initialize_game_cards(db: Session, game: Game):
#     """
#     Crea y distribuye las cartas iniciales (Roles y Cartas Especiales) para una partida.

#     Args:
#         db: La sesión de base de datos.
#         game: El objeto Game para el cual se están inicializando las cartas.
#     """
    
#     new_cards = []
    
#     # 2.1. Crear y agregar las cartas de ROL al deck
#     for role_type, count in roles_to_create.items():
#         for i in range(count):
#             new_cards.append(
#                 Card(
#                     name=f"{role_type} Card",
#                     type="ROLE",
#                     description=f"This player is the {role_type.lower()}.",
#                     ubication="DECK", # Se barajan y asignan después
#                     is_visible=False,
#                     game=game
#                 )
#             )

#     # 2.2. Crear y agregar las cartas "Not So Fast" (una por cada jugador)
#     for _ in range(num_players):
#         new_cards.append(
#             Card(
#                 name=SPECIAL_CARD_NAME,
#                 type=SPECIAL_CARD_TYPE,
#                 description=SPECIAL_CARD_DESCRIPTION,
#                 ubication="HAND", # Se dan directamente a la mano de un jugador (luego las asignaremos)
#                 is_visible=True,
#                 game=game
#             )
#         )
        
#     # 3. Guardar todas las cartas en la base de datos
#     db.add_all(new_cards)
    
#     return new_cards




###################################################################################

# backend/cardgame/src/app/card/services.py

"""Card Services."""

from app.card.models import Card
from app.card.dtos import CardType
from sqlalchemy.orm import Session
import random
from fastapi import HTTPException
from app.game.models import Game
from app.player.models import Player


MASTER_CARD_SPECS = [
    ({"name": "Not so fast...", "type": "INSTANT", "ubication": "HAND"}, 10),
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

    def create_deck(self, game):
        """
        Crea todas las cartas para la partida y las asigna según las reglas del juego.
        No se reparten secretos todavía (solo cartas normales).
        """
        num_players = len(game.player)

        new_cards = []

        # Crear todas las cartas del mazo base
        for card_spec, count in MASTER_CARD_SPECS:
            if card_spec["name"] == "Not so fast...":
                # Se deben repartir una por jugador (máx 6)
                remaining = 10 - num_players
                count = remaining if remaining > 0 else 0

            for _ in range(count):
                new_cards.append(
                    Card(
                        name=card_spec["name"],
                        type=card_spec["type"],
                        ubication=card_spec.get("ubication", "DECK"),
                        is_visible=card_spec.get("is_visible", False),
                        game=game
                    )
                )

        # Repartir una "Not so fast..." a cada jugador
        for i, player in enumerate(game.player[:num_players]):
            new_cards.append(
                Card(
                    name="Not so fast...",
                    type="INSTANT",
                    ubication="HAND",
                    is_visible=True, #PARA MI (TOMI) ESTO DEBE IR EN FALSE 
                    player=player,
                    game=game
                )
            )

        # Mezclar el mazo
        random.shuffle(new_cards)
        
        # Repartir 5 cartas a cada jugador desde el mazo
        
        deck_cards = [c for c in new_cards if c.ubication == "DECK"]
        deck_index = 0
        
        for player in game.player:
            for _ in range(5):
                if deck_index >= len(deck_cards):
                    break  # Evitar overflow si hay pocas cartas
                card = deck_cards[deck_index]
                card.ubication = "HAND"
                card.is_visible = True
                card.player = player
                deck_index += 1

        # Guardar en la base de datos
        self._db.add_all(new_cards)
        self._db.commit()

        return new_cards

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

        #Esto por el momento lo dejo asi hasta que tenga bien lo de los turnos
        #if getattr(game, "turn_player_id", None) not in (None, player_id):
        #    raise HTTPException(status_code=403, detail="Not your turn") 
        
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
