"""Tests de integración para los endpoints de cartas (/cards)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.card.models import Card
from app.game.models import Game 

CARDS_PER_PLAYER = 6


# # --- TEST: Obtener cartas por partida ---
# def test_get_cards_by_game_endpoint(client: TestClient, full_game_in_db: Game):
#     """
#     Verifica que /cards/{game_id} devuelve TODAS las cartas de una partida (62 en total).
#     """
#     game_id = full_game_in_db.id
    
#     # FIX 2: Usar el endpoint POST correcto para crear el mazo, que es /cards/deal/{game_id}
#     deal_response = client.post(f"/cards/deal/{game_id}")
#     assert deal_response.status_code == 202

#     # ACT 2: Obtener las cartas
#     response = client.get(f"/cards/{game_id}")
#     assert response.status_code == 200, f"Error al obtener cartas por juego: {response.text}"

#     cards = response.json()
    
#     # ASSERT: Se esperan las 62 cartas del mazo completo
#     assert len(cards) == FULL_DECK_SIZE, \
#         f"El total de cartas devuelto debe ser {FULL_DECK_SIZE}, se obtuvo {len(cards)}"


# --- TEST: Obtener cartas por jugador (Mano) ---
def test_get_cards_by_player_endpoint(client: TestClient, full_game_in_db: Game):
    """
    Verifica que /cards/player/{player_id} devuelve SOLO las cartas en mano del jugador (6 cartas).
    """
    game_id = full_game_in_db.id
    
    host = None
    for player in full_game_in_db.player:
        if player.is_host:
            host = player
            break
    assert host is not None, "No se encontró el host en la partida de prueba."
    from jose import jwt as jose_jwt, JWTError 
    from settings import SECRET_KEY, ALGORITHM
    host_token =  jose_jwt.encode(
            {"sub": str(host.id), "game_id": game_id}, 
            SECRET_KEY, 
            algorithm=ALGORITHM
        )
    
    response = client.post("/games/start", headers={"Authorization": f"Bearer {host_token}"})
    assert response.status_code == 200, f"Error al iniciar la partida: {response.text}"
    # ACT 2: Obtener las cartas del jugador
    
    response = client.get("/player/getcards", headers={"Authorization": f"Bearer {host_token}"}) 
    assert response.status_code == 200, f"Error al obtener cartas por jugador: {response.text}"

    cards = response.json()
    
    # ASSERT
    assert len(cards) == CARDS_PER_PLAYER, \
        f"El jugador debería tener {CARDS_PER_PLAYER} cartas en mano, tiene {len(cards)}"
