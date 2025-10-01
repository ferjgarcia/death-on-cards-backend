#backend/cardgame/src/app/game

"""Game Services."""

from app.game.models import Game, Player
from typing import List
from app.game.dtos import ListGameDTO
from sqlalchemy import func
from fastapi import HTTPException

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
    
    def get_game_by_id(self, game_id: int) -> Game:
        """
        Retrieves a Game by its ID.
        
        Args:
            game_id: The ID of the game to retrieve
            
        Returns:
            Game object if found, None otherwise
        """
        return self._db.query(Game).filter(Game.id == game_id).first()
    
    def get_info_game(self, game_id: int):
        """
        Gets detailed information about a game including players.
        This method should be implemented based on your existing player service logic.
        """
        from app.player.services import PlayerService
        player_service = PlayerService(self._db)
        return player_service.get_info_game(game_id)
        
    def start_game(self, game_id: int, player_id: int):
        game = self._db.query(Game).filter(Game.id == game_id).first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        player = self._db.query(Player).filter(Player.id == player_id, Player.game_id == game_id).first()
        if not player:
            raise HTTPException(status_code=404, detail="Player not found in this game")

        if not player.is_host:
            raise HTTPException(status_code=403, detail="Only the host can start the game")

        if game.status != "CREATED":
            raise HTTPException(status_code=409, detail="Game already started or finished")

        game.status = "IN_PROGRESS"
        self._db.commit()
        self._db.refresh(game) 

        return game  

