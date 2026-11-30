"""Short builders for actions, shared by the tests."""


def act(kind, **args):
    return {"type": kind, "args": args}


def move(direction):
    return act("move", direction=direction)


def take(item):
    return act("take", item=item)


def drop(item):
    return act("drop", item=item)


def use(item, target=None):
    return act("use", item=item) if target is None else act("use", item=item, target=target)


def buy(item):
    return act("trade", npc="pennywick", item=item, mode="buy")


def sell(item):
    return act("trade", npc="pennywick", item=item, mode="sell")


# The winning route through the world.
WALKTHROUGH = [
    move("north"), move("east"), buy("oil_flask"), move("west"), move("north"),
    take("brass_lantern"), use("oil_flask", "brass_lantern"),
    move("up"), take("copper_key"), take("bell_clapper"), take("tin_whistle"),
    move("down"), move("down"), take("pearl_button"), move("up"),
    use("copper_key", "east"), move("south"), move("east"),
    sell("tin_whistle"), sell("pearl_button"), buy("silver_key"),
    move("west"), move("north"), move("east"), take("wooden_cog"), move("west"),
    move("down"), use("wooden_cog", "gear_shaft"), move("up"),
    use("silver_key", "north"), move("north"), use("bell_clapper", "silent_bell"),
]
