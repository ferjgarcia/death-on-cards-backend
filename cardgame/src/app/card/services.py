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
from app.card.constants import VALID_PLAY, MASTER_CARD_SPECS, WILDCARD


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
        
        top_discards_formatted = [{"name": card.name} for card in last_discard_db]
        
        return {
            "last_discard": top_discards_formatted
        }
        
    def get_last_five_discard(self, game_id: int) -> dict:
        
        top_discards_db = (
            self._db.query(Card)
            .filter(Card.game_id == game_id, Card.ubication == "DISCARD")
            .order_by(desc(Card.discard_order))
            .limit(5)
            .all()
        )
        
        top_discards_formatted = [{"name": card.name} for card in top_discards_db]
        
        return {
            "top_discards": top_discards_formatted
        }
        
    def look_into_the_ashes_event(self, game_id: int, player_id: int, card_event_id: int) -> dict:
        """
        Ejecuta el evento 'Look into the Ashes': muestra las 5 cartas superiores 
        del descarte y consume la carta de evento.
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

        # 1. Validar la carta de evento
        card_event = self._db.query(Card).filter(Card.id == card_event_id, Card.game_id == game_id).first()
        
        if not card_event:
            raise HTTPException(status_code=404, detail="Event card not found")
            
        if card_event.name != "Look into the ashes":
            raise HTTPException(status_code=400, detail="The provided card ID is not 'Look into the ashes'")
            
        if card_event.ubication != "HAND":
            raise HTTPException(status_code=400, detail="You can only play event cards from your hand.")
        
        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")
        
        # 2. Obtener el resultado
        top_discards = self.get_last_five_discard(game_id)

        return top_discards
        
    def deal_secret_roles(self, game: Game) -> List[Card]:
        """
        Asigna el rol (Murderer, Accomplice, Innocent) a cada jugador, 
        actualiza su rol en la DB y crea las 3 cartas secretas que recibe cada uno.
        """
        
        num_players = len(game.player)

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
        Crea todas las cartas para la partida, las reparte (1 NSF + 5 cartas adicionales)
        y almacena el orden del mazo.
        """
        game = self._db.query(Game).filter(Game.id == game_id).first()
        
        num_players = len(game.player)

        # Listas para almacenar y segregar las cartas
        deck_pool_cards: List[Card] = []  # Pool de todas las cartas que irán al reparto de 5 o al mazo
        nsf_count = 0 
        
        # 1. Creación y Segregación de Cartas
        for card_spec, count in MASTER_CARD_SPECS:
            
            if card_spec["name"] == "Not so fast...":
                nsf_count = count  # Guardamos el total de NSF
                continue # No creamos las NSF aquí

            # 1.1. Crear todas las cartas no-NSF y añadirlas al pool
            for _ in range(count):
                deck_pool_cards.append(
                    Card(
                        name=card_spec["name"],
                        type=card_spec["type"],
                        ubication="DECK", # Ubicación inicial
                        is_visible=False,
                        game=game
                    )
                )

        # 1.2. Manejo de NSF (Not so fast...)
        
        # 1.2.a. Reparto garantizado: 1 NSF a la mano de cada jugador
        hand_cards: List[Card] = []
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
        
        # 1.2.b. Las NSF restantes se añaden al pool general (para el reparto de 5 y el mazo)
        remaining_nsf = nsf_count - num_players
        for _ in range(remaining_nsf):
             deck_pool_cards.append(
                Card(
                    name="Not so fast...",
                    type="INSTANT",
                    ubication="DECK",
                    is_visible=False,
                    game=game
                )
            )

        # 2. Repartir 5 cartas adicionales (pueden incluir NSF)
        random.shuffle(deck_pool_cards) # Mezclamos todo el pool
        
        cards_to_deal_count = num_players * 5
        
        # 2.1. Separar las 5 * N cartas para repartir
        cards_for_hand_update = deck_pool_cards[:cards_to_deal_count]
        remaining_deck_cards = deck_pool_cards[cards_to_deal_count:]
        
        # 2.2. Asignar las 5 cartas adicionales a cada jugador
        
        for i, card in enumerate(cards_for_hand_update):
            # Seleccionar jugador cíclicamente (0, 1, 2, 0, 1, 2, ...)
            player = game.player[i % num_players]
            
            card.ubication = "HAND"
            card.is_visible = False
            card.player = player
            
            hand_cards.append(card)
                
        # 3. Reconstruir el mazo final con las cartas restantes
        final_deck = remaining_deck_cards
        random.shuffle(final_deck)

        #3.1 extraer las cartas para el draft
        draft_cards = final_deck[:3]
        for card in draft_cards:
            card.ubication = "DRAFT"
        final_deck = final_deck[3:] 
        
        # Agregar la carta final (Murderer escapes!) al final del mazo
        final_deck.append(
                        Card(
                            name="Murderer escapes!",
                            type="EVENT",
                            ubication="DECK",
                            is_visible=True,
                            game=game
                        ))
        
        # 4. Asignar orden de mazo
        all_new_cards = hand_cards + draft_cards + final_deck
        
        for order, card in enumerate(final_deck):
            # Asignamos el orden a las cartas que quedan en DECK
            card.deck_order = order + 1 
            card.ubication = "DECK" # Asegurar la ubicación final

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
            
        if game.status == "FINISHED" or game.status == "CREATED":
            raise HTTPException(status_code=409, detail="Game not active")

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
            .filter(
                Card.ubication == "DECK",
                Card.game_id == game_id,
                Card.name != "Murderer escapes!"
            )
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
                #"ubication": c.ubication,
                #"is_visible": c.is_visible,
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

    # def discard_card(self, game_id: int, player_id: int, cards_id: List[int]):
    #     """
    #     Allows a player to discard one or more cards from their hand.
    #     """
    #     game = self._db.query(Game).filter(Game.id == game_id).first()
    #     if not game:
    #         raise HTTPException(status_code=404, detail="Game not found")

    #     player = (
    #         self._db.query(Player)
    #         .filter(Player.id == player_id, Player.game_id == game_id)
    #         .first()
    #     )
    #     if not player:
    #         raise HTTPException(status_code=403, detail="Player not in this game")

    #     if game.current_turn != player_id:
    #         raise HTTPException(status_code=403, detail="Not your turn") 

    #     if not cards_id or not isinstance(cards_id, list):
    #         raise HTTPException(status_code=400, detail="Invalid card ID list")

    #     hand_cards = (
    #         self._db.query(Card)
    #         .filter(Card.player_id == player_id, Card.ubication == "HAND", Card.id.in_(cards_id))
    #         .all()
    #     )

    #     if len(hand_cards) != len(cards_id):
    #         raise HTTPException(status_code=400, detail="One or more cards not in your hand")
        
    #     discard_cards = (self._db.query(Card)
    #         .filter(
    #             Card.ubication == "DISCARD",
    #             Card.game_id == game_id,
    #             Card.name != "Murderer escapes!"
    #         )
    #         .all()
    #     )
        
    #     for c in discard_cards:
    #         if c.is_visible == True:
    #             c.is_visible = False

    #     last_card_id = cards_id[-1]

    #     for card in hand_cards:
    #         card.ubication = "DISCARD"
    #         card.player_id = None
            
    #         if card.id == last_card_id:
    #             card.is_visible = True 
    #         else:
    #             card.is_visible = False 

    #     self._db.commit()

    #     discarded_cards = [
    #         {
    #             "id": c.id,
    #             "name": c.name,
    #             "type": c.type,
    #             "ubication": c.ubication,
    #             "is_visible": c.is_visible,
    #         }
    #         for c in hand_cards
    #     ]

    #     return discarded_cards
    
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

        # 1. Verificar y obtener las cartas que realmente tiene en la mano.
        hand_cards = (
            self._db.query(Card)
            .filter(Card.player_id == player_id, Card.ubication == "HAND", Card.id.in_(cards_id))
            .order_by(Card.id) # Asegura un orden consistente si es necesario, aunque cards_id ya es ordenado.
            .all()
        )

        if len(hand_cards) != len(cards_id):
            raise HTTPException(status_code=400, detail="One or more cards not in your hand")
        
        # --- Lógica de Descarte Mejorada (Senior Refactor) ---

        # 2. Encontrar el MÁXIMO valor de discard_order actual.
        # Si la pila está vacía, max_order será None, y la nueva orden comenzará en 1.
        max_order = self._db.query(func.max(Card.discard_order)).filter(
            Card.game_id == game_id, 
            Card.ubication == "DISCARD"
        ).scalar()
        
        next_discard_order = (max_order or 0) + 1
        
        # 3. ATOMICIDAD
        self._db.query(Card).filter(
            Card.game_id == game_id, 
            Card.ubication == "DISCARD",
            Card.is_visible == True # Solo actualizar si son visibles para optimizar.
        ).update(
            {Card.is_visible: False}, 
            synchronize_session='fetch'
        )
    
        # 4. Actualizar las nuevas cartas descartadas.
        for card in hand_cards:
            card.ubication = "DISCARD"
            card.player_id = None
            
            # Asignar la orden de descarte y prepararse para la siguiente carta.
            card.discard_order = next_discard_order
            next_discard_order += 1

            # La última carta de la lista es la que queda visible en el tope.
            if card.id == cards_id[-1]:
                card.is_visible = True
            else:
                card.is_visible = False 

        self._db.commit()

        # 5. Retornar el estado actualizado de las cartas.
        discarded_cards = [
            {
                "id": c.id,
                "name": c.name,
                "type": c.type,
                "ubication": c.ubication,
                "is_visible": c.is_visible,
                "discard_order": c.discard_order # Agregado para visibilidad de la nueva columna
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
            raise HTTPException(status_code=403, detail="Player not in this game")

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn") 

        if not cards_id or not isinstance(cards_id, list):
            raise HTTPException(status_code=400, detail="Invalid card ID list")

        selected_cards = (
            self._db.query(Card)
            .filter(Card.player_id == player_id, Card.ubication == "HAND", Card.id.in_(cards_id))
            .all()
        )

        if len(selected_cards) != len(cards_id):
            raise HTTPException(status_code=400, detail="One or more cards not in your hand")

        name_same = next((c.name for c in selected_cards if c.name != "Harley Quin Wildcard"), None)

        if not name_same:
            raise HTTPException(status_code=400, detail="The cards can't be all Harley Quin Wildcard")

        for c in selected_cards:
            if c.name != name_same and c.name != "Harley Quin Wildcard":
                raise HTTPException(
                    status_code=400, 
                    detail="The cards must all have the same name or be Harley Quin Wildcards"
        )
                
        for name_card, count in VALID_PLAY:
            if (name_card["name"] == name_same and count != len(selected_cards)):
                raise HTTPException(status_code=400, detail="Invalid count of cards")

        beresford_brothers_set = [c for c in selected_cards if c.name == "Tuppence Beresford" or c.name == "Tommy Beresford" or c.name == "Harley Quin Wildcard"]
        
        if len(beresford_brothers_set) != 2 and len(selected_cards) == 2:
            raise HTTPException(status_code=400, detail="The Beresford set need Tuppence x2, Tommy x2, both of them or one of them and a Wildcard")

        for c in selected_cards:
            c.ubication = "SET"
            c.is_visible = True

        self._db.commit()
        
        return selected_cards
    
    def steal_set(self, game_id: int, player_id: int, cards_id: List[int], card_event_id: int):
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")
        player = (
            self._db.query(Player)
            .filter(Player.id == player_id, Player.game_id == game_id)
            .first()
        )
        card = self._db.query(Card).filter(Card.id == card_event_id, Card.game_id == game_id).first()
        if not card and card.name != "ANOTHER VICTIM":
            raise HTTPException(status_code=400, detail="This card can't steal a set, use the card: Another Victim")
        
        if not player:
            raise HTTPException(status_code=403, detail="Player not in this game")

        if game.current_turn != player_id:
            raise HTTPException(status_code=403, detail="Not your turn")

        if not cards_id or not isinstance(cards_id, list):
            raise HTTPException(status_code=400, detail="Invalid card ID list")
        
        stolen_cards = self._db.query(Card).filter(Card.id.in_(cards_id)).all()

        if len(stolen_cards) != len(cards_id):
            raise HTTPException(status_code=404, detail="One or more cards not found")

        victim_id = stolen_cards[0].player_id
        
        if not victim_id:
            raise HTTPException(status_code=400, detail="The selected set has no owner")
            
        if victim_id == player_id:
            raise HTTPException(status_code=400, detail="You cannot steal from yourself")

        for card in stolen_cards:
            if card.ubication != "SET":
                raise HTTPException(status_code=400, detail="You can only steal cards that are part of a set")
            if card.player_id != victim_id:
                raise HTTPException(status_code=400, detail="The selected cards do not belong to the same player")
        
        for card in stolen_cards:
            card.player_id = player_id 

        self._db.commit()

        return stolen_cards
