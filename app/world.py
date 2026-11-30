"""Load world.yaml and fail early if it is inconsistent."""

from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT_WORLD_PATH = Path(__file__).resolve().parent.parent / "world.yaml"


class WorldError(ValueError):
    """The world file is invalid."""


@dataclass(frozen=True)
class World:
    """Read-only game content. Everything that changes lives in GameState."""

    data: dict

    @property
    def rooms(self) -> dict:
        return self.data["rooms"]

    @property
    def items(self) -> dict:
        return self.data["items"]

    @property
    def fixtures(self) -> dict:
        return self.data.get("fixtures", {})

    @property
    def shop(self) -> dict:
        return self.data["shopkeeper"]

    @property
    def inventory_limit(self) -> int:
        return self.data["limits"]["inventory"]

    @property
    def max_health(self) -> int:
        return self.data["limits"]["health"]

    def name_of(self, thing_id: str) -> str:
        """Human-readable name for a room, item, fixture or the shopkeeper."""
        for group in (self.items, self.fixtures, self.rooms):
            if thing_id in group:
                return group[thing_id]["name"]
        if thing_id == self.shop["id"]:
            return self.shop["name"]
        return thing_id

    def sell_price(self, item_id: str) -> int:
        """Coins the shopkeeper pays for an item, rounded down."""
        return int(self.items[item_id]["value"] * self.shop["buys_at"])


def load_world(path: Path | str = DEFAULT_WORLD_PATH) -> World:
    with open(path, encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    world = World(data)
    _validate(world)
    return world


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise WorldError(message)


def _validate(world: World) -> None:
    for key in ("start", "limits", "rooms", "items", "shopkeeper", "win", "lose"):
        _require(key in world.data, f"world.yaml is missing '{key}'")

    _require(world.data["start"]["room"] in world.rooms, "unknown start room")
    _require(world.shop["room"] in world.rooms, "unknown shop room")
    _require(world.data["win"]["room"] in world.rooms, "unknown win room")

    placed = list(world.data["start"]["inventory"]) + list(world.shop["stock"])

    for room_id, room in world.rooms.items():
        placed += room.get("items", [])
        for target in room["exits"].values():
            _require(target in world.rooms, f"{room_id}: exit to unknown room {target}")
        for direction, key in room.get("locked", {}).items():
            _require(direction in room["exits"], f"{room_id}: lock on missing exit {direction}")
            _require(key in world.items, f"{room_id}: unknown key {key}")
        for fixture in room.get("fixtures", []):
            _require(fixture in world.fixtures, f"{room_id}: unknown fixture {fixture}")

    # Conservation starts here: every item is placed exactly once.
    _require(sorted(placed) == sorted(world.items), "each item must be placed exactly once")

    for item_id, item in world.items.items():
        if item.get("sellable") or item_id in world.shop["stock"] and "value" in item:
            _require(item.get("value", -1) >= 0, f"{item_id}: needs a value")
        target = item.get("use", {}).get("target")
        if target:
            _require(
                target in world.items or target in world.fixtures,
                f"{item_id}: unknown use target {target}",
            )
