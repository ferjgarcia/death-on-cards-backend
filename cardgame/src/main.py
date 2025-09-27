from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.models.db import Base, engine
from settings import settings

# Import models so tables get registered
import app.models
from app.game.models import Game

# Import endpoints
from app.game.endpoints import router as game_router

app = FastAPI(title=settings.PROJECT_NAME)

# incluir rutas
app.include_router(game_router)

Base.metadata.create_all(engine)

app = FastAPI(title=settings.PROJECT_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(game_router)

@app.get("/", response_class=HTMLResponse)
async def home():
    return "<h1>API is running!</h1>"
