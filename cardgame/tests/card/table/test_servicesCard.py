import pytest
from datetime import date
from app.models.db import Base
from app.card.models import Card
from app.card.services import CardService
from app.game.models import Game
from app.player.models import Player
from conftest import db_session, full_game_in_db
from unittest.mock import patch
from app.player.dtos import Rol
from sqlalchemy import select
from fastapi import HTTPException
from app.card.dtos import CardType

def test_create_deck_creates_cards_and_assigns_to_players(db_session, full_game_in_db):
    """Verifica que se crean cartas, se asignan correctamente y pertenecen a la partida."""
    card_service = CardService(db=db_session)
    cards = card_service.create_deck_and_deal(full_game_in_db.id)

    # --- Validaciones generales ---
    assert len(cards) > 0, "No se crearon cartas"
    assert all(c.game_id == full_game_in_db.id for c in cards), "Hay cartas sin partida asociada"

    # --- Validar reparto a jugadores ---
    for player in full_game_in_db.player:  # ← corregido: player, no players
        hand_cards = [c for c in cards if c.player_id == player.id and c.ubication == "HAND"]
        assert len(hand_cards) == 6, f"El jugador {player.name} no tiene 6 cartas (5 + 1 'Not so fast...')"
        assert any(c.name == "Not so fast..." for c in hand_cards), f"{player.name} no tiene su carta 'Not so fast...'"

    # --- Validar que las cartas restantes quedan en el mazo ---
    deck_cards = [c for c in cards if c.ubication == "DECK"]
    assert len(deck_cards) > 0, "El mazo no tiene cartas restantes"

def test_get_deck_and_discard_handling(db_session, full_game_in_db: Game):
    """
    Verifica que el servicio devuelva correctamente el mazo (DECK) y el descarte (DISCARD),
    validando el estado inicial (DISCARD vacío) y un estado posterior con descarte.
    """
    card_service = CardService(db=db_session)
    game_id = full_game_in_db.id
    
    # Necesitamos ejecutar la creación y reparto para inicializar los mazos
    card_service.create_deck_and_deal(game_id)

    # --- Escenario 1: Estado Inicial (Descarte vacío) ---
    result_initial = card_service.get_deck_and_discard_piles(game_id)
    
    # CORREGIDO: Usar las claves que devuelve el servicio: 'deck_count' y 'top_discards'
    initial_deck_count = result_initial.get('deck_count', 0)
    initial_discard_list = result_initial.get('top_discards', [])

    # Aserción 1.1: El mazo regular debe contener cartas.
    assert initial_deck_count > 0, "El mazo regular (DECK) no debe estar vacío."
    
    # Aserción 1.2: La pila de descarte DEBE estar vacía.
    assert len(initial_discard_list) == 0, "La pila de descarte (top_discards) debe estar vacía al inicio."
    
    # --- Escenario 2: Estado con cartas en Descarte ---

    # Simular el descarte: Mover una carta de 'HAND' a 'DISCARD' en la DB
    card_to_discard = db_session.query(Card).filter(
        Card.game_id == game_id, 
        Card.ubication == "HAND"
    ).first()

    if card_to_discard:
        # Usamos el conteo inicial correcto
        original_deck_size = initial_deck_count 
        
        # Guardamos el nombre para verificar la carta descartada
        discarded_card_name = card_to_discard.name
        
        card_to_discard.ubication = "DISCARD"
        db_session.add(card_to_discard)
        db_session.commit()
    else:
        pytest.fail("Fallo en setup: No se encontró carta en 'HAND' para simular descarte.")

    # 2.3 Recuperar los mazos de nuevo
    result_discarded = card_service.get_deck_and_discard_piles(game_id)
    
    updated_deck_count = result_discarded.get('deck_count', 0)
    updated_discard_list = result_discarded.get('top_discards', [])
    
    # Aserción 2.1: El tamaño del mazo regular (DECK) no debe cambiar.
    assert updated_deck_count == original_deck_size, "El mazo regular no debe cambiar de tamaño."
    
    # Aserción 2.2: La pila de descarte (DISCARD) debe contener ahora 1 carta.
    assert len(updated_discard_list) == 1, "La pila de descarte debe contener 1 carta."
    # Aserción 2.3: Verificamos el contenido de la carta descartada
    assert updated_discard_list[0].get('name') == discarded_card_name, "El nombre de la carta descartada debe coincidir."


def test_decks_are_independent_between_games(db_session):
    """Verifica que cada partida tiene su propio mazo y no se comparten cartas."""
    from datetime import date

    game1 = Game(name="Game 1", is_public=True, status="CREATED", max_players=3)
    game1.player = [
        Player(name=f"P1-{i}", avatar_id=1, birthday=date.today(), rol="DETECTIVE", is_host=(i == 0))
        for i in range(3)
    ]
    db_session.add(game1)

    game2 = Game(name="Game 2", is_public=True, status="CREATED", max_players=3)
    game2.player = [
        Player(name=f"P2-{i}", avatar_id=2, birthday=date.today(), rol="DETECTIVE", is_host=(i == 0))
        for i in range(3)
    ]
    db_session.add(game2)

    db_session.commit()

    service = CardService(db=db_session)
    cards_game1 = service.create_deck_and_deal(game1.id)
    cards_game2 = service.create_deck_and_deal(game2.id)

    ids_game1 = {c.id for c in cards_game1}
    ids_game2 = {c.id for c in cards_game2}

    # --- Ninguna carta debe repetirse ---
    assert ids_game1.isdisjoint(ids_game2), "Se detectaron cartas compartidas entre partidas"

    # --- Todas las cartas pertenecen a su partida ---
    assert all(c.game_id == game1.id for c in cards_game1)
    assert all(c.game_id == game2.id for c in cards_game2)


