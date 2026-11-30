"""Start the server with `python -m app`."""

import uvicorn

from app.config import load_settings
from app.main import create_app

settings = load_settings()
uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
