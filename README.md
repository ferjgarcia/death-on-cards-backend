# Backend del Proyecto Ingenieria.
Este repositorio contiene la implementación del servicio backend desarrollado con FastAPI y SQLAlchemy.
## Estructura del Proyecto

- **main.py**: Archivo principal de FastAPI, configura CORS y registra los routers.
- **api.py**: Archivo que define los endpoints principales de la API.
- **settings.py**: Archivo de configuración para variables de entorno y ajustes globales.
- **app/game/**: Módulo que maneja la lógica de creación de partidas (Modelos, Servicios, Endpoints y complementos).
- **app/card/**: Módulo que maneja la lógica de las cartas y asignacion de roles (Modelos, Servicios, Endpoints y complementos).
- **app/player/**: Módulo que manejará la lógica de unión y gestión de jugadores (Modelos, Servicios, Endpoints y complementos).
- **app/models/**: Contiene la configuración de la base de datos (SQLAlchemy Base, Session).
- **tests/**: Carpeta que contiene los tests unitarios y de integración.
- **requirements.txt**: Lista de todas las dependencias de Python.

## Crea el entorno virtual llamado 'venv'
* Configuración del Entorno de Desarrollo sigue estos pasos para configurar tu entorno de trabajo:

* Crear el Entorno Virtual es fundamental aislar las dependencias del proyecto utilizando un entorno virtual.

```bash
python3 -m venv venv
```

* Activar el Entorno VirtualAntes de instalar o ejecutar cualquier cosa, debes activar el entorno:
## Activa el entorno virtual (para Linux/macOS)
```bash
source venv/bin/activate
```

## Instalar DependenciasCon el entorno virtual activado
Instala todas las dependencias listadas en requirements.txt:

### Instala todas las librerías necesarias:

```bash
pip install -r requirements.txt
```

## Desarrollo y Mantenimiento
Levantar el Servidor (API): Una vez que todas las dependencias están instaladas, puedes iniciar el servidor de desarrollo utilizando uvicorn:
**Asegúrate de estar en la carpeta backend/cardgame/src/**

```bash
uvicorn main:app --reload
```
**Tener el servidor de la API levantado (solo si se ejecutan pruebas de integración que dependen del servidor corriendo en el puerto 8000).**

La API estará disponible en http://127.0.0.1:8000.

## Ejecutar PyTests

Para correr los tests, asegúrate de cumplir con los siguientes requisitos previos:

1. Tener activado el entorno virtual de **Python**.  
2. Contar con las dependencias instaladas (ver sección de instalación).  
3. Tener levantado el servidor de la API.  

Ejecutar desde la ruta:

```bash
cd backend/cardgame
```
el siguiente comando en la terminal:

```bash
pytest
```
## Documentación de la API

Todos los métodos desarrollados en el backend (por el momento), junto con sus **requests**, **responses**, **códigos de error**, etc., se encuentran detallados en el siguiente [enlace](http://127.0.0.1:8000/docs#/), Tener el backend levantado para poder visualizar el documento.
