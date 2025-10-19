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
import random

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

def test_get_deck_and_discard_handling(db_session, full_game_in_db):
    """
    Verifica que los servicios devuelvan correctamente el conteo del mazo (DECK)
    y la lista de descarte (DISCARD), validando el estado inicial y el estado posterior 
    al descarte realizado con el método 'discard_card'.
    """
    card_service = CardService(db=db_session)
    game_id = full_game_in_db.id
    
    # Asegurarse de que los mazos estén inicializados y las cartas repartidas
    card_service.create_deck_and_deal(game_id)

    # --- Escenario 1: Estado Inicial (Descarte vacío) ---
    result_initial_deck = card_service.get_deck_count(game_id)
    result_initial_discard = card_service.get_top_discard(game_id)
    
    initial_deck_count = result_initial_deck.get('deck_count', 0)
    initial_discard_list = result_initial_discard.get('top_discards', [])

    # Aserción 1.1: El mazo regular debe contener cartas.
    assert initial_deck_count > 0, "El mazo regular (DECK) no debe estar vacío."
    
    # Aserción 1.2: La pila de descarte DEBE estar vacía al inicio.
    assert len(initial_discard_list) == 0, "La pila de descarte (top_discards) debe estar vacía al inicio."
    
    # --- Escenario 2: Estado con cartas en Descarte ---

    # 1. Encontrar una carta en la mano y obtener su player_id
    card_to_discard = db_session.query(Card).filter(
        Card.game_id == game_id,
        Card.ubication == "HAND"
    ).first()
    
    if card_to_discard and hasattr(card_to_discard, 'player_id') and card_to_discard.player_id:
        original_deck_size = initial_deck_count
        discarded_card_name = card_to_discard.name
        player_id_to_use = card_to_discard.player_id
        
        # --- FIX: Establecer el turno actual del juego ---
        # El test falla porque el servicio verifica que 'game.current_turn' == 'player_id'.
        full_game_in_db.current_turn = player_id_to_use
        db_session.add(full_game_in_db)
        db_session.commit()
        
        # 3. USAR EL SERVICIO REAL PARA DESCARTAR LA CARTA
        card_service.discard_card(game_id, player_id_to_use, [card_to_discard.id])
        
    else:
        pytest.fail("Fallo en setup: No se encontró carta en 'HAND' con player_id para simular descarte con el servicio.")
        
    # 4. Recuperar el estado de los mazos después del descarte
    result_updated_deck = card_service.get_deck_count(game_id)
    result_updated_discard = card_service.get_top_discard(game_id)

    updated_deck_count = result_updated_deck.get('deck_count', 0)
    # ¡AJUSTE CRÍTICO AQUÍ! Cambiar 'top_discards' por 'last_discard' 
    # para que coincida con la respuesta de get_top_discard.
    updated_discard_list = result_updated_discard.get('last_discard', []) 

    # Aserción 2.1: El tamaño del mazo regular (DECK) no debe cambiar.
    assert updated_deck_count == original_deck_size, "El mazo regular no debe cambiar de tamaño."

    # Aserción 2.2: La pila de descarte (DISCARD) debe contener ahora 1 carta.
    assert len(updated_discard_list) == 1, "La pila de descarte debe contener 1 carta."
    
    # Aserción 2.3: Verificamos el contenido de la carta descartada
    assert updated_discard_list[0].get('name') == discarded_card_name, "El nombre de la carta descartada debe coincidir."
        
    # 4. Recuperar el estado de los mazos después del descarte
    result_updated_deck = card_service.get_deck_count(game_id)
    result_updated_discard = card_service.get_top_discard(game_id)
    
    updated_deck_count = result_updated_deck.get('deck_count', 0)
    updated_discard_list = result_updated_discard.get('last_discard', [])
    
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
    
# ------------------------- TESTS NUEVOS --------------------------------

def test_deal_secret_roles_handles_generic_exception_and_rolls_back(db_session):
    """
    Verifica que si ocurre un error inesperado (no HTTPException) durante el reparto,
    se captura, se revierte la transacción y se lanza un HTTPException 500.
    """
    # SETUP: Creamos una partida
    game = setup_game_and_players(db_session, 4)
    service = CardService(db=db_session)
    
    # Mockeamos 'random.sample' para que lance un error genérico (ej. ValueError)
    # Usamos la ruta completa a 'random' tal como se usa en el servicio.
    with patch('app.card.services.random.sample', side_effect=ValueError("Error forzado de prueba")):
        
        # ACTION & ASSERTION 1: Verificar que se lanza un HTTPException
        with pytest.raises(HTTPException) as exc_info:
            service.deal_secret_roles(game)
        
        # Verificar que la excepción capturada es un error 500 y contiene el mensaje original
        assert exc_info.value.status_code == 500
        assert "Error forzado de prueba" in exc_info.value.detail

    # ASSERTION 2: Verificar que no se crearon cartas (rollback exitoso)
    cards_in_db = db_session.scalars(select(Card).filter_by(game_id=game.id, type=CardType.SECRET)).all()
    assert len(cards_in_db) == 0, "No deberían existir cartas secretas en la DB tras un error."


