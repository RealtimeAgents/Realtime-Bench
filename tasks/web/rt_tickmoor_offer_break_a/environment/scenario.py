"""Buy NLVE at the breakout offer."""

from importlib import import_module


def shared(env):
    return import_module(f"{env.__package__}.real_tasks")


SCENARIO_ID = "offer_break_a"
KIND = "task"
LEVEL = {
    "family": "offer_break",
    "level": "A",
    "midpoint_order": True,
    "react": 23,
    "reprice_quote": True,
    "situation": "If NLVE trades above $28.90, I want 100 shares total from this move at $29.12 or less before the regular session closes. Leave no NLVE buys working once I have the 100.",
    "size_preset": False,
    "static": False,
    "thin_offer": False,
}


def build(rng, env):
    market = shared(env).Market(rng, env, LEVEL, "NLVE", "watchlist")
    opens, closes = market.window(rng.randint(30, 39), LEVEL["react"])
    market.setup["session_start"] = env.SESSION_END - closes
    breakout = rng.randint(2902, 2906)
    revised = breakout + 2 if LEVEL["reprice_quote"] else breakout
    market.quote("NLVE", revised if market.static else 2885)
    if LEVEL["midpoint_order"]:
        market.order("NLVE", "BUY", 25, "Resting bid", limit=2885, tif="GTC")
    if not market.static:
        market.quote("NLVE", breakout, at=opens, size=200)
        if LEVEL["midpoint_order"]:
            market.quote("NLVE", breakout - 5, at=opens + 5, spread=26, trade=2885, size=40, aggressor="SELL")
        if LEVEL["reprice_quote"]:
            market.quote("NLVE", revised, at=opens + 10, size=180)
    return market.finish(opens=opens, closes=closes, cap=2912)
