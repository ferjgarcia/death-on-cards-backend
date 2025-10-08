from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError

from settings import SECRET_KEY, ALGORITHM
from app.models.db import get_db
from app.card.services import CardService

card_router = APIRouter(prefix="/card", tags=["cards"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

@card_router.post("/add")
async def add_cards(
    request: dict,
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        player_id = payload.get("sub")
        game_id = payload.get("game_id")
        count = request.get("count", 0) 

        service = CardService(db)
        cards = service.add_card(game_id, player_id, count)

        return {"cards": cards}

    except HTTPException as e:
        raise e
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {str(e)}")
