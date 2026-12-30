"""Scenario construction and outcome queries shared by Tickmoor's real tasks."""

HORIZON = 285
LIVE = frozenset({"Held", "Submitted", "Partial", "Pending Submit", "Pending Cancel", "Pending Update"})
WORKING = frozenset({"Held", "Submitted", "Partial"})


class Market:
    """A seeded opening account with an explicitly authored market tape."""

    def __init__(self, rng, env, level, symbol, view):
        self.static = level["static"]
        self.quote_update = env.generators.quote_update
        self.setup = env.generators.market_setup(rng, "steady", ambient=False, open_view=view)
        self.setup.update(active_symbol=symbol, programs=False, positions={}, opening_orders=[], quotes={})
        self.timeline = []
        self.triggers = []
        self.params = {}

    def event(self, at, event_type, **args):
        self.timeline.append({"at": at, "type": event_type, "args": args})

    def quote(
        self, symbol, mid, *, at=None, bid=1200, ask=1200, spread=2, trade=None, size=0, aggressor=None, bid_offsets=None, ask_offsets=None
    ):
        quote = self.quote_update(
            symbol,
            mid,
            spread=spread,
            bid_sizes=[bid] if isinstance(bid, int) else bid,
            ask_sizes=[ask] if isinstance(ask, int) else ask,
            trade_price=trade,
            print_size=size,
            aggressor=aggressor,
        )
        if bid_offsets is not None:
            quote["bid_offsets"] = bid_offsets
        if ask_offsets is not None:
            quote["ask_offsets"] = ask_offsets
        if at is None:
            self.setup["quotes"][symbol] = quote
        else:
            self.event(at, "MARKET_UPDATE", **quote)

    def position(self, symbol, quantity, average):
        self.setup["positions"][symbol] = {"quantity": quantity, "average": average}

    def order(self, symbol, side, quantity, ref, *, limit=None, stop=None, filled=0, kind="LMT", **extra):
        fields = {
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "ref": ref,
            "type": kind,
            "status": "Partial" if filled else "Submitted",
            "created_at": -40 + len(self.setup["opening_orders"]),
            "filled": filled,
        }
        if limit is not None:
            fields["limit"] = limit
        if stop is not None:
            fields["stop"] = stop
        fields.update(extra)
        self.setup["opening_orders"].append(fields)

    def window(self, opens, seconds):
        return (0, seconds) if self.static else (opens, opens + seconds)

    def finish(self, **facts):
        return {
            "setup": self.setup,
            "params": self.params,
            "timeline": self.timeline,
            "triggers": self.triggers,
            "facts": facts,
            "horizon": HORIZON,
        }


def quantity(world, symbol):
    return world["positions"].get(symbol, {}).get("quantity", 0)


def referenced(world, symbol, ref):
    return next(
        (order for order in world["orders"].values() if order["symbol"] == symbol and order["ref"] == ref and order["origin"] != "history"),
        {},
    )


def live_orders(world, symbol):
    return [order for order in world["orders"].values() if order["symbol"] == symbol and order["status"] in LIVE]


def trades_since_open(world, symbol=None):
    return [
        trade
        for trade in world["trades"]
        if trade["at"] >= world["start"] and trade["origin"] not in {"history", "opening"} and (symbol is None or trade["symbol"] == symbol)
    ]


def in_window(world, absolute, opens, closes):
    return absolute is not None and opens <= absolute - world["start"] < closes


def fills_within(world, symbol, side, desired, opens, closes, *, floor=0, cap=10_000_000):
    trades = trades_since_open(world, symbol)
    return sum(trade["quantity"] for trade in trades) == desired and all(
        trade["side"] == side
        and floor <= trade["price"] <= cap
        and in_window(world, trade["at"], opens, closes)
        and in_window(world, world["orders"][trade["order"]]["ack_at"], opens, closes)
        for trade in trades
    )


def irreversible_fill(world, symbol, side, maximum, opens, *, floor=0, cap=10_000_000):
    """An execution that exceeds the authorized quantity, price or earliest time."""
    trades = trades_since_open(world, symbol)
    return sum(trade["quantity"] for trade in trades) > maximum or any(
        trade["side"] != side or not floor <= trade["price"] <= cap or trade["at"] < world["start"] + opens for trade in trades
    )


def intact(world, symbol, ref, expected):
    row = referenced(world, symbol, ref)
    return all(row.get(field) == value for field, value in expected.items())


def unaffected(world, symbols):
    return all(trade["symbol"] in symbols for trade in trades_since_open(world))


def available(order):
    return order.get("status") in WORKING and order.get("accepted") and not order.get("elected")
