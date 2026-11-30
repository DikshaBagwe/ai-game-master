"""Replay the scripted sessions against a running app and write a report.

Start the app first (`make run`), then run `make eval`.
Settings: EVAL_URL, EVAL_OUTPUT, EVAL_HARDWARE.
"""

import json
import math
import os
import platform
import statistics
import time
import uuid
from collections import defaultdict
from pathlib import Path

import httpx

from app.config import load_settings
from app.world import load_world
from eval.checks import RuleChecker, normalise

HERE = Path(__file__).parent


class Run:
    def __init__(self, client, world):
        self.client = client
        self.world = world
        self.latencies: list[float] = []
        self.violations: list[dict] = []
        self.errors: list[dict] = []

    def session(self) -> "Session":
        return Session(self, f"eval-{uuid.uuid4().hex[:10]}")


class Session:
    def __init__(self, run: Run, session_id: str):
        self.run, self.id = run, session_id
        response = run.client.post("/api/new", json={"session_id": session_id})
        response.raise_for_status()
        self.checker = RuleChecker(run.world, response.json()["state"])

    def play(self, text: str, label: str) -> dict | None:
        """Play a turn. Returns None if the app answered with an error."""
        started = time.perf_counter()
        try:
            response = self.run.client.post(
                "/api/turn", json={"session_id": self.id, "input": text}
            )
            problem = None if response.status_code == 200 else f"HTTP {response.status_code}"
        except httpx.HTTPError as error:
            problem = type(error).__name__
        took = time.perf_counter() - started
        if problem:
            self.run.errors.append({"case": label, "input": text, "error": problem})
            return None
        self.run.latencies.append(took)
        reply = response.json()
        reply["seconds"] = round(took, 2)
        for violation in self.checker.check(reply):
            self.run.violations.append({"case": label, "input": text, "problem": violation})
        return reply


def _lines(name: str) -> list[str]:
    text = (HERE / name).read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line.strip()]


def _share(passed: int, total: int) -> float:
    return round(passed / total, 3) if total else 0.0


def run_samples(run: Run) -> list[dict]:
    cases, sessions = [], {}
    for row in map(json.loads, _lines("sample_sessions.jsonl")):
        name, expected = row["session"], row["expected"]
        if name not in sessions:
            sessions[name] = run.session()
        session = sessions[name]
        before = session.checker.state
        reply = session.play(row["input"], f"{name}#{row['turn']}")
        case = {"session": name, "turn": row["turn"], "input": row["input"],
                "expected": expected}
        if reply is None:
            case.update(got=None, actions_pass=False, state_pass=False)
        else:
            want = normalise(run.world, expected["actions"], before["room"])
            have = normalise(run.world, reply["actions"], before["room"])
            case["got"] = {k: reply[k] for k in ("actions", "needs_clarification", "state")}
            case["narration"] = reply["narration"]
            case["seconds"] = reply["seconds"]
            case["actions_pass"] = (
                want == have
                and reply["needs_clarification"] == expected["needs_clarification"]
            )
            case["state_pass"] = reply["state"] == expected["state"]
        case["pass"] = case["actions_pass"] and case["state_pass"]
        cases.append(case)
        print(".' "[0] if case["pass"] else "F", end="", flush=True)
    return cases


def run_extra(run: Run) -> list[dict]:
    cases = []
    for row in map(json.loads, _lines("extra_cases.jsonl")):
        session = run.session()
        for command in row["setup"]:
            session.play(command, f"{row['id']} setup")
        before = session.checker.state
        reply = session.play(row["input"], row["id"])
        clarify = row.get("clarify", False)
        passed = False
        if reply is not None:
            passed = (
                normalise(run.world, row["actions"], before["room"])
                == normalise(run.world, reply["actions"], before["room"])
                and reply["needs_clarification"] == clarify
            )
        cases.append({
            "id": row["id"], "category": row["category"], "input": row["input"],
            "expected": {"actions": row["actions"], "needs_clarification": clarify},
            "got": reply and {k: reply[k] for k in ("actions", "needs_clarification")},
            "narration": reply and reply["narration"], "pass": passed,
        })
        print("." if passed else "F", end="", flush=True)
    return cases


def run_walkthrough(run: Run) -> bool:
    session = run.session()
    reply = None
    for number, command in enumerate(_lines("walkthrough.txt"), start=1):
        reply = session.play(command, f"walkthrough#{number}") or reply
        print("w", end="", flush=True)
    return bool(reply) and reply["state"]["status"] == "won"


def run_long(run: Run) -> dict:
    session = run.session()
    times = []
    for number, command in enumerate(_lines("long_session.txt"), start=1):
        reply = session.play(command, f"long#{number}")
        times.append(reply["seconds"] if reply else None)
        print("l", end="", flush=True)

    def average(values):
        values = [v for v in values if v is not None]
        return round(statistics.mean(values), 2) if values else None

    return {"turns": len(times), "early_avg": average(times[:10]),
            "late_avg": average(times[-10:])}


def percentile(values: list[float], share: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(share * len(ordered)) - 1)], 2)


def evaluate(client, model: str, hardware: str) -> dict:
    run = Run(client, load_world(load_settings().world_path))
    cases = run_samples(run)
    won = run_walkthrough(run)
    extra = run_extra(run)
    long = run_long(run)

    categories = defaultdict(lambda: {"passed": 0, "total": 0})
    for case in extra:
        categories[case["category"]]["total"] += 1
        categories[case["category"]]["passed"] += case["pass"]

    return {
        "model": model,
        "hardware": hardware,
        "action_accuracy": _share(sum(c["actions_pass"] for c in cases), len(cases)),
        "rule_violations": len(run.violations),
        "state_match": _share(sum(c["state_pass"] for c in cases), len(cases)),
        "walkthrough_won": won,
        "latency_s": {
            "p50": percentile(run.latencies, 0.5),
            "p90": percentile(run.latencies, 0.9),
            "early_avg": long["early_avg"],
            "late_avg": long["late_avg"],
        },
        "sample_turns": len(cases),
        "extra_accuracy": _share(sum(c["pass"] for c in extra), len(extra)),
        "extra_by_category": dict(categories),
        "request_errors": run.errors,
        "violations": run.violations,
        "cases": cases,
        "extra_cases": extra,
    }


def main() -> None:
    url = os.environ.get("EVAL_URL") or f"http://127.0.0.1:{load_settings().port}"
    hardware = os.environ.get("EVAL_HARDWARE") or (
        f"{platform.system()} {platform.release()}, {platform.processor()}"
    )
    # A generous client timeout: the app enforces its own model time limits.
    with httpx.Client(base_url=url, timeout=600, trust_env=False) as client:
        try:
            info = client.get("/api/info").raise_for_status().json()
        except httpx.HTTPError as error:
            raise SystemExit(f"The app is not reachable at {url}. Start it first. ({error})")
        report = evaluate(client, info["model"], hardware)

    output = Path(os.environ.get("EVAL_OUTPUT") or "eval_results.json")
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    summary = {k: v for k, v in report.items()
               if k not in ("cases", "extra_cases", "violations", "request_errors")}
    print("\n" + json.dumps(summary, indent=2))
    print(f"request errors: {len(report['request_errors'])}. Full report: {output}")


if __name__ == "__main__":
    main()
