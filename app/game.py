"""Plays one turn: parse, apply the rules, narrate, then save."""

import json
import logging
import re
import threading
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from app.ai import GameAI, ParseResult
from app.engine import Engine
from app.state import PLAYING, GameState, new_state
from app.store import Store
from app.world import World

MAX_INPUT = 500
log = logging.getLogger(__name__)


class UnknownSession(Exception):
    pass


class Game:
    def __init__(self, world: World, store: Store, ai: GameAI, log_path: Path):
        self.world = world
        self.engine = Engine(world)
        self.store = store
        self.ai = ai
        self.log_path = Path(log_path)
        self._last_turn: dict[str, dict] = {}  # for the debug panel
        # One lock per session stops two requests from overwriting each other.
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)

    def new(self, session_id: str) -> dict:
        with self._locks[session_id]:
            state = new_state(self.world)
            self.store.put_session(session_id, {"state": state.to_dict(), "pending": None})
        return {"state": state.public()}

    def save(self, session_id: str) -> dict:
        with self._locks[session_id]:
            record = self._session(session_id)
            self.store.put_save(session_id, record)
        return {"state": GameState.from_dict(record["state"]).public()}

    def load(self, session_id: str) -> dict:
        with self._locks[session_id]:
            record = self.store.get_save(session_id)
            if record is None:
                raise UnknownSession("No saved game for this session.")
            self.store.put_session(session_id, record)
        return {"state": GameState.from_dict(record["state"]).public()}

    def current(self, session_id: str) -> dict:
        """The state of an existing game, with a description of where the player is."""
        state = GameState.from_dict(self._session(session_id)["state"])
        return {"state": state.public(), "scene": self.engine.describe_room(state)}

    def last_turn(self, session_id: str) -> dict:
        self._session(session_id)
        return {"turn": self._last_turn.get(session_id)}

    def turn(self, session_id: str, text: str) -> dict:
        with self._locks[session_id]:
            self._last_turn.pop(session_id, None)
            return self._turn(session_id, text.strip()[:MAX_INPUT])

    def _session(self, session_id: str) -> dict:
        record = self.store.get_session(session_id)
        if record is None:
            raise UnknownSession("Unknown session_id. Start a new game first.")
        return record

    def _turn(self, session_id: str, text: str) -> dict:
        record = self._session(session_id)
        state = GameState.from_dict(record["state"])
        if state.status != PLAYING:
            return _response("The game is over. Start a new game to play again.", [], state)

        # Nothing is saved until both model calls have succeeded, so a failure
        # (ModelUnavailable) leaves the game exactly as it was.
        started = time.perf_counter()
        command = _answer_pending(self.world, record.get("pending"), text)
        history = record.get("history")
        parsed = self.ai.parse(command, state, history) if command else ParseResult()
        parsed_at = time.perf_counter()

        if parsed.question:
            pending = None
            if parsed.unclear:
                pending = {"command": command, "unclear": parsed.unclear, "options": parsed.options}
            record["pending"] = pending
            self.store.put_session(session_id, record)
            self._log(session_id, text, parsed, [], {"parse_s": parsed_at - started})
            return _response(parsed.question, [], state, needs_clarification=True)

        new, results = self.engine.run(state, parsed.actions)
        engine_at = time.perf_counter()
        narration, narrator_debug = self.ai.narrate(command, results, new)
        narrated_at = time.perf_counter()

        # Only the last turn is kept, so prompts do not grow over a long game.
        history = {"input": command, "events": [r.event for r in results]}
        record = {"state": new.to_dict(), "pending": None, "history": history}
        self.store.put_session(session_id, record)
        timings = {
            "parse_s": parsed_at - started,
            "engine_s": engine_at - parsed_at,
            "narrate_s": narrated_at - engine_at,
        }
        self._log(session_id, text, parsed, results, timings, narrator_debug, narration)
        return _response(narration, [r.public() for r in results], new)

    def _log(self, session_id, text, parsed, results, timings, narrator=None, narration=None):
        """Append the turn to a JSON-lines file. A logging problem never breaks a turn."""
        entry = {
            "time": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id,
            "input": text,
            "parser": parsed.debug,
            "parsed_actions": parsed.actions,
            "question": parsed.question,
            "results": [{**r.public(), "event": r.event} for r in results],
            "narrator": narrator,
            "narration": narration,
            "timings": {name: round(value, 4) for name, value in timings.items()},
        }
        self._last_turn[session_id] = entry
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
        except OSError:
            log.exception("could not write the turn log")


def _answer_pending(world: World, pending: dict | None, reply: str) -> str:
    """Turn an answer such as "the paper one" back into a full command."""
    if not pending:
        return reply
    words = set(re.findall(r"[a-z]+", reply.lower()))
    scores = {
        option: len(words & set(world.name_of(option).split())) for option in pending["options"]
    }
    best = max(scores.values(), default=0)
    chosen = [option for option, score in scores.items() if score == best]
    # Only treat short replies that pick exactly one option as an answer.
    if best == 0 or len(chosen) != 1 or len(words) > 4:
        return reply
    return pending["command"].lower().replace(pending["unclear"], world.name_of(chosen[0]), 1)


def _response(narration, actions, state, needs_clarification=False) -> dict:
    return {
        "narration": narration,
        "actions": actions,
        "needs_clarification": needs_clarification,
        "state": state.public(),
    }
