"""Application main module."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

# Importaciones
from app.models.db import Base, engine
#from settings import settings
from api import api_router


# Connecting to DB and creating tables
Base.metadata.create_all(engine)


# app
app = FastAPI()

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
