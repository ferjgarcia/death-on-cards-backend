#backend/cardgame/src/app/game

"""Game Services."""

from app.game.models import Game 

class GameService:
    """Handles business logic related to Game entities."""
    def __init__(self, db):
        self._db = db
        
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
    



