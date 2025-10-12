"""Card Services."""

from app.card.models import Card
from app.card.dtos import CardType
from sqlalchemy.orm import Session
import random
from fastapi import HTTPException
from app.game.models import Game
from app.player.models import Player
from typing import List, Optional
from app.player.dtos import Rol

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
        
    def deal_secret_roles(self, game: Game) -> List[Card]:
        """
        Asigna el rol (Murderer, Accomplice, Innocent) a cada jugador, 
        actualiza su rol en la DB y crea las 3 cartas secretas que recibe cada uno.
        """
        
        num_players = len(game.player)
        if num_players < 3:
             raise HTTPException(status_code=400, detail="Se requieren al menos 3 jugadores para repartir roles.")

        try:
            # 1. Definiciones de Especificaciones de Cartas Secretas (Specs)
            
            NORMAL_SECRET_CARD = {"name": "S", "type": CardType.SECRET}
            MURDERER_CARD = {"name": "YOU'RE THE MURDERER!!", "type": CardType.SECRET}
            ACCOMPLICE_CARD = {"name": "YOU'RE THE ACCOMPLICE!", "type": CardType.SECRET}
            
            # 2. Obtener IDs y seleccionar roles aleatoriamente
            player_ids = [p.id for p in game.player]
            
            # Elegir al Asesino de forma aleatoria
            murderer_id = random.sample(player_ids, 1)[0]
            
            accomplice_id: Optional[int] = None
            
            # 3. Elegir al Cómplice (si num_players >= 5)
            if num_players >= 5:
                remaining_ids = [pid for pid in player_ids if pid != murderer_id]
                if remaining_ids:
                    accomplice_id = random.sample(remaining_ids, 1)[0]
                
            all_secret_cards: List[Card] = []
            
            # 4. Asignar ROL, crear 3 Cartas Secretas, y marcar para persistencia
            for player in game.player:
                player_id = player.id
                card_specs_to_assign: List[dict] = []
                
                # ASIGNACIÓN DE ROL Y DEFINICIÓN DE CARTAS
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
                
                # Marcar al jugador para que su cambio de rol sea guardado en el commit
                self._db.add(player)
                
                for _ in range(filler_count):
                    card_specs_to_assign.append(NORMAL_SECRET_CARD)
                    
                # 5. Crear los objetos Card
                for spec in card_specs_to_assign:
                    all_secret_cards.append(
                        Card(
                            name=spec["name"],
                            type=spec["type"],
                            ubication="SECRET",
                            is_visible=False,
                            player=player, 
                            game=game
                        )
                    )

            # 6. Persistir todos los cambios: roles de jugadores y cartas secretas
            self._db.add_all(all_secret_cards)
            self._db.commit()
            return all_secret_cards
        
        except HTTPException:
            self._db.rollback()
            raise
        except Exception as e:
            self._db.rollback()
            raise HTTPException(status_code=500, detail=f"Error al repartir roles y cartas secretas: {str(e)}")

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
