# tests/test_game_endpoints.py
import pytest
from fastapi.testclient import TestClient
from main import app   # tu aplicación FastAPI
from settings import SECRET_KEY, ALGORITHM
from jose import jwt

client = TestClient(app)

def test_create_first_player(game_in_db, client): # No olvides pedir la fixture 'client'
    """El primer jugador agregado debería ser el host/owner."""
    player_data = {
        "name": "Alice",
        "avatar_id": 1,
        "birthday": "2000-01-01"
    }
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": game_in_db.id}
    )
    
    assert response.status_code == 201
    
    # --- Aquí empiezan los nuevos asserts ---
    data = response.json()

    # 1. Verificamos la estructura general de la respuesta (la partida)
    assert "id" in data
    assert data["id"] == game_in_db.id
    assert "player" in data
    
    # 2. Verificamos la lista de jugadores
    players_list = data["player"]
    assert isinstance(players_list, list)
    assert len(players_list) == 1

    # 3. Verificamos los datos del primer y único jugador en la lista
    first_player = players_list[0]
    assert first_player["name"] == "Alice"
    assert first_player["is_host"] is True

def test_create_second_player_is_not_host(game_in_db, client):
    """El segundo jugador agregado NO debería ser el host."""
    # 1. Creamos el primer jugador (Alice)
    client.post(
        "/player/",
        json={"name": "Profesora Laura", "avatar_id": 1, "birthday": "1980-01-01"},
        params={"game_id": game_in_db.id}
    )

    # 2. Creamos el segundo jugador (Bob)
    response = client.post(
        "/player/",
        json={"name": "Pepe", "avatar_id": 2, "birthday": "2000-02-02"},
        params={"game_id": game_in_db.id}
    )

    # 3. Verificamos el estado final
    assert response.status_code == 201
    data = response.json()
    
    assert len(data["player"]) == 2 # Ahora debería haber dos jugadores
    
    # Verificamos los datos del segundo jugador
    bob_data = data["player"][1]
    assert bob_data["name"] == "Pepe"
    assert bob_data["is_host"] is False
    
def test_join_nonexistent_game_fails(client):
    """Intentar unirse a una partida que no existe debería dar un error 404."""
    player_data = {"name": "Charlie", "avatar_id": 3, "birthday": "2000-03-03"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": 9999} # Un ID que seguramente no existe
    )
    
    assert response.status_code == 404
    assert response.json()["detail"] == "Game not found after player creation"
    
def test_join_full_game_fails(full_game_in_db, client):
    """Intentar unirse a una partida llena debería fallar."""
    player_data = {"name": "David", "avatar_id": 4, "birthday": "2000-04-04"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": full_game_in_db.id}
    )
    
    # El código de error podría ser 400 (Bad Request) o 409 (Conflict)
    assert response.status_code == 400 
    assert "full" in response.json()["detail"]
    
def test_join_in_progress_game_fails(in_progress_game_in_db, client):
    """Intentar unirse a una partida en progreso debería fallar."""
    player_data = {"name": "Eva", "avatar_id": 5, "birthday": "2000-05-05"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": in_progress_game_in_db.id}
    )
    
    assert response.status_code == 400 
    assert "in progress" in response.json()["detail"]


def test_create_player_response_includes_valid_format_token(game_in_db, client):
    """Verifica que la respuesta de creación de jugador incluye un token con formato JWT."""
    player_data = {"name": "Carlos", "avatar_id": 3, "birthday": "2000-03-03"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": game_in_db.id}
    )
    
    assert response.status_code == 201
    data = response.json()

    # 1. Verificamos que la clave 'token' existe en la respuesta
    assert "token" in data
    
    token = data["token"]
    
    # 2. Verificamos que el token es un string no vacío
    assert isinstance(token, str)
    assert len(token) > 0
    
    # 3. Verificamos que tiene el formato de un JWT (tres partes separadas por puntos)
    assert token.count('.') == 2
    
def test_token_contains_correct_player_and_game_info(game_in_db, client):
    """Decodifica el token y verifica que contiene el player_id y game_id correctos."""
    player_data = {"name": "Diana", "avatar_id": 4, "birthday": "2000-04-04"}
    
    response = client.post(
        "/player/",
        json=player_data,
        params={"game_id": game_in_db.id}
    )
    assert response.status_code == 201
    data = response.json()
    token = data["token"]

    # 1. Decodificar el token.
    # jwt.decode verifica automáticamente la firma y la fecha de expiración.
    # Si algo falla (firma inválida, token expirado), lanzará una excepción y el test fallará.
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    
    # 2. Verificar el contenido (los "claims")
    # Obtenemos el ID del jugador recién creado desde la respuesta de la API
    created_player_id = data["player"][0]["id"]
    
    # El 'sub' (subject) del token debe ser el ID del jugador
    assert payload["sub"] == str(created_player_id)
    
    # El 'game_id' del token debe ser el ID de la partida a la que se unió
    assert payload["game_id"] == game_in_db.id
    
    # Verificamos que tiene una fecha de expiración
    assert "exp" in payload