"""The boundary between the game and whatever understands and narrates text.

Both the mock and the real model implement `parse` and `narrate`. Neither can
change the game: the parser only proposes actions and the narrator only reads.
"""

from dataclasses import dataclass, field
from typing import Protocol

from app.engine import ActionResult
from app.state import GameState


class ModelUnavailable(Exception):
    """The model could not be reached or took too long."""


@dataclass
class ParseResult:
    actions: list[dict] = field(default_factory=list)
    question: str | None = None  # set when the player must clarify
    unclear: str | None = None  # the ambiguous words, used to read the answer
    options: list[str] = field(default_factory=list)  # item ids the words could mean
    debug: dict = field(default_factory=dict)  # model input and raw output


class GameAI(Protocol):
    def parse(self, text: str, state: GameState) -> ParseResult: ...

    def narrate(
        self, text: str, results: list[ActionResult], state: GameState
    ) -> tuple[str, dict]: ...


class NoModel:
    """Placeholder until the real model client is added."""

    def parse(self, text: str, state: GameState) -> ParseResult:
        raise ModelUnavailable("No model is connected yet. Start with MOCK_LLM=1.")

    def narrate(self, text, results, state):
        raise ModelUnavailable("No model is connected yet. Start with MOCK_LLM=1.")
