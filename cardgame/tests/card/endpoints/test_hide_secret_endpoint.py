"""Integration tests for the hide secret card endpoint (/card/event/hide-secret)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.card.models import Card
from app.game.models import Game
from app.player.models import Player
from app.card.services import CardService
from conftest import db_session
from jose import jwt, JWTError
from settings import SECRET_KEY, ALGORITHM
from unittest.mock import patch, MagicMock, AsyncMock


# --- TESTS: Hide Secret Card ---

def test_hide_secret_card_success(
    client: TestClient, full_game_in_db: Game
):
    """
    Verifica que se puede ocultar una carta secreta revelada correctamente.
    Caso exitoso con Parker Pyne.
    """
    game_id = full_game_in_db.id
    
    # Obtener el host
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    assert host is not None, "Host not found in the test game."
    
    # Obtener otro jugador (target)
    target_player = next((p for p in full_game_in_db.player if not p.is_host), None)
    assert target_player is not None, "Target player not found."
    
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    
    # 1. Iniciar el juego para repartir cartas
    response = client.post(
        "/games/start", headers={"Authorization": f"Bearer {host_token}"}
    )
    assert response.status_code == 200, f"Error starting the game: {response.text}"
    
    # 2. Obtener una carta secreta del target player y marcarla como revelada
    db = TestingSessionLocal()
    secret_card = (
        db.query(Card)
        .filter(
            Card.player_id == target_player.id,
            Card.ubication == "SECRET",
            Card.hand_secret_order == 0
        )
        .first()
    )
    assert secret_card is not None, "Secret card not found for target player"
    
    # Revelar la carta primero y guardar el ID antes de cerrar la sesión
    secret_card.is_visible = True
    db.commit()
    secret_card_id = secret_card.id  # Guardar el ID antes de cerrar
    db.close()
    
    # 3. Mock del WebSocket manager para evitar errores de notificación
    with patch('app.card.endpoints.websocket_manager') as mock_ws:
        # Crear un mock async para notify_hide_secret
        mock_ws.notify_hide_secret = AsyncMock()
        
        # 4. Llamar al endpoint para ocultar la carta
        hide_request = {
            "target_player_id": target_player.id,
            "card_index": 0
        }
        
        response = client.post(
            "/card/event/hide-secret",
            json=hide_request,
            headers={"Authorization": f"Bearer {host_token}"}
        )
        
        # ASSERT
        assert response.status_code == 200, f"Error hiding secret card: {response.text}"
        
        result = response.json()
        assert result["id"] == secret_card_id, "Card ID should match"
        
        # Verificar en la BD que la carta se ocultó correctamente
        db_verify = TestingSessionLocal()
        hidden_card = db_verify.query(Card).filter(Card.id == secret_card_id).first()
        assert hidden_card is not None, "Card should exist in database"
        assert hidden_card.is_visible == False, "Card should be hidden now"
        db_verify.close()
        
        # Verificar que se llamó al WebSocket
        mock_ws.notify_hide_secret.assert_called_once()


def test_hide_secret_card_not_revealed(
    client: TestClient, full_game_in_db: Game
):
    """
    Verifica que NO se puede ocultar una carta que no está revelada.
    Debe retornar 400.
    """
    game_id = full_game_in_db.id
    
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    target_player = next((p for p in full_game_in_db.player if not p.is_host), None)
    
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    
    # Iniciar el juego
    client.post(
        "/games/start", headers={"Authorization": f"Bearer {host_token}"}
    )
    
    # No revelamos la carta, intentamos ocultarla directamente
    with patch('app.card.endpoints.websocket_manager') as mock_ws:
        mock_ws.notify_hide_secret = AsyncMock()
        
        hide_request = {
            "target_player_id": target_player.id,
            "card_index": 0
        }
        
        response = client.post(
            "/card/event/hide-secret",
            json=hide_request,
            headers={"Authorization": f"Bearer {host_token}"}
        )
        
        # ASSERT
        assert response.status_code == 400, "Should return 400 for non-revealed card"
        assert "must be revealed" in response.json()["detail"].lower()


def test_hide_secret_card_invalid_index(
    client: TestClient, full_game_in_db: Game
):
    """
    Verifica que retorna 404 cuando el índice de la carta no existe.
    """
    game_id = full_game_in_db.id
    
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    target_player = next((p for p in full_game_in_db.player if not p.is_host), None)
    
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    
    # Iniciar el juego
    client.post(
        "/games/start", headers={"Authorization": f"Bearer {host_token}"}
    )
    
    with patch('app.card.endpoints.websocket_manager') as mock_ws:
        mock_ws.notify_hide_secret = AsyncMock()
        
        # Intentar ocultar carta en índice inválido (999)
        hide_request = {
            "target_player_id": target_player.id,
            "card_index": 999
        }
        
        response = client.post(
            "/card/event/hide-secret",
            json=hide_request,
            headers={"Authorization": f"Bearer {host_token}"}
        )
        
        # ASSERT
        assert response.status_code == 404, "Should return 404 for invalid card index"
        assert "secret card" in response.json()["detail"].lower()


def test_hide_secret_card_target_player_not_in_game(
    client: TestClient, full_game_in_db: Game
):
    """
    Verifica que retorna 404 cuando el jugador objetivo no pertenece al juego.
    """
    game_id = full_game_in_db.id
    
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    
    host_token = jwt.encode(
        {"sub": str(host.id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    
    # Iniciar el juego
    client.post(
        "/games/start", headers={"Authorization": f"Bearer {host_token}"}
    )
    
    with patch('app.card.endpoints.websocket_manager') as mock_ws:
        mock_ws.notify_hide_secret = AsyncMock()
        
        # ID de jugador que no existe
        hide_request = {
            "target_player_id": 99999,
            "card_index": 0
        }
        
        response = client.post(
            "/card/event/hide-secret",
            json=hide_request,
            headers={"Authorization": f"Bearer {host_token}"}
        )
        
        # ASSERT
        assert response.status_code == 404, "Should return 404 for non-existent target player"
        assert "not found" in response.json()["detail"].lower()


def test_hide_secret_card_no_auth(client: TestClient):
    """
    Verifica que retorna 401 cuando no se proporciona token de autenticación.
    """
    hide_request = {
        "target_player_id": 1,
        "card_index": 0
    }
    
    response = client.post(
        "/card/event/hide-secret",
        json=hide_request
    )
    
    # ASSERT
    assert response.status_code == 401, "Should return 401 without authentication token"


def test_hide_secret_card_invalid_token(client: TestClient):
    """
    Verifica que retorna 401 cuando el token JWT es inválido.
    """
    hide_request = {
        "target_player_id": 1,
        "card_index": 0
    }
    
    response = client.post(
        "/card/event/hide-secret",
        json=hide_request,
        headers={"Authorization": "Bearer invalid_token_here"}
    )
    
    # ASSERT
    assert response.status_code == 401, "Should return 401 with invalid token"


def test_hide_secret_card_missing_game_id_in_token(
    client: TestClient, full_game_in_db: Game
):
    """
    Verifica que retorna 400 cuando el token no contiene game_id.
    """
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    
    # Token sin game_id
    bad_token = jwt.encode(
        {"sub": str(host.id)},  # Sin game_id
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    
    with patch('app.card.endpoints.websocket_manager') as mock_ws:
        mock_ws.notify_hide_secret = AsyncMock()
        
        hide_request = {
            "target_player_id": 1,
            "card_index": 0
        }
        
        response = client.post(
            "/card/event/hide-secret",
            json=hide_request,
            headers={"Authorization": f"Bearer {bad_token}"}
        )
        
        # ASSERT
        assert response.status_code == 400, "Should return 400 when game_id missing in token"
        assert "game id" in response.json()["detail"].lower()


def test_hide_secret_card_player_not_in_game(
    client: TestClient, full_game_in_db: Game
):
    """
    Verifica que retorna 404 cuando el jugador que hace la petición no pertenece al juego.
    """
    game_id = full_game_in_db.id
    target_player = next((p for p in full_game_in_db.player if not p.is_host), None)
    
    # Token con ID de jugador que no existe
    fake_token = jwt.encode(
        {"sub": "99999", "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    
    with patch('app.card.endpoints.websocket_manager') as mock_ws:
        mock_ws.notify_hide_secret = AsyncMock()
        
        hide_request = {
            "target_player_id": target_player.id,
            "card_index": 0
        }
        
        response = client.post(
            "/card/event/hide-secret",
            json=hide_request,
            headers={"Authorization": f"Bearer {fake_token}"}
        )
        
        # ASSERT
        assert response.status_code == 404, "Should return 404 when player not in game"
        assert "player" in response.json()["detail"].lower()


def test_hide_secret_card_game_not_found(client: TestClient):
    """
    Verifica que retorna 404 cuando el juego no existe.
    """
    # Token con game_id que no existe
    fake_token = jwt.encode(
        {"sub": "1", "game_id": 99999},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    
    with patch('app.card.endpoints.websocket_manager') as mock_ws:
        mock_ws.notify_hide_secret = AsyncMock()
        
        hide_request = {
            "target_player_id": 1,
            "card_index": 0
        }
        
        response = client.post(
            "/card/event/hide-secret",
            json=hide_request,
            headers={"Authorization": f"Bearer {fake_token}"}
        )
        
        # ASSERT
        assert response.status_code == 404, "Should return 404 when game not found"
        assert "game" in response.json()["detail"].lower()


def test_hide_secret_card_websocket_notification(
    client: TestClient, full_game_in_db: Game
):
    """
    Verifica que se envía la notificación WebSocket correctamente con todos los parámetros.
    """
    game_id = full_game_in_db.id
    
    host = next((p for p in full_game_in_db.player if p.is_host), None)
    target_player = next((p for p in full_game_in_db.player if not p.is_host), None)
    
    # Guardar valores antes de cualquier operación de BD
    host_id = host.id
    host_name = host.name
    target_player_id = target_player.id
    target_player_name = target_player.name
    
    host_token = jwt.encode(
        {"sub": str(host_id), "game_id": game_id},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    
    # Iniciar juego
    client.post(
        "/games/start", headers={"Authorization": f"Bearer {host_token}"}
    )
    
    # Revelar una carta
    db = TestingSessionLocal()
    secret_card = (
        db.query(Card)
        .filter(
            Card.player_id == target_player_id,
            Card.ubication == "SECRET",
            Card.hand_secret_order == 0
        )
        .first()
    )
    secret_card.is_visible = True
    db.commit()
    card_name = secret_card.name
    db.close()
    
    # Mock WebSocket
    with patch('app.card.endpoints.websocket_manager') as mock_ws:
        # Crear un mock async para notify_hide_secret
        mock_ws.notify_hide_secret = AsyncMock()
        
        hide_request = {
            "target_player_id": target_player_id,
            "card_index": 0
        }
        
        response = client.post(
            "/card/event/hide-secret",
            json=hide_request,
            headers={"Authorization": f"Bearer {host_token}"}
        )
        
        # ASSERT
        assert response.status_code == 200
        
        # Verificar que se llamó con los parámetros correctos
        mock_ws.notify_hide_secret.assert_called_once()
        call_kwargs = mock_ws.notify_hide_secret.call_args[1]
        
        assert call_kwargs["game_id"] == game_id
        assert call_kwargs["player_id"] == host_id
        assert call_kwargs["player_name"] == host_name
        assert call_kwargs["card_name"] == card_name
        assert call_kwargs["target_player_id"] == target_player_id
        assert call_kwargs["target_player_name"] == target_player_name
        assert call_kwargs["card_index"] == 0


# Importar TestingSessionLocal para acceder a la DB
from conftest import TestingSessionLocal
