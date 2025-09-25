"""Defines game endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from app.game.models import Game

from app.game.schemas import ListGameOut
from app.game.services import GameService
from app.game.utils import db_game_2_game_out
from app.models.db import get_db

games_router = APIRouter()


@games_router.get(path="")
async def list_games(db=Depends(get_db)) -> List[ListGameOut]:
    (
        """
        Retrieve a list of all games.

        Returns
        -------
        List[ListGameOut]
            A list of games with their status, player count, and visibility.
        """
    )
    return [
        db_game_2_game_out(game)
        for game in GameService(db).get_games_with_host(1)
    ]

