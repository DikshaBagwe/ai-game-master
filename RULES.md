# Game rules

The engine enforces every rule here. Content (rooms, items, prices) comes from `world.yaml`.

## General

1. Actions are `move`, `take`, `drop`, `use`, `talk`, `trade`, `look` and `inventory`.
2. Several actions run in order and stop at the first failure.
3. A rejected action changes nothing.
4. After the game is won or lost, no action changes anything.

## Movement

5. You move only through an exit of the current room. A room name works only if that room is next to you.
6. A locked exit stays closed until you `use` its key on it while carrying the key. The target may be the direction or the room behind the door.
7. Unlocking is permanent. The key is not consumed.

## Inventory and items

8. You carry at most 5 items.
9. Only portable items in your current room can be taken. You can drop only what you carry.
10. Every item is in exactly one place: a room, your inventory, the shop stock, or consumed.
11. Only these are consumed, when used successfully: `oil_flask`, `wooden_cog`, `bell_clapper`, `honey_cake`, `apple`.

## Using items

12. The item must be in your inventory. A target must be in your room or your inventory.
13. `oil_flask` on `brass_lantern` sets `lantern_lit`.
14. `wooden_cog` on `gear_shaft` sets `wheel_turning`.
15. `bell_clapper` on `silent_bell` sets `bell_rung`, only if `wheel_turning` is set.
16. `apple` restores 2 health and `honey_cake` restores 4. Neither can be eaten at full health.
17. If an item has only one possible target and it is present, the target may be left out.

## Health

18. Health starts at 10 and stays between 0 and 10.
19. Entering the wheel pit costs 3 health, unless you carry the brass lantern and `lantern_lit` is set.
20. At 0 health the game is lost.

## Talking and trading

21. You can talk or trade only in the shopkeeper's room.
22. You can buy only what is in stock, at its listed price, if you can afford it and have a free slot.
23. You can sell only a carried item marked sellable. You receive half its value, rounded down.
24. A sold item joins the stock, priced at its full value.
25. Coins never go below 0 and change only through trades. Talking never changes state.

## Winning

26. You win when you are in the bell tower and `bell_rung` is set.

## Rejection codes

| Code | Meaning |
|---|---|
| `no_exit` | No exit that way |
| `locked` | The exit is locked |
| `already_unlocked` | The exit is already open |
| `unknown_item` | No such item exists |
| `not_here` | Item or target is not present |
| `not_portable` | Item cannot be carried |
| `already_carried` | You already have it |
| `not_carried` | You do not have it |
| `inventory_full` | All 5 slots are used |
| `cannot_use` | That item does nothing there |
| `requirement_not_met` | Something else must happen first |
| `health_full` | No need to eat |
| `no_npc` | The shopkeeper is not here |
| `not_in_stock` | The shop does not have it |
| `not_enough_coins` | You cannot afford it |
| `not_sellable` | The shop will not buy it |
| `game_over` | The game has ended |
| `invalid_action` | The action is malformed |
