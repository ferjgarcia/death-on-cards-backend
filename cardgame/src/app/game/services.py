from typing import List, Optional
from app.game.dtos import ListGameDTO
from app.game.models import Game,Player
from sqlalchemy import func

class GameService:
    def __init__(self, db):
        self._db = db

    def get_all(self) -> List[ListGameDTO]: 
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
        query = (
            self._db.query(
                Game,
                func.count(Player.id).label("num_players") 
            )
            .outerjoin(Player, Game.id == Player.game_id)  
            .group_by(Game.id)                            
            .having(func.count(Player.id) >= min_players) 
        )

        results = query.all()
        # tablas (Game, num_players)
        return [
            ListGameDTO(
                id=g.id,
                name=g.name,
                is_public=g.is_public,
                num_players=num_players,
                max_players=g.max_players,
                status=g.status,
            )
            for g, num_players in results
        ]
    


