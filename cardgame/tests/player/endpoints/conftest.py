# /tests/conftest.py

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.db import Base, get_db  # ¡Importa tu dependencia original!
from main import app


# 1. --- CONFIGURACIÓN DE LA BASE DE DATOS DE PRUEBA ---
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 2. --- SOBRESCRIBIR LA DEPENDENCIA get_db ---
# Esta función reemplazará a 'get_db' en los endpoints durante los tests.
def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

# Aquí ocurre la magia: le decimos a la app que use 'override_get_db'.
# Cada vez que vea 'Depends(get_db)', usará esta función en su lugar.
app.dependency_overrides[get_db] = override_get_db

# 3. --- FIXTURE PARA MANEJAR LA SESIÓN Y LIMPIEZA ---
@pytest.fixture(scope="function")
def db_session():
    """
    Crea las tablas antes de cada test y las borra después,
    asegurando un estado limpio.
    """
    # No es necesario borrar/crear aquí si cada test lo hace sobre una sesión fresca.
    # Pero mantenerlo asegura un aislamiento MÁXIMO.
    Base.metadata.create_all(bind=engine) # Asegura que las tablas existan
    yield
    Base.metadata.drop_all(bind=engine) # Limpia después del test


# 4. --- FIXTURE PARA PREPARAR DATOS (TU CÓDIGO, PERO USANDO LA SESIÓN DIRECTAMENTE) ---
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
    

# 5. --- CLIENTE DE TEST ---
@pytest.fixture
def client(db_session):
    """
    Provee una instancia de TestClient para hacer peticiones.
    Depende de db_session para asegurar que la BD está limpia.
    """
    return TestClient(app)