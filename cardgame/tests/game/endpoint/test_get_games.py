import requests
import pytest
from fastapi.testclient import TestClient
from main import app  # Importa tu app FastAPI

client = TestClient(app)

def test_read_root():
    response = client.get("/")
    assert response.status_code == 200

BASE_URL = "http://127.0.0.1:8000"  # Change if your server runs on another host/port

def test_get_games_db_real():
    """
    Tests the GET /games endpoint against the real database.
    Displays the full JSON and validates the structure.
    """
    url = f"{BASE_URL}/games"
    response = requests.get(url)
    
    assert response.status_code == 200, f"Status code expected 200, obtained: {response.status_code}"
    
    data = response.json()
    print("Complete JSON response:", data) 

    assert isinstance(data, list), "A list of games was expected"
    
    for game in data:
        assert "id" in game, "Field missing 'id'"
        assert "name" in game, "Field missing 'name'"
        assert "is_public" in game, "Field missing'is_public'"
        assert "num_players" in game, "Field missing 'num_players'"
        assert "max_players" in game, "Field missing 'max_players'"
