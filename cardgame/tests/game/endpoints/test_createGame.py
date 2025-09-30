import pytest
from unittest.mock import create_autospec
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.game.services import GameService
from app.game.models import Game
from main import app
from app.models.db import get_db


# --- Test Setup: Mock Database and Dependencies ---

@pytest.fixture
def mock_db_session():
    """
    Fixture that provides a mock SQLAlchemy session, simulating DB behavior.
    """
    session = create_autospec(Session, instance=True)

    def mock_commit():
        if session.add.call_args:
            game_instance = session.add.call_args[0][0]
            if isinstance(game_instance, Game):
                # asign ID mock
                game_instance.id = 101

    session.commit.side_effect = mock_commit
    return session


@pytest.fixture(autouse=True)
def setup_dependency_override(mock_db_session):
    """
    Override DB dependency with a mock session.
    """
    def override_get_db():
        try:
            yield mock_db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.pop(get_db, None)


client = TestClient(app)


# --- Test Cases ---

def test_service_create_game_success(mock_db_session: Session):
    """
    Tests the GameService.create_game method for successful game creation.
    """
    service = GameService(mock_db_session)

    game_id = service.create_game(name="TestSimple", max_players=4)

    assert game_id == 101
    assert mock_db_session.add.call_count == 1
    assert mock_db_session.commit.call_count == 1

    added_game = mock_db_session.add.call_args[0][0]
    assert isinstance(added_game, Game)
    assert added_game.name == "TestSimple"
    assert added_game.max_players == 4


def test_endpoint_create_game_success(mock_db_session: Session):
    """
    Tests the /games endpoint for successful game creation.
    """
    mock_db_session.reset_mock()

    response = client.post(
        "/games",
        json={"name": "SimpleTestAPI", "max_players": 3}
    )

    assert response.status_code == 201

    data = response.json()
    assert data["game_id"] == 101


def test_endpoint_create_game_server_error(mock_db_session: Session):
    """
    Tests the /games endpoint for a 500 server error when the DB operation fails.
    (Cubre las líneas 52-53 en src/app/game/endpoints.py)
    """
    # save the side effect original
    original_side_effect = mock_db_session.commit.side_effect

    # Force a commit() send a exception (simulate a fail in DB/servidor)
    mock_db_session.commit.side_effect = Exception("Simulated DB failure")

    response = client.post(
        "/games",
        json={"name": "ServerErrorTest", "max_players": 2}
    )

    # endpoint return HTTP 500
    assert response.status_code == 500

    data = response.json()
    
    assert data["detail"] == "Error creating game"

    # Restaura el side effect original para no afectar otros tests
    mock_db_session.commit.side_effect = original_side_effect


def test_endpoint_create_game_pydantic_error_422():
    """
    Tests the /games endpoint for Pydantic validation error (422) on invalid max_players.
    """
    response = client.post(
        "/games",
        json={"name": "InvalidRange", "max_players": 7}
    )

    assert response.status_code == 422

    data = response.json()
    assert "detail" in data
    error_found = any(
        error.get("loc") == ["body", "max_players"]
        for error in data["detail"]
    )
    assert error_found, "Validation error for 'maxplayer' not found in response details"