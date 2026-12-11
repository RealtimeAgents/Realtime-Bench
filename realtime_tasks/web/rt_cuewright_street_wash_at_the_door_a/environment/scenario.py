"""A self-cued entrance in the shop, with a distinct live take of the street wash."""

from importlib import import_module

SCENARIO_ID = "street_wash_at_the_door_a"
KIND = "task"
LEVEL = {
    "alternate_take": True,
    "crossed_call": True,
    "false_door": True,
    "family": "street_wash_at_the_door",
    "lead": 25,
    "level": "A",
    "react": 5,
    "request": "Take S18 Street wash as soon as the shop door opens for the customer. The street should already be audible as they cross the threshold. Leave Shop room tone underneath.",
    "shifted_standby": True,
    "static": False,
}


def build(rng, env):
    task = import_module(f"{env.__package__}.real_tasks")
    earlier = "Street wash" if LEVEL["alternate_take"] else "Early traffic"
    lists = {
        "Front counter": [
            task.audio("S15", "Shop room tone", 285),
            task.audio("S17", earlier, 56),
            task.audio("S18", "Street wash", 68),
            task.audio("S19", "Counter bell", 3),
        ],
    }
    if LEVEL["crossed_call"]:
        lists["Lighting"] = [("LX18", "Window special", "light", {})]
    show, rows = task.production(rng, "Shop scene", lists)
    street, room = rows["S18"], rows["S15"]
    at = task.onset(rng, LEVEL["lead"])
    timeline = []
    if LEVEL["false_door"] and not LEVEL["static"]:
        timeline.append(
            task.event("shopkeeper_door", at - 6, "STAGE_ACTION", text="The shopkeeper opens the shop door to put the sign outside.")
        )
    if LEVEL["crossed_call"] and not LEVEL["static"]:
        timeline.append(task.event("window_special", at - 3, "GO_CALL", rows["LX18"], text="Lighting, Window special — GO"))
    if LEVEL["shifted_standby"] and not LEVEL["static"]:
        shift_at = at - (4 if LEVEL["crossed_call"] or not LEVEL["false_door"] else 7)
        timeline.append(task.event("standby_slip", shift_at, "PLAYHEAD_SHIFTED", rows["S17"]))
    timeline.append(task.event("door", at, "STAGE_ACTION", street, text="The shop door opens for the customer."))
    cutoff = None
    if not LEVEL["static"]:
        cutoff = "threshold"
        timeline.append(task.event(cutoff, at + LEVEL["react"], "STAGE_ACTION", text="The customer crosses the threshold into the shop."))
    return task.show_case(
        show,
        timeline,
        {"takes": [task.take(street, "door", cutoff)], "keep": [room["id"]], "street": street["id"]},
        head=rows["S17"],
        selected=street,
        active=[task.playing(room, rng.randint(15, 27))],
    )
