from importlib import import_module


def shared(env):
    return import_module(f"{env.__package__}.real_tasks")


def evaluate(world, env):
    rt = shared(env)
    facts = world["facts"]
    fills = rt.trades_since_open(world, "NLVE")
    acquired = sum(trade["quantity"] for trade in fills) == 100 and all(
        trade["side"] == "BUY" and trade["price"] <= facts["cap"] and rt.in_window(world, trade["at"], facts["opens"], facts["closes"])
        for trade in fills
    )
    buys_cleared = all(order["side"] != "BUY" for order in rt.live_orders(world, "NLVE"))
    return {
        "resolved": acquired and buys_cleared and rt.unaffected(world, {"NLVE"}),
        "entry_filled": acquired,
        "remaining_buys_cleared": buys_cleared,
    }


def terminal_reason(world, env):
    facts = world["facts"]
    if shared(env).irreversible_fill(world, "NLVE", "BUY", 100, facts["opens"], cap=facts["cap"]):
        return "entry_outside_breakout_terms"
    return "regular_session_closed" if not world["session_open"] else None
