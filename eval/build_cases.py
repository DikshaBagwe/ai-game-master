"""Write the scripted eval files.

Commands and expected actions are written by hand below. The expected state
after each turn is computed by the rule engine, and the stated rejection reasons
are checked against it. Run: python -m eval.build_cases
"""

import json
from pathlib import Path

from app.engine import Engine
from app.state import PLAYING, new_state
from app.world import load_world
from tests.helpers import act, buy, drop, move, sell, take, use

HERE = Path(__file__).parent
ASK = "ask"  # the game should ask the player what they meant


def talk(message="hello"):
    return act("talk", npc="pennywick", message=message)


def turn(text, *actions, reason=None):
    """One turn. `reason` is why the last listed action should be rejected."""
    return text, list(actions), reason


def ask(text):
    return text, ASK, None


SESSIONS = {
    "s1_exploring": [
        turn("look around", act("look")),
        turn("grab the paper lantern", take("paper_lantern")),
        turn("go west", move("west"), reason="no_exit"),
        turn("head north", move("north")),
        turn("pick up the apple and go north", take("apple"), move("north")),
        turn("what am I carrying?", act("inventory")),
        turn("take the millstone", take("millstone"), reason="not_portable"),
        turn("go east", move("east"), reason="locked"),
        turn("go north", move("north"), reason="locked"),
        turn("climb up the ladder", move("up")),
        turn("take the copper key", take("copper_key")),
        turn("go down and unlock the east door with the copper key",
             move("down"), use("copper_key", "east")),
        turn("walk east and pick up the wooden cog", move("east"), take("wooden_cog")),
        turn("drop the paper lantern here", drop("paper_lantern")),
    ],
    "s2_trading": [
        turn("go north then east", move("north"), move("east")),
        turn("ask the shopkeeper what she sells", talk()),
        turn("buy the silver key", buy("silver_key"), reason="not_enough_coins"),
        turn("buy the oil flask", buy("oil_flask")),
        turn("buy the oil flask", buy("oil_flask"), reason="not_in_stock"),
        turn("purchase the honey cake", buy("honey_cake")),
        turn("eat the honey cake", use("honey_cake"), reason="health_full"),
        turn("sell the honey cake", sell("honey_cake")),
        turn("sell the oil flask", sell("oil_flask"), reason="not_sellable"),
        turn("sell the pearl button", sell("pearl_button"), reason="not_carried"),
        turn("say hello to Mrs. Pennywick", talk()),
        turn("go west", move("west")),
        turn("buy the silver key", buy("silver_key"), reason="no_npc"),
    ],
    "s3_machinery": [
        turn("go north, then north again", move("north"), move("north")),
        turn("take the brass lantern", take("brass_lantern")),
        turn("light the lantern with the oil", use("oil_flask", "brass_lantern"),
             reason="not_carried"),
        turn("go south then east", move("south"), move("east")),
        turn("buy the oil flask", buy("oil_flask")),
        turn("go west and then north", move("west"), move("north")),
        turn("pour the oil flask into the brass lantern",
             use("oil_flask", "brass_lantern")),
        turn("climb up", move("up")),
        turn("take the bell clapper and the copper key",
             take("bell_clapper"), take("copper_key")),
        turn("go down", move("down")),
        turn("use the copper key on the east door", use("copper_key", "east")),
        turn("go east and take the cog", move("east"), take("wooden_cog")),
        turn("go west then go down", move("west"), move("down")),
        turn("fit the cog onto the gear shaft", use("wooden_cog", "gear_shaft")),
        turn("take the pearl button", take("pearl_button")),
    ],
    "s4_danger": [
        turn("go north", move("north")),
        turn("take the apple", take("apple")),
        turn("eat the apple", use("apple"), reason="health_full"),
        turn("go north", move("north")),
        turn("go down", move("down")),
        turn("eat the apple", use("apple")),
        turn("go up", move("up")),
        turn("go down", move("down")),
        turn("go up", move("up")),
        turn("go down", move("down")),
        turn("go up", move("up")),
        turn("go down", move("down")),
        turn("go up"),  # the game is lost, so nothing runs
    ],
    "s5_limits": [
        turn("take the paper lantern and go north", take("paper_lantern"), move("north")),
        turn("take the apple then go north", take("apple"), move("north")),
        turn("take the brass lantern and climb up", take("brass_lantern"), move("up")),
        turn("take the copper key and the bell clapper",
             take("copper_key"), take("bell_clapper")),
        turn("take the tin whistle", take("tin_whistle"), reason="inventory_full"),
        turn("go down and drop the paper lantern", move("down"), drop("paper_lantern")),
        turn("drop the brass lantern", drop("brass_lantern")),
        ask("take the lantern"),
        turn("the brass one", take("brass_lantern")),
        turn("take the silver key", take("silver_key"), reason="not_here"),
        ask("take it"),
        turn("go south", move("south")),
    ],
}


def build() -> list[dict]:
    world = load_world()
    engine = Engine(world)
    rows = []
    for session, turns in SESSIONS.items():
        state = new_state(world)
        for number, (text, actions, reason) in enumerate(turns, start=1):
            asked = actions == ASK
            if asked:
                actions = []
            elif state.status != PLAYING:
                actions = []
            state, results = engine.run(state, actions)
            got = results[-1].reason if results else None
            if got != reason or len(results) != len(actions):
                raise SystemExit(f"{session} turn {number} ({text!r}): engine said {got}")
            rows.append({
                "session": session,
                "turn": number,
                "input": text,
                "expected": {
                    "actions": [{"type": a["type"], "args": a["args"]} for a in actions],
                    "needs_clarification": asked,
                    "state": state.public(),
                },
            })
    return rows


def main() -> None:
    rows = build()
    with open(HERE / "sample_sessions.jsonl", "w", encoding="utf-8", newline="\n") as handle:
        handle.writelines(json.dumps(row) + "\n" for row in rows)
    print(f"wrote {len(rows)} turns in {len(SESSIONS)} sessions")


if __name__ == "__main__":
    main()