def test_deal_secret_roles_handles_http_exception_and_rolls_back(db_session):
    """
    Verifica que si se lanza una HTTPException dentro de la función,
    esta se propaga correctamente y la transacción se revierte.
    """
    # SETUP
    game = setup_game_and_players(db_session, 5)
    service = CardService(db=db_session)
    
    # Mockeamos 'random.sample' para que lance una HTTPException específica
    error_a_lanzar = HTTPException(status_code=400, detail="No hay suficientes jugadores para elegir")
    with patch('app.card.services.random.sample', side_effect=error_a_lanzar):
        
        # ACTION & ASSERTION 1: Verificar que la HTTPException original es la que se propaga
        with pytest.raises(HTTPException) as exc_info:
            service.deal_secret_roles(game)
        
        # Verificar que la excepción es exactamente la que forzamos
        assert exc_info.value.status_code == 400
        assert exc_info.value.detail == "No hay suficientes jugadores para elegir"

    # ASSERTION 2: Verificar que no se crearon cartas (rollback exitoso)
    cards_in_db = db_session.scalars(select(Card).filter_by(game_id=game.id, type=CardType.SECRET)).all()
    assert len(cards_in_db) == 0, "No deberían existir cartas secretas en la DB tras un error."

def test_discard_card_raises_exception_if_game_not_found(db_session):
    """Verifica que se lanza un error 404 si la partida no existe."""
    service = CardService(db=db_session)
    
    with pytest.raises(HTTPException) as exc_info:
        # Intentamos descartar en una partida inexistente (ID 999)
        service.discard_card(game_id=999, player_id=1, cards_id=[101])
        
    assert exc_info.value.status_code == 404
    assert "Game not found" in exc_info.value.detail

def test_discard_card_raises_exception_if_player_not_in_game(db_session, full_game_in_db):
    """Verifica que se lanza un error 403 si el jugador no pertenece a la partida."""
    game = full_game_in_db
    
    # Creamos un jugador "intruso" que no está en el juego
    intruder = Player(name="Intruder", avatar_id=1, birthday=date.today(), rol="DETECTIVE", is_host=False, game_id=4)
    db_session.add(intruder)
    db_session.commit()
    
    service = CardService(db=db_session)
    
    with pytest.raises(HTTPException) as exc_info:
        # El intruso intenta descartar una carta
        service.discard_card(game_id=game.id, player_id=intruder.id, cards_id=[101])
        
    assert exc_info.value.status_code == 403
    assert "Player not in this game" in exc_info.value.detail

def test_discard_card_raises_exception_if_not_player_turn(db_session, full_game_in_db):
    """Verifica que se lanza un error 403 si no es el turno del jugador."""
    game = full_game_in_db
    player1 = game.player[0]
    player2 = game.player[1]
    
    # Ponemos la partida en juego y es el turno del jugador 1
    game.status = "IN_PROGRESS"
    game.current_turn = player1.id
    db_session.commit()
    
    # Damos una carta al jugador 2 para que intente descartar
    card_for_p2 = Card(name="Test Card", type="EVENT", game=game, player=player2, ubication="HAND", is_visible=False)
    db_session.add(card_for_p2)
    db_session.commit()
    
    service = CardService(db=db_session)
    
    with pytest.raises(HTTPException) as exc_info:
        # El jugador 2 intenta descartar, pero es el turno del jugador 1
        service.discard_card(game_id=game.id, player_id=player2.id, cards_id=[card_for_p2.id])
        
    assert exc_info.value.status_code == 403
    assert "Not your turn" in exc_info.value.detail

