#backend/cardgame/src/app/game

"""Game Services."""

from app.game.models import Game, Player
from typing import List
from app.game.dtos import ListGameDTO
from sqlalchemy import func

class GameService:
    """Handles business logic related to Game entities."""
    def __init__(self, db):
        self._db = db
    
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
        # tables (Game, num_players)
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
        
    def create_game(self, name: str, max_players: int) -> int:
        """
        Creates a new Game entry in the database.
        
        Initializes num_players to 0, which the test expected.
        """
        game = Game(
            name=name,
            max_players=max_players,
            status = "CREATED",
        )
        
        # Add to session and commit to get the ID
        self._db.add(game)
        self._db.commit()
        self._db.refresh(game)
        
        # Return the ID of the newly created game
        return game.id
    



