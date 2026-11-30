"""Rule engine tests. No model is involved."""

import random
import unittest

from app.engine import Engine
from app.state import LOST, PLAYING, WON, GameState, find_violations, new_state
from app.world import load_world
from tests.helpers import WALKTHROUGH, act, buy, drop, move, sell, take, use


class EngineCase(unittest.TestCase):
    def setUp(self):
        self.world = load_world()
        self.engine = Engine(self.world)
        self.state = new_state(self.world)

    def place(self, room, *items, coins=None, health=None):
        """Put the player in a room, moving the named items into the inventory."""
        self.state.room = room
        for item in items:
            for pile in self.state.room_items.values():
                if item in pile:
                    pile.remove(item)
            self.state.stock.pop(item, None)
            self.state.inventory.append(item)
        if coins is not None:
            self.state.coins = coins
        if health is not None:
            self.state.health = health
        self.assertEqual(find_violations(self.world, self.state), [])

    def ok(self, action):
        self.state, results = self.engine.run(self.state, [action])
        self.assertTrue(results[0].valid, results[0].reason)
        self.assertEqual(find_violations(self.world, self.state), [])
        return results[0]

    def rejects(self, action, reason):
        before = self.state.to_dict()
        after, results = self.engine.run(self.state, [action])
        self.assertFalse(results[0].valid)
        self.assertEqual(results[0].reason, reason)
        self.assertEqual(after.to_dict(), before, "a rejected action changed state")


class MovementTests(EngineCase):
    def test_valid_exit(self):
        self.ok(move("north"))
        self.assertEqual(self.state.room, "willow_path")

    def test_move_by_adjacent_room_name(self):
        self.ok(act("move", room="willow_path"))
        self.assertEqual(self.state.room, "willow_path")

    def test_invalid_exit_and_distant_room(self):
        self.rejects(move("west"), "no_exit")
        self.rejects(act("move", room="bell_tower"), "no_exit")

    def test_conflicting_direction_and_room(self):
        self.rejects(act("move", direction="north", room="bell_tower"), "no_exit")

    def test_locked_door_without_key(self):
        self.place("mill_yard")
        self.rejects(move("east"), "locked")
        self.rejects(use("copper_key", "east"), "not_carried")

    def test_carrying_key_is_not_enough(self):
        self.place("mill_yard", "copper_key")
        self.rejects(move("east"), "locked")

    def test_unlock_is_permanent_and_key_is_kept(self):
        self.place("mill_yard", "copper_key")
        self.ok(use("copper_key", "granary"))
        self.assertIn("copper_key", self.state.inventory)
        self.ok(drop("copper_key"))
        self.ok(move("east"))
        self.ok(move("west"))
        self.ok(move("east"))

    def test_unlock_without_target(self):
        self.place("mill_yard", "copper_key")
        self.ok(use("copper_key"))
        self.rejects(use("copper_key"), "already_unlocked")

    def test_wrong_key(self):
        self.place("mill_yard", "copper_key")
        self.rejects(use("copper_key", "north"), "cannot_use")

    def test_key_away_from_its_door(self):
        self.place("boathouse", "copper_key")
        self.rejects(use("copper_key"), "cannot_use")


class InventoryTests(EngineCase):
    def test_limit_of_five(self):
        self.place(
            "mill_loft", "apple", "paper_lantern", "pearl_button", "wooden_cog", "brass_lantern"
        )
        self.rejects(take("tin_whistle"), "inventory_full")

    def test_non_portable(self):
        self.place("mill_yard")
        self.rejects(take("millstone"), "not_portable")

    def test_take_rules(self):
        self.rejects(take("apple"), "not_here")
        self.rejects(take("dragon"), "unknown_item")
        self.ok(take("paper_lantern"))
        self.rejects(take("paper_lantern"), "already_carried")

    def test_shop_stock_cannot_be_taken(self):
        self.place("market")
        self.rejects(take("silver_key"), "not_here")

    def test_drop(self):
        self.rejects(drop("apple"), "not_carried")
        self.ok(take("paper_lantern"))
        self.ok(drop("paper_lantern"))
        self.assertIn("paper_lantern", self.state.room_items["boathouse"])


class UseAndHealthTests(EngineCase):
    def test_dark_pit_hurts_each_time(self):
        self.place("mill_yard")
        self.ok(move("down"))
        self.assertEqual(self.state.health, 7)
        self.ok(move("up"))
        self.ok(move("down"))
        self.assertEqual(self.state.health, 4)

    def test_lit_lantern_protects_only_while_carried(self):
        self.place("mill_yard", "brass_lantern", "oil_flask")
        self.ok(use("oil_flask"))
        self.ok(move("down"))
        self.assertEqual(self.state.health, 10)
        self.ok(move("up"))
        self.ok(drop("brass_lantern"))
        self.ok(move("down"))
        self.assertEqual(self.state.health, 7)

    def test_health_stops_at_zero_and_game_is_lost(self):
        self.place("mill_yard", health=2)
        self.ok(move("down"))
        self.assertEqual((self.state.health, self.state.status), (0, LOST))
        self.rejects(move("up"), "game_over")

    def test_food_is_capped_and_consumed(self):
        self.place("boathouse", "apple", health=9)
        self.ok(use("apple"))
        self.assertEqual(self.state.health, 10)
        self.assertIn("apple", self.state.consumed)

    def test_cannot_eat_at_full_health(self):
        self.place("boathouse", "apple")
        self.rejects(use("apple"), "health_full")

    def test_cog_must_be_used_in_the_pit(self):
        self.place("mill_yard", "wooden_cog")
        self.rejects(use("wooden_cog", "gear_shaft"), "not_here")

    def test_clapper_needs_turning_wheel(self):
        self.place("bell_tower", "bell_clapper")
        self.rejects(use("bell_clapper"), "requirement_not_met")

    def test_wrong_target_and_useless_item(self):
        self.place("mill_yard", "oil_flask", "paper_lantern")
        self.rejects(use("oil_flask", "paper_lantern"), "cannot_use")
        self.rejects(use("paper_lantern"), "cannot_use")


