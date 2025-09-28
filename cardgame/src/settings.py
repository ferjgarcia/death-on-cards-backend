#backend/cardgame/src

"""Defines project settings"""

from enum import Enum
import os
from pydantic import IPvAnyAddress, PositiveInt
from pydantic_settings import BaseSettings

# --- CONFIGURATION JWT  ---
SECRET_KEY = os.environ.get("SECRET_KEY", "IngSoft1-HINJE")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 # Token for 24 hs

class LoggingEnum(str, Enum):
    """Logging configuration Enum."""

    critical = "CRITICAL"
    error = "ERROR"
    warning = "WARNING"
    info = "INFO"
    debug = "DEBUG"


class Settings(BaseSettings):
    """Project settings definition"""
    
    # 1. ADDED: Define PROJECT_NAME to fix the AttributeError observed previously.
    PROJECT_NAME: str = "FastAPI Game Backend" 

    # Configuration for the server
    HOST: IPvAnyAddress = "0.0.0.0"
    PORT: PositiveInt = 8000
    
    # Database configuration
    DB_FILEANAME: str = "sqlite:///game.db"

    # Optional configuration (uncomment if needed)
    # ROOT_PATH: str = ""
    # LOGLEVEL: LoggingEnum = "DEBUG"
    # DEBUG_MODE: bool = True
    
    # Timezone
    DEFAULT_TIMEZONE: str = "Etc/UTC"


settings = Settings()
