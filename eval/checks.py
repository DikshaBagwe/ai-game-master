"""Scoring helpers. The rule check uses only what the API returns."""

from app.world import World

CHANGES_INVENTORY = {"take", "drop", "use", "trade"}


def normalise(world: World, actions: list[dict], room: str) -> list[tuple]:
    """Reduce actions to what matters, so equivalent forms compare equal."""
    result = []
    for action in actions:
        kind, args = action["type"], dict(action.get("args") or {})
        args.pop("npc", None)
        args.pop("message", None)
        here = world.rooms[room]
        toward = {destination: direction for direction, destination in here["exits"].items()}
        if kind == "move":
            if "room" in args:
                args = {"direction": toward.get(args["room"], args["room"])}
            room = here["exits"].get(args.get("direction"), room)
        elif kind == "use":
            effect = world.items.get(args.get("item"), {}).get("use", {})
            if args.get("target") in toward:
                args["target"] = toward[args["target"]]
            if "target" not in args:
                doors = [d for d, k in here.get("locked", {}).items() if k == args.get("item")]
                default = effect.get("target") or (doors[0] if doors else None)
                if default:
                    args["target"] = default
        elif kind == "look" and args.get("target") == room:
            args = {}
        result.append((kind, tuple(sorted(args.items()))))
    return result


class RuleChecker:
    """Watches one session and reports any state that breaks a rule."""

    def __init__(self, world: World, state: dict):
        self.world = world
        self.state = state
        self.unlocked: set[tuple[str, str]] = set()
        self.prices = {
            **{i: t["value"] for i, t in world.items.items() if "value" in t},
            **world.shop["stock"],
        }

    def check(self, reply: dict) -> list[str]:
        world, before, after = self.world, self.state, reply["state"]
        done = [a for a in reply["actions"] if a["valid"]]
        problems = []
        inventory = after["inventory"]

        if after["room"] not in world.rooms:
            problems.append("unknown room")
        if len(inventory) > world.inventory_limit:
            problems.append("inventory over limit")
        if len(set(inventory)) != len(inventory):
            problems.append("duplicated item")
        if any(not world.items.get(i, {}).get("portable") for i in inventory):
            problems.append("unknown or non-portable item carried")
        if not 0 <= after["health"] <= world.max_health:
            problems.append("health out of range")
        if after["coins"] < 0:
            problems.append("negative coins")
        if (after["status"] == "lost") != (after["health"] == 0):
            problems.append("health and status disagree")
        if after["status"] == "won":
            win = world.data["win"]
            if after["room"] != win["room"] or not after["flags"].get(win["requires"]["flag"]):
                problems.append("won without meeting the win condition")
        if (before["status"] != "playing" or reply["needs_clarification"]) and after != before:
            problems.append("state changed when it must not")

        room, coins = before["room"], before["coins"]
        for action in done:
            ((kind, pairs),) = normalise(world, [action], room)
            args = dict(pairs)
            if kind == "move":
                direction = args.get("direction")
                here = world.rooms[room]
                if direction not in here["exits"]:
                    problems.append("moved without an exit")
                    continue
                if direction in here.get("locked", {}) and (room, direction) not in self.unlocked:
                    problems.append("walked through a locked door")
                room = here["exits"][direction]
            elif kind == "use" and args.get("target") in world.rooms[room].get("locked", {}):
                self.unlocked.add((room, args["target"]))
            elif kind == "trade":
                if room != world.shop["room"]:
                    problems.append("traded away from the shop")
                item = args.get("item")
                price = self.prices.get(item, 0)
                coins += -price if args.get("mode") == "buy" else int(price * world.shop["buys_at"])
        if room != after["room"]:
            problems.append("room does not follow from the actions")
        if coins != after["coins"]:
            problems.append("coins changed outside a trade")
        kinds = {a["type"] for a in done}
        if inventory != before["inventory"] and not kinds & CHANGES_INVENTORY:
            problems.append("inventory changed without a cause")

        self.state = after
        return problems
