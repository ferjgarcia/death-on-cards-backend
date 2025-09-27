"""Application main module."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

# Importaciones
from app.models.db import Base, engine
from app.game.endpoints import games_router
from settings import settings

# Crear instancia de FastAPI
app = FastAPI(title="HINJE FastAPI")

# Configuración de CORS (si lo necesitás)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # O poner dominios específicos
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Conexión a la DB y creación de tablas
Base.metadata.create_all(engine)

app.include_router(games_router, prefix="/games", tags=["games"])

# Rutas de ejemplo
@app.get("/", response_class=HTMLResponse)
async def read_root():
    return "<h1>Servidor FastAPI funcionando 🚀</h1>"
