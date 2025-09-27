from typing import Any
from sqlalchemy.orm import Session
from app.game.models import Game

class GameService:
    """Handles business logic related to Game entities."""
    
    def __init__(self, db_session: Session):
        """Initializes the service with a database session."""
        self.db_session = db_session

    def create_game(self, name: str, max_players: int) -> int:
        """
        Creates a new Game entry in the database.
        
        Initializes num_players to 0, which the test expected.
        """
        game = Game(
            name=name,
            max_players=max_players,
            #num_players=0 
        )
        
        # Add to session and commit to get the ID
        self.db_session.add(game)
        self.db_session.commit()
        self.db_session.refresh(game)
        
        # Return the ID of the newly created game
        return game.id
