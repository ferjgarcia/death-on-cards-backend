import requests
import pytest
from fastapi.testclient import TestClient
from main import app
from app.game.services import GameService
from app.game.models import Game

client = TestClient(app)


def test_read_root():
    response = client.get("/")
    assert response.status_code == 200


def test_get_games_in_memory_db(mocker):
    FakeGame = type(
        "FakeGame",
        (),
        {
            "id": 1,
            "name": "MockGame",
            "is_public": True,
            "num_players": 0,
            "max_players": 4,
        },
    )

    mocker.patch(
        "app.game.services.GameService.get_games_with_host",
        return_value=[FakeGame],
    )

    response = client.get("/games")
    assert response.status_code == 200

    data = response.json()
    assert isinstance(data, list)
    assert data[0]["name"] == "MockGame"
    assert data[0]["is_public"] is True
    assert data[0]["num_players"] == 0
    assert data[0]["max_players"] == 4


def test_get_games_with_host_real_db(db_session):
    service = GameService(db_session)

    game = Game(
        name="Test Game", max_players=4, status="CREATED", is_public=True
    )
    db_session.add(game)
    db_session.commit()

    result = service.get_games_with_host(min_players=0)
    assert len(result) == 1
    assert result[0].name == "Test Game"
    assert result[0].is_public is True


BASE_URL = (
    "http://127.0.0.1:8000"  # Change if your server runs on another host/port
)


def test_get_games_db_real():
    """
    Tests the GET /games endpoint against the real database.
    Displays the full JSON and validates the structure.
    """
    url = f"{BASE_URL}/games"
    response = requests.get(url)

    assert (
        response.status_code == 200
    ), f"Status code expected 200, obtained: {response.status_code}"

    data = response.json()
    print("Complete JSON response:", data)

    assert isinstance(data, list), "A list of games was expected"

    for game in data:
        assert "id" in game, "Field missing 'id'"
        assert "name" in game, "Field missing 'name'"
        assert "is_public" in game, "Field missing'is_public'"
        assert "num_players" in game, "Field missing 'num_players'"
        assert "max_players" in game, "Field missing 'max_players'"
