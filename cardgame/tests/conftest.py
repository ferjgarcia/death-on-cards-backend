# /tests/conftest.py

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.db import Base, get_db
from main import app
from datetime import date

# --- TEST DATABASE CONFIGURATION (unchanged) ---
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# --- SESSION AND CLEANUP FIXTURE (unchanged) ---
@pytest.fixture(scope="function")
def app():
    """
    Creates a fresh FastAPI application instance for each test,
    with the test database already configured.
    """
    # Import the base app INSIDE the fixture
    from main import app as main_app

    def override_get_db():
        try:
            db = TestingSessionLocal()
            yield db
        finally:
            db.close()
    
    # Apply the override to this fresh app instance
    main_app.dependency_overrides[get_db] = override_get_db
    
    yield main_app # The test runs with this configured app
    
    # Clear the override after the test to avoid affecting others
    main_app.dependency_overrides.clear()

# --- SESSION AND CLEANUP FIXTURE ---
@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)
    
# --- THE TEST CLIENT NOW DEPENDS ON THE 'app' FIXTURE ---
@pytest.fixture
def client(app, db_session): # Now requests the 'app' fixture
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
    
    # db = TestingSessionLocal()

    new_game = Game(
        name=f"Partida Test",
        is_public=True,
        status="CREATED",
        max_players=3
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
    
    player3 = Player(
        name="John Doe",
        avatar_id=1,
        birthday=date.today(),
        rol="DETECTIVE",
        is_host=False,
    )
    new_game.player = [player1, player2, player3]
    # db.add(new_game)
    # db.commit()
    # db.refresh(new_game)
    db_session.add(new_game)
    db_session.commit()
    db_session.refresh(new_game)
    
    # db.close()
    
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