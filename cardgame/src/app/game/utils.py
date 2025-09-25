"""Game utilities."""
from app.game.models import Game
from app.game.schemas import ListGameOut


def db_game_2_game_out(db_game: Game) -> ListGameOut:
    """
    Converts a Database contact into a response schema

    Parameters
    ----------
    db_game : Game
        Database game

    Returns
    -------
    ListGameOut
        Game schema for response
    """
    return ListGameOut(
        id=db_game.id,
        name=db_game.name,
        is_public=db_game.is_public,
        num_players=db_game.num_players,
        max_players=db_game.max_players,
        #status=db_game.status, #no se necesita
    )
