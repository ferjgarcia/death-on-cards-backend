# /tests/conftest.py

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.db import Base, get_db
from main import app
from datetime import date

# --- CONFIGURACIÓN DE LA BASE DE DATOS DE PRUEBA (sin cambios) ---
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# --- FIXTURE DE SESIÓN Y LIMPIEZA (sin cambios) ---
@pytest.fixture(scope="function")
def app():
    """
    Crea una instancia de la aplicación FastAPI fresca para cada test,
    con la base de datos de prueba ya configurada.
    """
    # Importamos la app base DENTRO de la fixture
    from main import app as main_app

    def override_get_db():
        try:
            db = TestingSessionLocal()
            yield db
        finally:
            db.close()
    
    # Aplicamos el override a esta instancia fresca de la app
    main_app.dependency_overrides[get_db] = override_get_db
    
    yield main_app # El test se ejecuta con esta app configurada
    
    # Limpiamos el override después del test para no afectar a otros
    main_app.dependency_overrides.clear()

# --- FIXTURE DE SESIÓN Y LIMPIEZA ---
@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)
    
# --- EL CLIENTE DE TEST AHORA DEPENDE DE LA FIXTURE 'app' ---
@pytest.fixture
def client(app, db_session): # Ahora pide la fixture 'app'
    """
    Provee una instancia de TestClient usando una app fresca para cada test.
    """
    return TestClient(app)


# --- FIXTURES DE DATOS (CORREGIDAS) ---
@pytest.fixture
def game_in_db(db_session): # Depende de la limpieza de db_session
    """
    PREPARA el estado para los tests.
    Crea una partida directamente en la BD de prueba.
    """
    from app.game.models import Game
    
    # Obtenemos una sesión de nuestra BD de prueba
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
    
    # Cerramos la sesión que usamos para la preparación
    db.close()
    
    return new_game

@pytest.fixture
def full_game_in_db(db_session): # Depende de la limpieza de db_session
    """
    PREPARA el estado para los tests.
    Crea una partida directamente en la BD de prueba.
    """
    from app.game.models import Game
    from app.player.models import Player
    from datetime import date
    
    # Obtenemos una sesión de nuestra BD de prueba
    db = TestingSessionLocal()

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
    db.add(new_game)
    db.commit()
    db.refresh(new_game)
    
    # Cerramos la sesión que usamos para la preparación
    db.close()
    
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
    
    # Obtenemos una sesión de nuestra BD de prueba
    db = TestingSessionLocal()

    new_game = Game(
        name=f"Partida Test",
        is_public=True,
        status="IN_PROGRESS",
        max_players=4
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