def test_create_deck_break_line(db_session, full_game_in_db):
    game = full_game_in_db
    service = CardService(db_session)

    # Mockeamos MASTER_CARD_SPECS para generar pocas cartas DECK
    fake_specs = [
        ({"name": "Fake Card", "type": "EVENT", "ubication": "DECK"}, 2)  # < 5 * num_players
    ]

    with patch("app.card.services.MASTER_CARD_SPECS", fake_specs):
        new_cards = service.create_deck_and_deal(game.id)

    # Verificamos que el método se ejecutó y se devolvieron cartas
    assert new_cards

# --- TESTS DE ASIGNACIÓN DE ROLES Y CARTAS SECRETAS ---

def setup_game_and_players(db_session, num_players: int):
    """Función de ayuda para crear una partida y jugadores para el testeo de roles."""
    game = Game(
        name=f"Role Test Game {num_players}",
        is_public=True,
        status="IN PROGRESS",
        max_players=num_players
    )
    game.player = [
        Player(
            name=f"P{i}", 
            avatar_id=i, 
            birthday=date.today(), 
            # Rol inicial. El servicio lo sobrescribirá.
            rol=Rol.DETECTIVE if num_players >= 3 else None, 
            is_host=(i == 1)
        ) 
        for i in range(1, num_players + 1)
    ]
    db_session.add(game)
    db_session.commit()
    db_session.refresh(game)
    return game

def check_role_assignment(db_session, game_id, num_players, expected_accomplice: bool):
    """
    Verifica el estado de la DB (roles de jugadores y cartas) después de la asignación.
    """
    # 1. Obtener jugadores de la DB para verificar los roles asignados
    players = db_session.scalars(select(Player).filter(Player.game_id == game_id)).all()
    
    # 2. Verificar Conteo de Roles
    murderers = [p for p in players if p.rol == Rol.MURDERER]
    accomplices = [p for p in players if p.rol == Rol.ACCOMPLICE]
    detectives = [p for p in players if p.rol == Rol.DETECTIVE]
    
    # Afirmar conteos
    assert len(murderers) == 1, "Debe haber exactamente un Asesino."
    assert len(accomplices) == (1 if expected_accomplice else 0), f"Debe haber {1 if expected_accomplice else 0} Cómplice(s)."
    assert len(detectives) == num_players - len(murderers) - len(accomplices), "El resto deben ser Detectives."
    
    # Afirmar exclusividad mutua
    if expected_accomplice:
        assert murderers[0].id != accomplices[0].id, "El Asesino y el Cómplice deben ser jugadores distintos."
    
    # 3. Verificar Conteo y Contenido de Cartas Secretas
    cards = db_session.scalars(select(Card).filter(Card.game_id == game_id, Card.type == CardType.SECRET)).all()
    
    assert len(cards) == num_players * 3, f"Debe haber {num_players * 3} cartas secretas en total."
    
    for player in players:
        player_cards = [c for c in cards if c.player_id == player.id]
        assert len(player_cards) == 3, f"El jugador {player.name} debe tener 3 cartas secretas."
        
        murderer_card = sum(1 for c in player_cards if c.name == "YOU'RE THE MURDERER!!")
        accomplice_card = sum(1 for c in player_cards if c.name == "YOU'RE THE ACCOMPLICE!")
        filler_card = sum(1 for c in player_cards if c.name == "S")
        
        # Verificar la composición de la mano secreta según el rol asignado
        if player.rol == Rol.MURDERER:
            assert murderer_card == 1 and accomplice_card == 0 and filler_card == 2, f"Asesino {player.name} tiene set incorrecto."
        elif player.rol == Rol.ACCOMPLICE:
            assert murderer_card == 0 and accomplice_card == 1 and filler_card == 2, f"Cómplice {player.name} tiene set incorrecto."
        else: # Detective
            assert murderer_card == 0 and accomplice_card == 0 and filler_card == 3, f"Detective {player.name} tiene set incorrecto."
        
        # Todas las cartas secretas deben estar ocultas
        for card in player_cards:
            assert card.type == CardType.SECRET
            assert card.is_visible == False

@pytest.mark.parametrize("num_players, expected_accomplice", [
    (3, False), # 1 Murderer, 2 Detectives
    (5, True),  # 1 Murderer, 1 Accomplice, 3 Detectives
    (6, True),  # 1 Murderer, 1 Accomplice, 4 Detectives
])
def test_deal_secret_roles_assigns_and_persists_correctly(db_session, num_players, expected_accomplice):
    """
    Verifica la correcta asignación y persistencia de roles y cartas secretas 
    para juegos de 3 (sin cómplice) y 5+ (con cómplice) jugadores.
    """
    
    # SETUP: Crea la partida y jugadores
    game = setup_game_and_players(db_session, num_players)
    service = CardService(db=db_session)
    
    # ACTION: Reparte roles y cartas secretas
    secret_cards = service.deal_secret_roles(game)
    
    # ASSERTIONS:
    assert len(secret_cards) == num_players * 3
    
    # Usa la función auxiliar para verificar el estado de la DB
    check_role_assignment(db_session, game.id, num_players, expected_accomplice)