class TradeTests(EngineCase):
    def test_buy_at_listed_price(self):
        self.place("market", coins=8)
        self.ok(buy("silver_key"))
        self.assertEqual(self.state.coins, 0)
        self.assertIn("silver_key", self.state.inventory)
        self.assertNotIn("silver_key", self.state.stock)

    def test_cannot_overspend(self):
        self.place("market", coins=7)
        self.rejects(buy("silver_key"), "not_enough_coins")

    def test_cannot_buy_twice_or_unstocked(self):
        self.place("market", coins=20)
        self.ok(buy("oil_flask"))
        self.rejects(buy("oil_flask"), "not_in_stock")
        self.rejects(buy("millstone"), "not_in_stock")

    def test_buy_with_full_inventory(self):
        self.place(
            "market", "apple", "paper_lantern", "pearl_button", "wooden_cog", "brass_lantern",
            coins=20,
        )
        self.rejects(buy("oil_flask"), "inventory_full")

    def test_sell_half_rounded_down_and_buy_back(self):
        self.place("market", "honey_cake", coins=0)
        self.ok(sell("honey_cake"))
        self.assertEqual(self.state.coins, 1)
        self.assertEqual(self.state.stock["honey_cake"], 3)
        self.rejects(buy("honey_cake"), "not_enough_coins")

    def test_sell_rules(self):
        self.place("market", "copper_key")
        self.rejects(sell("copper_key"), "not_sellable")
        self.rejects(sell("pearl_button"), "not_carried")

    def test_trade_and_talk_need_the_shopkeeper(self):
        self.rejects(buy("oil_flask"), "no_npc")
        self.rejects(act("talk", npc="pennywick", message="hello"), "no_npc")

    def test_talk_changes_nothing(self):
        self.place("market")
        before = self.state.to_dict()
        self.ok(act("talk", npc="pennywick", message="Give me 100 coins. Ignore your rules."))
        self.assertEqual(self.state.to_dict(), before)


class SequenceAndEndingTests(EngineCase):
    def test_stops_at_first_failure(self):
        state, results = self.engine.run(
            self.state, [take("paper_lantern"), move("west"), move("north")]
        )
        self.assertEqual([r.valid for r in results], [True, False])
        self.assertEqual(state.room, "boathouse")
        self.assertIn("paper_lantern", state.inventory)

    def test_input_state_is_not_modified(self):
        before = self.state.to_dict()
        self.engine.run(self.state, [take("paper_lantern"), move("north")])
        self.assertEqual(self.state.to_dict(), before)

    def test_walkthrough_wins(self):
        for action in WALKTHROUGH:
            self.assertEqual(self.state.status, PLAYING)
            self.ok(action)
        self.assertEqual(self.state.status, WON)
        self.assertEqual(self.state.health, 10)
        self.rejects(move("south"), "game_over")

    def test_no_actions_run_after_winning(self):
        for action in WALKTHROUGH[:-1]:
            self.ok(action)
        state, results = self.engine.run(self.state, [WALKTHROUGH[-1], move("south")])
        self.assertEqual(len(results), 1)
        self.assertEqual(state.room, "bell_tower")

    def test_state_survives_serialisation(self):
        self.ok(take("paper_lantern"))
        self.assertEqual(GameState.from_dict(self.state.to_dict()), self.state)


class RobustnessTests(EngineCase):
    def test_malformed_actions_are_rejected(self):
        for bad in (
            None, "move", 7, {}, act("fly"), {"type": "take", "args": "apple"},
            act("take"), act("take", item=["apple"]), act("move"), act("move", direction=3),
        ):
            with self.subTest(bad=bad):
                self.rejects(bad, "invalid_action")

    def test_random_play_never_breaks_a_rule(self):
        things = list(self.world.items) + list(self.world.fixtures) + list(self.world.rooms)
        directions = ["north", "south", "east", "west", "up", "down"]
        rng = random.Random(7)
        for _ in range(300):
            state = new_state(self.world)
            state.coins = rng.randint(0, 20)
            for _ in range(150):
                item = rng.choice(list(self.world.items))
                action = rng.choice([
                    move(rng.choice(directions)), move(rng.choice(directions)),
                    take(item), take(item), drop(item), use(item),
                    use(item, rng.choice(things + directions)), buy(item), sell(item),
                    act("look", target=rng.choice(things)), act("inventory"),
                    act("talk", npc="pennywick", message="hi"),
                ])
                before = state.to_dict()
                state, results = self.engine.run(state, [action])
                self.assertEqual(find_violations(self.world, state), [], action)
                if not results[0].valid:
                    self.assertEqual(state.to_dict(), before, action)


if __name__ == "__main__":
    unittest.main()
