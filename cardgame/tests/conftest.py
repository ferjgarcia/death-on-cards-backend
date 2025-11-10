# /tests/conftest.py

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.db import Base, get_db
from main import app
from datetime import date
from app.game.constants import AGATHA_BIRTHDAY

# --- TEST DATABASE CONFIGURATION (unchanged) ---
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# --- SESSION AND CLEANUP FIXTURE ---
@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)

# --- SESSION AND CLEANUP FIXTURE (unchanged) ---
@pytest.fixture(scope="function")
def app(db_session):
    """
    Creates a fresh FastAPI application instance for each test,
    with the test database already configured.
    The app will use the SAME db_session as the test.
    """
    # Import the base app INSIDE the fixture
    from main import app as main_app

    def override_get_db():
        try:
            yield db_session  # Use the same session as the test
        finally:
            pass  # Don't close it here, let the db_session fixture handle cleanup
    
    # Apply the override to this fresh app instance
    main_app.dependency_overrides[get_db] = override_get_db
    
    yield main_app # The test runs with this configured app
    
    # Clear the override after the test to avoid affecting others
    main_app.dependency_overrides.clear()
    
# --- THE TEST CLIENT NOW DEPENDS ON THE 'app' FIXTURE ---
@pytest.fixture
def client(app): # Now requests the 'app' fixture
    """
    Provides a TestClient instance using a fresh app for each test.
    """
    return TestClient(app)


# --- DATA FIXTURES (CORRECTED) --
@pytest.fixture
def game_in_db(db_session): 
    """
    SETS UP the state for the tests.
    Creates a game directly in the test DB.
    """
    from app.game.models import Game

    db = TestingSessionLocal()

    new_game = Game(
        name=f"Partida Test",
        is_public=True,
        status="CREATED",
        max_players=4
    )
    db.add(new_game)
    db.commit()
    db.refresh(new_game)
    
    db.close()
    
    return new_game

@pytest.fixture
def full_game_in_db(db_session): 
    """
    PREPARA el estado para los tests.
    Crea una partida directamente en la BD de prueba.
    """
    from app.game.models import Game
    from app.player.models import Player
    from datetime import date

    new_game = Game(
        name=f"Partida Test",
        is_public=True,
        status="CREATED",
        max_players=3,
        current_turn=None
    )
    
    player1 = Player(
        name="John Doe",
        avatar_id=1,
        birthday=AGATHA_BIRTHDAY,
        rol="DETECTIVE",
        is_host=True,
    )

    player2 = Player(
        name="John Doe",
        avatar_id=1,
        birthday=date.today(),
        rol="MURDERER",
        is_host=False,
    )
    
    player3 = Player(
        name="John Doe",
        avatar_id=1,
        birthday=date.today(),
        rol="DETECTIVE",
        is_host=False,
    )
    new_game.player = [player1, player2, player3]
    db_session.add(new_game)
    db_session.commit()
    db_session.refresh(new_game)
    
    
    return new_game

@pytest.fixture
def in_progress_game_in_db(db_session):
    """
    PREPARA el estado para los tests.
    Crea una partida directamente en la BD de prueba.
    """
    from app.game.models import Game
    from app.player.models import Player
    from datetime import date
    
    db = TestingSessionLocal()

    new_game = Game(
        name=f"Partida Test",
        is_public=True,
        status="IN_PROGRESS",
        max_players=4,
        current_turn=1
    )
    
    player1 = Player(
        name="John Doe",
        avatar_id=1,
        birthday=date.today(),
        rol="DETECTIVE",
        is_host=True,
    )

    player2 = Player(
        name="John Doe",
        avatar_id=1,
        birthday=date.today(),
        rol="MURDERER",
        is_host=False,
    )
    
    new_game.player = [player1, player2]
    db.add(new_game)
    db.commit()
    db.refresh(new_game)
    
    return new_game

@pytest.fixture
def incomplete_game_in_db(db_session): 
    """
    prepares the state for the tests.
    Creates a game directly in the test DB.
    """
    from app.game.models import Game

    db = TestingSessionLocal()

    new_game = Game(
        name=f"Partida Test",
        is_public=True,
        status="CREATED",
        max_players=2
    )
    
    db.add(new_game)
    db.commit()
    db.refresh(new_game)
    
    db.close()
    
    return new_game

# @pytest.fixture
# def game_with_cards_in_hand(db_session):
#     """
#     Crea una partida en progreso, con 2 jugadores, y le da cartas al jugador 1.
#     El turno actual es del jugador 1.
#     """
#     from app.game.models import Game
#     from app.player.models import Player
#     from app.card.models import Card # Asegúrate de importar tu modelo de Card
#     from datetime import date

#     # 1. Crear la partida y los jugadores
#     game = Game(
#         id=20,
#         name="Partida con Cartas",
#         status="IN_PROGRESS",
#         max_players=4,
#         current_turn=1 # Es el turno del primer jugador que se cree
#     )
    
#     player1 = Player(name="Player One", avatar_id = 1, rol="DETECTIVE", is_host=True, birthday=date.today())
#     player2 = Player(name="Player Two", avatar_id = 2, rol="MURDERER", is_host=False, birthday=date.today())
#     game.player.extend([player1, player2])
    
#     # 2. Crear las cartas y asignarlas al jugador 1
#     card1 = Card(name="Tommy Beresford", type="DETECTIVE", ubication="HAND", player=player1, is_visible=False, game_id=20)
#     card2 = Card(name="Tommy Beresford", type="DETECTIVE", ubication="HAND", player=player1, is_visible=False, game_id=20)
#     card3 = Card(name="Whisky", type="DETECTIVE", ubication="HAND", player=player1, is_visible=False, game_id=20)
#     card4 = Card(name="Pistola", type="DETECTIVE", ubication="HAND", player=player2, is_visible=False, game_id=20) # Carta de otro jugador

#     db_session.add(game)
#     db_session.commit()
    
#     # Devolvemos los IDs para que el test los pueda usar
#     return {
#         "game_id": game.id,
#         "player1_id": player1.id,
#         "player2_id": player2.id,
#         "detective1_id": card1.id,
#         "detective2_id": card2.id,
#         "whisky_id": card3.id
#     }