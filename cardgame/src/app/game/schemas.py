from pydantic import BaseModel, Field, field_validator

class CreateGameRequest(BaseModel):
    partyname: str = Field(..., max_length=20)
    maxplayer: str  # llega como string desde el front

    @field_validator("maxplayer")
    def validate_maxplayer(cls, v):
        try:
            num = int(v)
        except ValueError:
            raise ValueError("maxplayer debe ser un número entero")
        if not (2 <= num <= 6):
            raise ValueError("maxplayer debe estar entre 2 y 6")
        return v  # dejamos string para mantener compatibilidad, lo convertimos en endpoint

    def maxplayer_as_int(self) -> int:
        """Convierte maxplayer a int para usar en la lógica del backend."""
        return int(self.maxplayer)


class GameCreatedResponse(BaseModel):
    party_id: int
    max_players: int
    partyname: str



