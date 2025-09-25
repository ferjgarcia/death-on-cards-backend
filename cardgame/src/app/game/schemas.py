"""Game Schemas."""

from typing import List, Optional

from pydantic import BaseModel 

from app.game.dtos import ListGameDTO, JoinGameDTO, GameStatus


class JoinGameIn(BaseModel):
    """
    Schema for representing a inbound game
    """
    max_count_of_players: int
    game_name: str
    status: GameStatus 

    def to_dto(self) -> JoinGameDTO:
        return JoinGameDTO(
            game_name=self.game_name,
            status=self.status,
            max_count_of_players=self.max_count_of_players
        )

class ListGameOut(BaseModel):
    """
    Schema for representing a list game
    """
    id: int
    name: str
    is_public: bool
    num_players: int
    max_players: int
    #status: GameStatus #BORRAR
