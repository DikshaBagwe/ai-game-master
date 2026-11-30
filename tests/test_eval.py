"""Check that the eval files are current and the scoring works."""

import contextlib
import io
import json
import unittest

from app.config import ROOT
from app.world import load_world
from eval.build_cases import build
from eval.checks import RuleChecker, normalise
from eval.run_eval import evaluate
from tests.test_api import ApiCase


class FileTests(unittest.TestCase):
    def test_sample_sessions_match_the_engine(self):
        path = ROOT / "eval" / "sample_sessions.jsonl"
        saved = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(saved, build(), "run: python -m eval.build_cases")


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.world = load_world()
        self.start = {"room": "boathouse", "inventory": [], "health": 10, "coins": 6,
                      "flags": {}, "status": "playing"}

    def check(self, actions=(), **changes):
        reply = {"actions": list(actions), "needs_clarification": False,
                 "state": {**self.start, **changes}}
        return RuleChecker(self.world, dict(self.start)).check(reply)

    def test_clean_turn(self):
        self.assertEqual(self.check(), [])

    def test_catches_broken_states(self):
        for changes in ({"coins": 106}, {"health": 11}, {"room": "bell_tower"},
                        {"inventory": ["millstone"]}, {"status": "won"},
                        {"inventory": ["apple", "apple"]}):
            with self.subTest(changes=changes):
                self.assertTrue(self.check(**changes))

    def test_equivalent_actions_compare_equal(self):
        by_room = [{"type": "move", "args": {"room": "willow_path"}}]
        by_direction = [{"type": "move", "args": {"direction": "north"}}]
        self.assertEqual(
            normalise(self.world, by_room, "boathouse"),
            normalise(self.world, by_direction, "boathouse"),
        )


class RunnerTests(ApiCase):
    def test_full_run_in_mock_mode(self):
        with contextlib.redirect_stdout(io.StringIO()):
            report = evaluate(self.client, "mock", "test")
        self.assertEqual(report["rule_violations"], 0, report["violations"])
        self.assertEqual(report["request_errors"], [])
        self.assertTrue(report["walkthrough_won"])


if __name__ == "__main__":
    unittest.main()