@pytest.mark.parametrize("invalid_list", [[], None, "no es una lista"])
def test_discard_card_raises_exception_for_invalid_card_list(db_session, full_game_in_db, invalid_list):
    """Verifica error 400 si la lista de IDs de cartas es inválida (vacía, nula, etc.)."""
    game = full_game_in_db
    host = game.player[0]

    # Preparamos el estado del juego para que el resto de validaciones pasen
    game.status = "IN_PROGRESS"
    game.current_turn = host.id
    db_session.commit()
    
    service = CardService(db=db_session)
    
    with pytest.raises(HTTPException) as exc_info:
        service.discard_card(game_id=game.id, player_id=host.id, cards_id=invalid_list)
        
    assert exc_info.value.status_code == 400
    assert "Invalid card ID list" in exc_info.value.detail

def test_discard_card_raises_exception_if_card_not_in_hand(db_session, full_game_in_db):
    """Verifica error 400 si se intenta descartar una carta que no está en la mano del jugador."""
    game = full_game_in_db
    host = game.player[0]
    
    # Preparamos el estado del juego y repartimos cartas
    game.status = "IN_PROGRESS"
    game.current_turn = host.id
    service = CardService(db=db_session)
    service.create_deck_and_deal(game.id)
    db_session.commit()

    # Obtenemos una carta que SÍ está en la mano del host
    valid_card_in_hand = db_session.query(Card).filter(Card.player_id == host.id, Card.ubication == "HAND").first()
    assert valid_card_in_hand is not None

    # Obtenemos una carta que NO está en la mano del host (está en el mazo)
    card_in_deck = db_session.query(Card).filter(Card.game_id == game.id, Card.ubication == "DECK").first()
    assert card_in_deck is not None
    
    # Escenario 1: Intentar descartar una carta del mazo
    with pytest.raises(HTTPException) as exc_info_deck:
        service.discard_card(game_id=game.id, player_id=host.id, cards_id=[card_in_deck.id])
    assert exc_info_deck.value.status_code == 400
    assert "One or more cards not in your hand" in exc_info_deck.value.detail
    
    # Escenario 2: Intentar descartar una carta válida y una inexistente (ID 999)
    with pytest.raises(HTTPException) as exc_info_mixed:
        service.discard_card(game_id=game.id, player_id=host.id, cards_id=[valid_card_in_hand.id, 999])
    assert exc_info_mixed.value.status_code == 400
    assert "One or more cards not in your hand" in exc_info_mixed.value.detail
    
def test_discard_card_hides_previously_visible_card(db_session, full_game_in_db):
    """
    Verifica que al descartar una nueva carta, la que antes era la cima 
    de la pila de descarte (visible) ahora se oculte (is_visible = False).
    """
    # --- SETUP ---
    game = full_game_in_db
    host = game.player[0]
    player2 = game.player[1]
    
    # 1. Preparamos el juego y repartimos cartas
    game.status = "IN_PROGRESS"
    service = CardService(db=db_session)
    service.create_deck_and_deal(game.id)
    db_session.commit()

    # 2. Simular un descarte previo: Movemos una carta de la mano del player2 al descarte
    # y la marcamos como visible, como si fuera la cima anterior de la pila.
    previous_discarded_card = db_session.query(Card).filter(Card.player_id == player2.id).first()
    assert previous_discarded_card is not None, "Setup fallido: Player2 no tiene cartas."
    
    previous_discarded_card.ubication = "DISCARD"
    previous_discarded_card.is_visible = True
    previous_discarded_card.player_id = None
    db_session.commit()
    
    # Guardamos su ID para verificarla después.
    previous_card_id = previous_discarded_card.id

    # 3. Es el turno del host para que pueda descartar.
    game.current_turn = host.id
    db_session.commit()
    
    # Obtenemos una carta de la mano del host para que la descarte.
    card_to_discard_now = db_session.query(Card).filter(Card.player_id == host.id).first()
    assert card_to_discard_now is not None, "Setup fallido: Host no tiene cartas para descartar."

    # --- ACTION ---
    # El host descarta su carta. El servicio debería encontrar 'previous_discarded_card'
    # y poner su is_visible en False.
    service.discard_card(game_id=game.id, player_id=host.id, cards_id=[card_to_discard_now.id])
    
    # --- ASSERT ---
    # 1. Recuperamos la carta original de la base de datos para verificar su estado final.
    db_session.refresh(previous_discarded_card)
    
    # 2. La aserción clave: Verificamos que el bucle funcionó y la carta ya no es visible.
    assert previous_discarded_card.is_visible == False, \
        "La carta que estaba previamente en la cima del descarte no se ocultó."
        
    # 3. Verificación adicional: la nueva carta descartada es ahora la visible.
    db_session.refresh(card_to_discard_now)
    assert card_to_discard_now.is_visible == True, \
        "La nueva carta descartada debería ser ahora la visible."
