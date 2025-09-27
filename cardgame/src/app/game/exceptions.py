"""Excepciones personalizadas para el módulo Game."""

class GameError(Exception):
    """Excepción base para todos los errores relacionados con el dominio del juego."""
    pass

class InvalidGameParametersError(GameError):
    """
    Se lanza cuando los datos de entrada para una operación de juego 
    son inválidos según las reglas de negocio.
    Corresponde a un 400 Bad Request en la API.
    """
    pass