"""HTTP API."""

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException

from app.ai import GameAI, ModelUnavailable
from app.config import Settings, load_settings
from app.game import Game, UnknownSession
from app.llm import LLMClient
from app.llm_ai import LLMAI
from app.mock_ai import MockAI
from app.store import Store
from app.world import World, load_world

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"


class SessionRequest(BaseModel):
    session_id: str = Field(strict=True, min_length=1, max_length=200)


class TurnRequest(SessionRequest):
    input: str = Field(strict=True)


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def build_ai(settings: Settings, world: World) -> GameAI:
    if settings.mock_llm:
        return MockAI(world)
    client = LLMClient(settings.llm_base_url, settings.llm_model, settings.llm_api_key)
    return LLMAI(world, client, settings.llm_timeout_s)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    world = load_world(settings.world_path)
    store = Store(settings.database_path)
    game = Game(world, store, build_ai(settings, world), settings.turn_log_path)

    app = FastAPI(title=world.data["title"])
    app.state.game = game

    @app.middleware("http")
    async def check_for_new_files(request: Request, call_next):
        """Stop browsers running an old copy of the page after an update."""
        response = await call_next(request)
        if not request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(RequestValidationError)
    def bad_request(request: Request, error: RequestValidationError):
        return _error(400, "Malformed JSON or missing or invalid fields.")

    @app.exception_handler(UnknownSession)
    def not_found(request: Request, error: UnknownSession):
        return _error(404, str(error))

    @app.exception_handler(ModelUnavailable)
    def unavailable(request: Request, error: ModelUnavailable):
        log.warning("model unavailable: %s", error)
        return _error(503, "The storyteller is unavailable. Please try again.")

    @app.exception_handler(HTTPException)
    def http_error(request: Request, error: HTTPException):
        return _error(error.status_code, str(error.detail))

    @app.exception_handler(Exception)
    def crashed(request: Request, error: Exception):
        log.error("unexpected error", exc_info=error)
        return _error(500, "Something went wrong.")

    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/api/info")
    def info():
        return {"model": "mock" if settings.mock_llm else settings.llm_model}

    @app.get("/api/world")
    def world_info():
        """Names and intro text for the web page, all taken from world.yaml."""
        things = {**world.rooms, **world.items, **world.fixtures}
        return {
            "title": world.data["title"],
            "intro": world.data["intro"].strip(),
            "examples": world.data.get("examples", []),
            "inventory_limit": world.inventory_limit,
            "max_health": world.max_health,
            "names": {thing_id: thing["name"] for thing_id, thing in things.items()},
        }

    @app.get("/api/state")
    def current(session_id: str):
        return game.current(session_id)

    @app.get("/api/debug")
    def debug(session_id: str):
        return game.last_turn(session_id)

    # Plain functions run in a thread pool, so slow model calls don't block others.
    @app.post("/api/new")
    def new_game(request: SessionRequest):
        return game.new(request.session_id)

    @app.post("/api/turn")
    def turn(request: TurnRequest):
        return game.turn(request.session_id, request.input)

    @app.post("/api/save")
    def save(request: SessionRequest):
        return game.save(request.session_id)

    @app.post("/api/load")
    def load(request: SessionRequest):
        return game.load(request.session_id)

    # Last, so that it never hides an /api route.
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="web")
    return app
