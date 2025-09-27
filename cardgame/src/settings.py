"""Defines project settings"""

from enum import Enum
import os
from pydantic import IPvAnyAddress, PositiveInt
from pydantic_settings import BaseSettings

# --- CONFIGURATION JWT  ---
SECRET_KEY = os.environ.get("SECRET_KEY", "tu-clave-secreta-por-defecto-para-desarrollo")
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

    #ROOT_PATH: str = ""
    #LOGLEVEL: LoggingEnum = "DEBUG"
    HOST: IPvAnyAddress = "0.0.0.0"
    PORT: PositiveInt = 8000
    #DEBUG_MODE: bool = True
    DB_FILEANAME: str = "sqlite:///game.db"

    # Timezone
    DEFAULT_TIMEZONE: str = "Etc/UTC"


settings = Settings()
