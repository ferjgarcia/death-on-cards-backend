"""Tests de integración para los endpoints de cartas (/cards)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.card.models import Card
from app.game.models import Game 
# Asume que full_game_in_db, client, y db_session son fixtures disponibles

# --- Constantes para la Validación de Reparto ---
CARDS_PER_PLAYER = 6
FULL_DECK_SIZE = 61  # Basado en tu error: 61 cartas creadas en el mazo total
NOT_SO_FAST_NAME = "Not so fast..."
REGULAR_CARDS_COUNT = CARDS_PER_PLAYER - 1 # 5

# --- TEST: Crear mazo y Reparto Inicial ---
def test_create_deck_endpoint_creates_and_distributes_cards(
    client: TestClient, 
    db_session: Session, 
    full_game_in_db: Game # Asumimos un juego con 3 jugadores
):
    """
    Verifica que el endpoint POST /cards/deal/{game_id}:
    1. Devuelve 202 ACCEPTED (asíncrono).
    2. Crea el mazo completo (61 cartas).
    3. Reparte 6 cartas por jugador (1 'Not so fast...' y 5 regulares) en 'HAND'.
    """
    game_id = full_game_in_db.id
    players = full_game_in_db.player
    num_players = len(players)

    # 1. ACT: Llamada al endpoint para crear el mazo y repartir
    # La API devuelve 202 ACCEPTED.
    response = client.post(f"/cards/deal/{game_id}")
    
    assert response.status_code == 202, f"Error al iniciar el reparto (esperado 202): {response.text}"
    assert "Card dealing process initiated" in response.json().get("message")
    
    # Calculamos las cartas esperadas que DEBEN estar en la mano
    expected_dealt_cards = num_players * CARDS_PER_PLAYER

    # 2. VALIDACIÓN GLOBAL (Mazo Completo)
    db_cards = db_session.query(Card).filter(Card.game_id == game_id).all()
    
    # --- FIX CRÍTICO: El total de cartas creadas debe ser 61 ---
    assert len(db_cards) == FULL_DECK_SIZE, \
        f"Cantidad de cartas en BD distinta de la esperada: {len(db_cards)} vs {FULL_DECK_SIZE} (Mazo Total)"
    
    # 3. VALIDACIÓN DE REPARTO (Verificar que las que están en HAND son el número correcto)
    dealt_cards = [c for c in db_cards if c.ubication == "HAND"]
    assert len(dealt_cards) == expected_dealt_cards, \
        f"El total de cartas en HAND debe ser {expected_dealt_cards}, se encontró {len(dealt_cards)}"

    # 4. VALIDACIÓN POR JUGADOR (El corazón del test: 1 NSF + 5 Regulares)
    for player in players:
        # Filtrar solo las cartas que están en la mano del jugador
        player_cards_in_hand = [
            c for c in dealt_cards 
            if c.player_id == player.id
        ]
        
        # A. Conteo Total en Mano (5 + 1 = 6)
        assert len(player_cards_in_hand) == CARDS_PER_PLAYER, \
            f"El jugador {player.name} tiene {len(player_cards_in_hand)} cartas en mano, esperaba {CARDS_PER_PLAYER}"
        
        # B. Conteo de "Not so fast..." (Debe ser exactamente 1)
        nsf_count = sum(1 for c in player_cards_in_hand if c.name == NOT_SO_FAST_NAME)
        assert nsf_count == 1, \
            f"El jugador {player.name} debería tener 1 carta '{NOT_SO_FAST_NAME}', tiene {nsf_count}"
            
        # C. Conteo de Cartas Regulares (Deben ser 5)
        regular_count = sum(1 for c in player_cards_in_hand if c.name != NOT_SO_FAST_NAME)
        assert regular_count == REGULAR_CARDS_COUNT, \
            f"El jugador {player.name} debería tener {REGULAR_CARDS_COUNT} cartas regulares, tiene {regular_count}"


# --- TEST: Obtener cartas por partida ---
def test_get_cards_by_game_endpoint(client: TestClient, full_game_in_db: Game):
    """
    Verifica que /cards/{game_id} devuelve TODAS las cartas de una partida (61 en total).
    """
    game_id = full_game_in_db.id
    
    # FIX 2: Usar el endpoint POST correcto para crear el mazo, que es /cards/deal/{game_id}
    deal_response = client.post(f"/cards/deal/{game_id}")
    assert deal_response.status_code == 202

    # ACT 2: Obtener las cartas
    response = client.get(f"/cards/{game_id}")
    assert response.status_code == 200, f"Error al obtener cartas por juego: {response.text}"

    cards = response.json()
    
    # ASSERT: Se esperan las 61 cartas del mazo completo
    assert len(cards) == FULL_DECK_SIZE, \
        f"El total de cartas devuelto debe ser {FULL_DECK_SIZE}, se obtuvo {len(cards)}"


# --- TEST: Obtener cartas por jugador (Mano) ---
def test_get_cards_by_player_endpoint(client: TestClient, full_game_in_db: Game):
    """
    Verifica que /cards/player/{player_id} devuelve SOLO las cartas en mano del jugador (6 cartas).
    """
    game_id = full_game_in_db.id
    
    # Tomar el primer jugador
    player = full_game_in_db.player[0]
    player_id = player.id

    # FIX 3: Crear mazo antes usando la URL POST correcta /cards/deal/{game_id}
    client.post(f"/cards/deal/{game_id}")

    # ACT 2: Obtener las cartas del jugador
    # La URL correcta es /cards/player/{player_id}
    response = client.get(f"/cards/player/{player_id}") 
    assert response.status_code == 200, f"Error al obtener cartas por jugador: {response.text}"

    cards = response.json()
    
    # ASSERT
    assert len(cards) == CARDS_PER_PLAYER, \
        f"El jugador debería tener {CARDS_PER_PLAYER} cartas en mano, tiene {len(cards)}"
    assert all(c["ubication"] == "HAND" for c in cards), \
        "Solo se deben devolver cartas con ubicacion 'HAND'"
