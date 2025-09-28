import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.db import Base


@pytest.fixture(scope="function")
def session():
    """
    Configura y devuelve una sesión de base de datos en memoria para el test.
    """
    # Crea una base de datos SQLite en memoria
    engine = create_engine("sqlite:///:memory:")
    
    # Crea todas las tablas definidas en los modelos
    Base.metadata.create_all(engine)
    
    # Crea una clase de sesión
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    # Abre una sesión y la devuelve
    db_session = SessionLocal()
    
    # Yield es para que la sesión esté disponible para el test
    # y se cierre automáticamente al finalizar
    yield db_session
    
    db_session.close()
    Base.metadata.drop_all(engine)