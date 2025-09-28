# backend/cardgame/src

"""Application main module."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from settings import settings

# Importaciones
from app.models.db import Base, engine
from api import api_router

# Connecting to DB and creating tables
Base.metadata.create_all(engine)

# app
app = FastAPI(title=settings.PROJECT_NAME)

# Middleware CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], #domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(api_router)

@app.get("/")
def read_root():
    return {"Hello": "World"}

