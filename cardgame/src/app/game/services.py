from typing import List, Optional
from app.game.dtos import ListGameDTO
from app.game.models import Game

class GameService:
    def __init__(self, db):
        self._db = db

    def get_all(self) -> List[ListGameDTO]: #modificable, antes se usaba para listar pero lo mejor es que se use para todo onda GameDTo
        games = self._db.query(Game).all()
        return [ListGameDTO(
            id=g.id,
            name=g.name,
            is_public=g.is_public,
            num_players=g.num_players,
            max_players=g.max_players,
            status=g.status
        ) for g in games]
    
    def get_games_with_host(self, min_players: int) -> List[ListGameDTO]:
        games = self._db.query(Game).filter(Game.num_players >= min_players).all()
        return [
            ListGameDTO(
                id=g.id,
                name=g.name,
                is_public=g.is_public,
                num_players=g.num_players,
                max_players=g.max_players,
                status=g.status
            )
            for g in games
        ]

"""
class GameService:
    def __init__(self, db):
        self._db = db

    def get_all(
        self,
        id: Optional[int] = None,
        name: Optional[str] = None,
        is_public: Optional[bool] = None,
        status: Optional[str] = None,
        num_players: Optional[int] = None,
        max_players: Optional[int] = None,
    ) -> List[ListGameDTO]:
        games = self._db.query(Game).all()
        return [ListGameDTO(
            id=g.id,
            name=g.name,
            is_public=g.is_public,
            num_players=g.num_player,
            max_players=g.max_players,
            status=g.status
        ) for g in games]
"""

