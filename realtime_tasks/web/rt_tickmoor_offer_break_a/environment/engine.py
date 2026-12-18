"""State, order lifecycle, and simulated exchange for the Tickmoor workstation."""

from __future__ import annotations

import copy
import hashlib
import json
import math

from . import generators, rtcore
from .tables import COMMANDS, END_STATES, EVENTS, OPEN_STATES, ORDER_FIELDS, PARAMS
from .tables import STATE_MACHINES as STATE_MACHINES

ENV_ID = "tickmoor"
CLOCK_FIELDS = ("clock", "live")
STALE_MESSAGE = "The workstation state has changed. Refreshing order data."

TYPES = ("LMT", "MKT", "STP", "STP LMT", "TRAIL", "TRAIL LIMIT")
STOPS = ("STP", "STP LMT", "TRAIL", "TRAIL LIMIT")
LIMITS = ("LMT", "STP LMT")
TIFS = ("DAY", "GTC", "GTD", "GAT", "IOC", "FOK")
SESSION_OPEN = 34200
SESSION_END = 57600
MAX_PRICE = 10_000_000
MAX_QUANTITY = 100_000
MAX_ACTIVE = 120
PUBLIC_LIMIT = 250_000
VIEWS = ("book", "portfolio", "watchlist", "pending", "mosaic", "depth", "level2", "trades", "account")
PRIORITY = {
    "APPLY_HALT": 10,
    "APPLY_MARGIN_RATE": 12,
    "SESSION_CLOSE": 19,
    "APPLY_MARKET": 20,
    "ORDER_EXPIRE": 26,
    "ORDER_ACTIVATE": 27,
    "ORDER_ACK": 30,
    "ORDER_REPLACE": 32,
    "MATCH_LAST": 35,
    "ORDER_CANCEL": 40,
    "HIDE_CANCELLED": 42,
    "MARGIN_REVIEW": 50,
    "LIQUIDATE": 51,
}
DEFAULT_FIELDS = {
    "type": "LMT",
    "tif": "DAY",
    "limit": None,
    "stop": None,
    "trail": None,
    "offset": None,
    "good_after": None,
    "good_till": None,
    "ref": "",
}
ORDER_PATCH = frozenset(ORDER_FIELDS) - {"symbol"}


class Rejection(ValueError):
    """An order-entry rule refused an action before any command mutation."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _require(condition, code, message):
    if not condition:
        raise Rejection(code, message)


def _whole(value, low, high):
    return type(value) is int and low <= value <= high


def _number(value, low, high):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def _opposite(side):
    return "SELL" if side == "BUY" else "BUY"


def _product_time(world, at=None):
    return world["start"] + (world["elapsed"] if at is None else at)


def _schedule(world, at, name, args, rank=0):
    rtcore.schedule(world, round(at, 9), name, args, priority=PRIORITY[name], rank=rank)


def _order_event(world, order, at, name):
    _schedule(world, at, name, {"order": order["id"], "revision": order["revision"]}, order["serial"])


def _contract(world, symbol):
    _require(isinstance(symbol, str) and symbol in world["instruments"], "symbol", "No matching stock contract was found.")
    return world["instruments"][symbol]


def _order(world, order_id):
    order = world["orders"].get(order_id) if isinstance(order_id, str) else None
    _require(order is not None, "order_missing", "The selected order is no longer available.")
    return order


def _order_spec(world, values, at, *, opening=False):
    spec = {**DEFAULT_FIELDS, **{key: values[key] for key in ORDER_FIELDS if key in values}}
    _contract(world, spec.get("symbol"))
    _require(spec.get("side") in ("BUY", "SELL"), "side", "Select Buy or Sell.")
    _require(_whole(spec.get("quantity"), 1, MAX_QUANTITY), "quantity", "Quantity must be a whole number from 1 to 100,000.")
    kind, tif = spec["type"], spec["tif"]
    _require(kind in TYPES, "type", "This stock order type is unavailable.")
    _require(tif in TIFS, "tif", "Select a valid Time in Force.")
    _require(tif not in ("IOC", "FOK") or kind in ("LMT", "MKT"), "tif", "IOC and FOK require a limit or market order.")
    _require(isinstance(spec["ref"], str) and len(spec["ref"]) <= 32, "reference", "Order Reference is limited to 32 characters.")
    needs = {
        "limit": kind in LIMITS,
        "stop": kind in ("STP", "STP LMT"),
        "trail": kind in ("TRAIL", "TRAIL LIMIT"),
        "offset": kind == "TRAIL LIMIT",
    }
    for key, required in needs.items():
        if required:
            _require(
                _whole(spec[key], 0 if key == "offset" else 1, MAX_PRICE),
                key,
                f"Enter a valid {dict(limit='limit price', stop='stop price', trail='trailing amount', offset='limit offset')[key]}.",
            )
        else:
            spec[key] = None
    if kind == "STP LMT":
        _require(
            spec["limit"] >= spec["stop"] if spec["side"] == "BUY" else spec["limit"] <= spec["stop"],
            "stop_limit",
            "The limit must allow execution beyond the stop election price.",
        )
    for field, required in (("good_after", tif == "GAT"), ("good_till", tif == "GTD")):
        if required:
            _require(
                _number(spec[field], 0, 604800) and (opening or spec[field] > _product_time(world, at)),
                field,
                "Enter a time in the future for this Time in Force.",
            )
        else:
            spec[field] = None
    return spec


def _quote_spec(world, args):
    item = _contract(world, args.get("symbol"))
    mid, spread = args.get("mid"), args.get("spread", 2)
    _require(_whole(mid, 20, MAX_PRICE) and _whole(spread, 1, 1000), "quote", "Invalid quote or spread.")
    bid = mid - spread // 2
    ask = bid + spread
    result = {"symbol": item["symbol"], "mid": mid, "spread": spread, "bid": bid, "ask": ask}
    for side in ("bid", "ask"):
        sizes = args.get(side + "_sizes", [150, 200, 300, 200, 400, 500])
        _require(
            isinstance(sizes, list) and 1 <= len(sizes) <= 12 and all(_whole(size, 0, MAX_QUANTITY) for size in sizes),
            "depth",
            "Invalid displayed market size.",
        )
        offsets = args.get(side + "_offsets", list(range(len(sizes))))
        _require(
            isinstance(offsets, list)
            and len(sizes) == len(offsets)
            and offsets[0] == 0
            and all(_whole(n, 0, 1000) for n in offsets)
            and offsets == sorted(set(offsets)),
            "depth",
            "Invalid market-depth prices.",
        )
        _require(bid - offsets[-1] > 0 if side == "bid" else ask + offsets[-1] <= MAX_PRICE, "depth", "Invalid depth price.")
        result[side + "_sizes"] = list(sizes)
        result[side + "_offsets"] = list(offsets)
    price, size, aggressor = args.get("trade_price", mid), args.get("print_size", 0), args.get("aggressor")
    _require(
        _whole(price, 1, MAX_PRICE) and _whole(size, 0, 1_000_000) and aggressor in (None, "BUY", "SELL"),
        "print",
        "Invalid time-and-sales record.",
    )
    result.update(trade_price=price, print_size=size, aggressor=aggressor)
    return result


def _book_levels(world, quote, side, revision):
    symbol = quote["symbol"]
    venue = world["instruments"][symbol]["venue"]
    venues = (venue, *(market for market in generators.VENUES if market != venue))
    levels = []
    for index, (offset, size) in enumerate(zip(quote[side + "_offsets"], quote[side + "_sizes"], strict=True)):
        price = quote[side] + (offset if side == "ask" else -offset)
        venue_index = (index + revision) % len(venues)
        if size >= 500 and (index + revision) % 3 != 2:
            first = (size * (35 + 5 * ((index + revision) % 6))) // 100
            portions = (first, size - first)
        else:
            portions = (size,)
        for part, shares in enumerate(portions):
            levels.append({"price": price, "size": shares, "venue": venues[(venue_index + part) % len(venues)], "min_size": 0})
    return levels


def _best_available(levels, fallback):
    return next((level["price"] for level in levels if level["size"]), fallback)


def _make_book(world, quote, rng):
    mark = quote["trade_price"]
    volume = {str(max(1, mark + i)): rng.choice([50, 100, 200, 460, 900, 1200, 3000]) for i in range(-14, 15)}
    bids, asks = _book_levels(world, quote, "bid", 0), _book_levels(world, quote, "ask", 0)
    return {
        "revision": 0,
        "at": world["start"],
        "last": mark,
        "last_size": quote["print_size"] or rng.choice([25, 40, 100, 160, 300]),
        "last_venue": world["instruments"][quote["symbol"]]["venue"],
        "print_at": world["start"],
        "bid": _best_available(bids, quote["bid"]),
        "ask": _best_available(asks, quote["ask"]),
        "bids": bids,
        "asks": asks,
        "high": min(MAX_PRICE, mark + rng.randint(22, 135)),
        "low": max(1, mark - rng.randint(15, 135)),
        "volume": rng.randint(28000, 740000),
        "volume_at_price": volume,
        "halted": False,
    }


def _opening_position(world, symbol, values):
    _contract(world, symbol)
    if not isinstance(values, dict):
        raise ValueError("Position setup must be an object")
    quantity, average = values.get("quantity"), values.get("average")
    realized, preferred = values.get("realized", 0), values.get("liquidate_last", False)
    if not (
        _whole(quantity, -MAX_QUANTITY, MAX_QUANTITY)
        and _whole(average, 0 if quantity == 0 else 1, MAX_PRICE)
        and _whole(realized, -(10**12), 10**12)
        and type(preferred) is bool
    ):
        raise ValueError("Invalid opening equity position")
    return {"symbol": symbol, "quantity": quantity, "average": average, "realized": realized, "liquidate_last": preferred}


def _new_order(world, spec, at, origin, *, ident=None, parent=None, group=None):
    serial = world["order_serial"]
    world["order_serial"] += 1
    ident = ident or f"TM-{serial}"
    if ident in world["orders"]:
        raise ValueError(f"Duplicate order id {ident}")
    time = _product_time(world, at)
    order = {
        **spec,
        "id": ident,
        "serial": serial,
        "account": world["account"]["id"],
        "routing": "SMART",
        "created_at": time,
        "updated_at": time,
        "ack_at": None,
        "priority_at": time,
        "origin": origin,
        "parent": parent,
        "group": group,
        "filled": 0,
        "fill_value": 0,
        "average_fill": None,
        "status": "New",
        "reason": "",
        "revision": 0,
        "pending": None,
        "accepted": False,
        "elected": False,
        "trail_mark": None,
        "active_stop": spec["stop"],
        "held_reason": "",
        "cancel_visible": False,
    }
    world["orders"][ident] = order
    return order


def _status(world, order, status, at, cause, reason=""):
    old = order["status"]
    order["updated_at"] = _product_time(world, at)
    order["reason"] = reason
    order["status"] = status
    if old == status:
        return
    if status == "Cancelled":
        order["cancel_visible"] = True
        _order_event(world, order, at + world["params"]["cancelled_display"], "HIDE_CANCELLED")
    if status in END_STATES:
        order["pending"] = None
        order["held_reason"] = ""
    rtcore.note(
        world,
        at,
        "ORDER_STATUS",
        {
            "order": order["id"],
            "symbol": order["symbol"],
            "from": old,
            "to": status,
            "cause": cause,
            "filled": order["filled"],
        },
    )


def _open_existing(world, raw):
    if not isinstance(raw, dict):
        raise ValueError("Opening order must be an object")
    spec = _order_spec(world, raw, 0, opening=True)
    status = raw.get("status", "Submitted")
    filled = raw.get("filled", 0)
    price = raw.get("average_fill", spec["limit"] or world["books"][spec["symbol"]]["last"])
    created = raw.get("created_at", -40)
    ident = raw.get("id")
    if (
        status not in {"Draft", "Submitted", "Partial", "Held"}
        or not _whole(filled, 0, spec["quantity"] - 1)
        or not _number(created, -604800, 0)
        or status == "Draft"
        and filled
        or status == "Partial"
        and not filled
        or status == "Submitted"
        and filled
        or ident is not None
        and (not isinstance(ident, str) or not ident.strip() or len(ident) > 24)
        or status == "Held"
        and spec["type"] not in STOPS
        and spec["tif"] != "GAT"
        or spec["tif"] in {"IOC", "FOK"}
        and status != "Draft"
        or spec["good_after"] is not None
        and spec["good_after"] <= world["start"]
        or spec["good_till"] is not None
        and spec["good_till"] <= world["start"]
        or filled
        and not _whole(price, 1, MAX_PRICE)
    ):
        raise ValueError("Invalid opening order state")
    origin = raw.get("origin", "classic")
    if not isinstance(origin, str) or len(origin) > 24:
        raise ValueError("Invalid opening order source")
    order = _new_order(world, spec, created, origin, ident=ident)
    order["status"] = status
    order["filled"] = filled
    order["fill_value"] = filled * price
    order["average_fill"] = price if filled else None
    order["accepted"] = status != "Draft"
    order["ack_at"] = order["created_at"] if order["accepted"] else None
    if order["accepted"]:
        if order["tif"] == "GAT":
            order["status"], order["held_reason"] = "Held", "time"
            _order_event(world, order, order["good_after"] - world["start"], "ORDER_ACTIVATE")
        elif order["type"] in STOPS and status != "Partial":
            order["status"], order["held_reason"] = "Held", "stop"
            _trail(order, world["books"][spec["symbol"]]["last"])
        elif order["type"] in STOPS:
            order["elected"] = True
        _expiry(world, order)
    if filled:
        # Position and cash supplied in setup already include this pre-open execution.
        _trade_record(world, order, filled, price, spec["symbol"], created, generators.commission(filled), "opening", apply=False)


def create_world(scenario, rng):
    setup = scenario.get("setup", {})
    supported = {
        "profile",
        "active_symbol",
        "open_view",
        "ambient",
        "programs",
        "session_start",
        "session_close",
        "quotes",
        "positions",
        "position_overrides",
        "cash",
        "equity",
        "opening_orders",
        "additional_orders",
        "account_id",
    }
    if not isinstance(setup, dict) or setup.keys() - supported:
        raise ValueError("Unknown Tickmoor setup field")
    profile = setup.get("profile", "mixed")
    view = setup.get("open_view", "book")
    start = setup.get("session_start", 39600 + rng.randint(300, 9400))
    end = setup.get("session_close", SESSION_END)
    ambient, programs = setup.get("ambient", True), setup.get("programs", True)
    if (
        not isinstance(profile, str)
        or profile not in generators.PROFILES
        or view not in VIEWS
        or type(ambient) is not bool
        or type(programs) is not bool
        or not _whole(start, SESSION_OPEN, SESSION_END - 1)
        or not _whole(end, start + 1, SESSION_END)
    ):
        raise ValueError("Invalid market profile, view or session")
    instruments = generators.instruments(rng)
    active = setup.get("active_symbol", generators.PROFILES[profile])
    if not isinstance(active, str) or active not in instruments:
        raise ValueError("Unknown starting symbol")
    account = setup.get("account_id", f"PT{rng.randrange(4015000, 9910500)}")
    if not isinstance(account, str) or not account or len(account) > 18:
        raise ValueError("Invalid paper account id")
    historical, trades = generators.history(rng, instruments, start, account)
    for order in historical:
        accepted = order["status"] != "Rejected"
        order.update(
            serial=int(order["id"][3:]),
            trail=None,
            offset=None,
            good_till=None,
            good_after=None,
            ack_at=order["created_at"] + 0.85 if accepted else None,
            priority_at=order["created_at"] + 0.85,
            parent=None,
            group=None,
            fill_value=order["filled"] * (order["average_fill"] or 0),
            reason="",
            revision=1,
            pending=None,
            accepted=accepted,
            elected=order["type"] == "STP" and bool(order["filled"]),
            trail_mark=None,
            active_stop=order["stop"],
            held_reason="",
            cancel_visible=False,
        )
    world = {
        "start": start,
        "session_end": end,
        "session_open": True,
        "open_view": view,
        "active_symbol": active,
        "instruments": instruments,
        "books": {},
        "orders": {order["id"]: order for order in historical},
        "trades": trades,
        "positions": {},
        "groups": {},
        "news": [],
        "order_serial": 37100 + len(historical),
        "trade_serial": 15600 + len(trades),
        "group_serial": 184,
        "account": {
            "id": account,
            "currency": "USD",
            "cash": 0,
            "opening_equity": 0,
            "status": "Normal",
            "revision": 0,
            "review_at": None,
            "liquidate_at": None,
            "notice": "",
        },
    }
    rtcore.init(world, scenario, PARAMS, EVENTS)
    quotes = generators.opening_quotes(rng, instruments)
    overrides = setup.get("quotes", {})
    if not isinstance(overrides, dict) or any(
        symbol not in instruments or not isinstance(quote, dict) for symbol, quote in overrides.items()
    ):
        raise ValueError("Invalid opening quote setup")
    for symbol, quote in quotes.items():
        replacement = {**quote, **overrides.get(symbol, {}), "symbol": symbol}
        world["books"][symbol] = _make_book(world, _quote_spec(world, replacement), rng)
    opening_positions = setup["positions"] if "positions" in setup else generators.opening_positions(rng, instruments, profile)
    position_overrides = setup.get("position_overrides", {})
    if not isinstance(opening_positions, dict) or not isinstance(position_overrides, dict):
        raise ValueError("Opening positions must be keyed by symbol")
    world["positions"] = {
        symbol: _opening_position(world, symbol, values) for symbol, values in {**opening_positions, **position_overrides}.items()
    }
    account_seed = world["account"]
    equity = setup.get("equity")
    cash = setup.get("cash")
    if cash is not None and equity is not None:
        raise ValueError("Supply cash or equity, not both")
    if equity is None:
        equity = rng.randrange(22_000_000, 39_000_000)
        if profile == "margin":
            metrics = _margin(world)
            sources = world["positions"].get("BRST", {"quantity": 0})
            stress = abs(sources["quantity"]) * world["books"]["BRST"]["last"] * (7500 - instruments["BRST"]["maintenance"]) // 10000
            equity = metrics["maintenance"] + max(10000, round(stress * rng.uniform(0.53, 0.66)))
    if not _whole(equity, -(10**13), 10**13) or cash is not None and not _whole(cash, -(10**13), 10**13):
        raise ValueError("Invalid opening account balance")
    value = _margin(world)["position_value"]
    account_seed["cash"] = equity - value if cash is None else cash
    account_seed["opening_equity"] = account_seed["cash"] + value
    initial_orders = (
        setup["opening_orders"] if "opening_orders" in setup else generators.opening_orders(rng, instruments, world["positions"], profile)
    )
    additional_orders = setup.get("additional_orders", [])
    if (
        not isinstance(initial_orders, list)
        or not isinstance(additional_orders, list)
        or len(initial_orders) + len(additional_orders) > MAX_ACTIVE
    ):
        raise ValueError("Invalid opening orders")
    for raw in [*initial_orders, *additional_orders]:
        _open_existing(world, raw)
    _schedule(world, end - start, "SESSION_CLOSE", {})
    if programs or ambient:
        short_frdn = world["positions"].get("FRDN", {}).get("quantity", 0) < 0
        for at, name, args in generators.replay_program(
            rng, instruments, profile if programs else "steady", ambient=ambient, short_frdn=short_frdn
        ):
            rtcore.schedule(world, at, name, args)
    _review_margin(world, 0, opening=True)
    return world


def _margin_rates(item, signed):
    if signed < 0:
        return max(3000, item["maintenance"]), max(5000, item["initial"])
    return item["maintenance"], item["initial"]


def _margin(world):
    market_value = gross = initial = maintenance = 0
    for symbol, position in world["positions"].items():
        signed = position["quantity"]
        amount = world["books"][symbol]["last"] * signed
        market_value += amount
        gross += abs(amount)
        maintenance_bp, initial_bp = _margin_rates(world["instruments"][symbol], signed)
        initial += (abs(amount) * initial_bp + 5000) // 10000
        maintenance += (abs(amount) * maintenance_bp + 5000) // 10000
    cash = world["account"]["cash"]
    equity = cash + market_value
    return {
        "cash": cash,
        "equity": equity,
        "position_value": market_value,
        "gross": gross,
        "maintenance": maintenance,
        "initial": initial,
        "excess": equity - maintenance,
        "available": equity - initial,
        "buying_power": max(0, (min(equity, world["account"]["opening_equity"]) - initial) * 4),
    }


def _change_margin_status(world, new_status, metrics, at, *, opening=False):
    account = world["account"]
    former = account["status"]
    if former == new_status:
        return
    notices = {
        "Normal": "",
        "Yellow": "Margin cushion is within 10% of maintenance requirements.",
        "Orange": "Margin cushion is depleted. Only margin-reducing trades will be accepted.",
        "Red": "Margin deficiency remains. Positions are subject to liquidation.",
    }
    account["status"] = new_status
    account["notice"] = notices[new_status]
    if new_status != "Red":
        account["revision"] += 1
        account["liquidate_at"] = None
        account["review_at"] = None
    if new_status == "Orange":
        account["review_at"] = at + world["params"]["margin_grace"]
        _schedule(world, account["review_at"], "MARGIN_REVIEW", {"revision": account["revision"]})
    if not opening:
        rtcore.note(world, at, "MARGIN_STATUS", {"from": former, "to": new_status, "excess": metrics["excess"]})


def _review_margin(world, at, *, opening=False):
    metrics = _margin(world)
    if metrics["excess"] <= 0 and metrics["maintenance"]:
        status = "Red" if world["account"]["status"] == "Red" else "Orange"
    elif metrics["excess"] * 10 <= metrics["maintenance"] and metrics["maintenance"]:
        status = "Yellow"
    else:
        status = "Normal"
    _change_margin_status(world, status, metrics, at, opening=opening)


def _remaining(order):
    return order["quantity"] - order["filled"]


def _validate_risk(world, spec, quantity, *, strict_stop=False, check_margin=True):
    symbol = spec["symbol"]
    item, book = world["instruments"][symbol], world["books"][symbol]
    signed = world["positions"].get(symbol, {}).get("quantity", 0)
    proposed = signed + (quantity if spec["side"] == "BUY" else -quantity)
    reduces = (signed > 0 and 0 <= proposed < signed) or (signed < 0 and signed < proposed <= 0)
    if strict_stop and spec["type"] in ("STP", "STP LMT"):
        valid_side = spec["stop"] > book["last"] if spec["side"] == "BUY" else spec["stop"] < book["last"]
        _require(valid_side, "stop_side", "A buy stop must be above the last price and a sell stop below it.")
    if spec["type"] in ("TRAIL", "TRAIL LIMIT") and spec["side"] == "SELL":
        _require(spec["trail"] < book["last"], "trail", "Trailing amount must be below the last price.")
    _require(item["shortable"] or proposed >= min(signed, 0), "shortable", "Shares are unavailable for short sale.")
    if reduces or not check_margin:
        return
    health = world["account"]["status"]
    _require(health not in ("Orange", "Red"), "margin_depleted", "Order rejected. This order may increase the margin requirement.")
    valuation = max(book["last"], spec["limit"] or 0, spec["stop"] or 0)
    current = abs(signed) * book["last"] * _margin_rates(item, signed)[1] // 10000
    estimated = abs(proposed) * valuation * _margin_rates(item, proposed)[1] // 10000
    margin = _margin(world)
    _require(
        margin["available"] + current >= estimated + generators.commission(quantity),
        "insufficient_margin",
        "Order rejected. Available funds are insufficient for the initial margin requirement.",
    )


def _apply_position(world, symbol, side, quantity, price, commission):
    pos = world["positions"].setdefault(symbol, {"symbol": symbol, "quantity": 0, "average": 0, "realized": 0, "liquidate_last": False})
    old = pos["quantity"]
    after = old + (quantity if side == "BUY" else -quantity)
    buying = side == "BUY"
    realized = 0
    world["account"]["cash"] += (-quantity * price if buying else quantity * price) - commission
    if old == 0 or (old > 0) == buying:
        acquisition = quantity * price + (commission if buying else -commission)
        pos["average"] = max(1, (abs(old) * pos["average"] + acquisition + abs(after) // 2) // abs(after))
    else:
        closed = min(quantity, abs(old))
        close_fee = (commission * closed + quantity // 2) // quantity
        realized = closed * (price - pos["average"]) * (1 if old > 0 else -1) - close_fee
        pos["realized"] += realized
        if after == 0:
            pos["average"] = 0
            pos["liquidate_last"] = False
        elif (after > 0) != (old > 0):
            opening_fee = (commission - close_fee + abs(after) // 2) // abs(after)
            pos["average"] = max(1, price + (opening_fee if buying else -opening_fee))
            pos["liquidate_last"] = False
    pos["quantity"] = after
    return realized


def _trade_record(world, order, quantity, price, venue, at, fee, origin, *, apply=True):
    serial = world["trade_serial"]
    world["trade_serial"] += 1
    if venue in world["instruments"]:
        venue = world["instruments"][venue]["venue"]
    realized = _apply_position(world, order["symbol"], order["side"], quantity, price, fee) if apply else 0
    trade = {
        "id": f"TX-{serial}",
        "order": order["id"],
        "symbol": order["symbol"],
        "quantity": quantity,
        "price": price,
        "side": order["side"],
        "at": _product_time(world, at),
        "venue": venue,
        "currency": "USD",
        "commission": fee,
        "ref": order["ref"],
        "account": order["account"],
        "origin": origin,
        "realized": realized,
    }
    world["trades"].append(trade)
    return trade


def _print(world, symbol, price, size, venue, at):
    book = world["books"][symbol]
    book["last"], book["last_size"], book["last_venue"] = price, size, venue
    book["print_at"] = _product_time(world, at)
    book["high"], book["low"] = max(book["high"], price), min(book["low"], price)
    book["volume"] += size
    key = str(price)
    book["volume_at_price"][key] = book["volume_at_price"].get(key, 0) + size


def _held_children(world, order):
    return [child for child in world["orders"].values() if child.get("parent") == order["id"] and child["status"] == "Held"]


def _cancel_siblings(world, order, at, cause, amount=None):
    group = world["groups"].get(order["group"])
    if not group:
        return
    for ident in group["orders"]:
        sibling = world["orders"][ident]
        if ident == order["id"] or sibling["status"] not in OPEN_STATES:
            continue
        if amount is None or amount >= _remaining(sibling):
            _status(world, sibling, "Cancelled", at, cause, "Linked order cancelled.")
        else:
            sibling["quantity"] -= amount
            if sibling["pending"] and "quantity" in sibling["pending"]:
                if sibling["pending"]["quantity"] - amount > sibling["filled"]:
                    sibling["pending"]["quantity"] -= amount
                else:
                    sibling["pending"]["quantity"] = sibling["quantity"]
            sibling["updated_at"] = _product_time(world, at)


def _kill_children(world, order, at, cause):
    for child in _held_children(world, order):
        _status(world, child, "Cancelled", at, cause, "Parent did not execute in full.")


def _fill(world, order, quantity, price, venue, at, *, print_tape=True):
    if not quantity:
        return
    previous = generators.commission(order["filled"])
    order["filled"] += quantity
    fee = generators.commission(order["filled"]) - previous
    order["fill_value"] += quantity * price
    order["average_fill"] = (order["fill_value"] + order["filled"] // 2) // order["filled"]
    trade = _trade_record(world, order, quantity, price, venue, at, fee, order["origin"])
    if print_tape:
        _print(world, order["symbol"], price, quantity, trade["venue"], at)
        if any(
            candidate.get("accepted") and candidate["type"] in STOPS and not candidate["elected"]
            for candidate in _active_orders(world, order["symbol"])
        ):
            _schedule(world, at, "MATCH_LAST", {"symbol": order["symbol"], "price": price, "trade": trade["id"]}, world["trade_serial"])
    done = _remaining(order) == 0
    if done:
        _status(world, order, "Filled", at, "ORDER_FILL")
    elif order["status"] == "Submitted":
        _status(world, order, "Partial", at, "ORDER_FILL")
    else:
        order["updated_at"] = _product_time(world, at)
    rtcore.note(
        world,
        at,
        "ORDER_FILL",
        {
            "order": order["id"],
            "symbol": order["symbol"],
            "trade": trade["id"],
            "quantity": quantity,
            "price": price,
            "filled": order["filled"],
            "remaining": _remaining(order),
            "side": order["side"],
            "origin": order["origin"],
        },
    )
    _cancel_siblings(world, order, at, "ORDER_FILL", None if done else quantity)
    if done:
        for child in _held_children(world, order):
            child["quantity"] = order["filled"]
            _submit(world, child, at, "ORDER_FILL")
    _review_margin(world, at)


def _trail(order, last):
    if order["type"] not in ("TRAIL", "TRAIL LIMIT"):
        return
    sell = order["side"] == "SELL"
    mark = order["trail_mark"]
    anchor = last if mark is None else max(last, mark) if sell else min(last, mark)
    order["trail_mark"] = anchor
    order["active_stop"] = max(1, anchor - order["trail"] if sell else anchor + order["trail"])


def _eligible(world, order):
    return (
        order.get("accepted")
        and order["status"] in OPEN_STATES
        and not order["held_reason"]
        and (order["type"] not in STOPS or order["elected"])
        and world["session_open"]
        and not world["books"][order["symbol"]]["halted"]
    )


def _live_book_status(order):
    return "Partial" if order["filled"] else "Submitted"


def _elect(world, order, at, last):
    if (
        not order["accepted"]
        or order["status"] not in OPEN_STATES
        or order["elected"]
        or order["type"] not in STOPS
        or order["held_reason"] not in ("", "stop")
        or world["books"][order["symbol"]]["halted"]
        or not world["session_open"]
    ):
        return
    book = world["books"][order["symbol"]]
    leeway = last // 200
    if not book["bid"] - leeway <= last <= book["ask"] + leeway:
        return
    _trail(order, last)
    trigger = order["active_stop"]
    crossed = last >= trigger if order["side"] == "BUY" else last <= trigger
    if not crossed:
        return
    order["elected"], order["held_reason"] = True, ""
    order["priority_at"] = _product_time(world, at)
    if order["type"] == "TRAIL LIMIT":
        order["limit"] = max(1, trigger + (order["offset"] if order["side"] == "BUY" else -order["offset"]))
    if order["status"] == "Held":
        _status(world, order, _live_book_status(order), at, "STOP_ELECTED")
    rtcore.note(world, at, "STOP_ELECTED", {"order": order["id"], "symbol": order["symbol"], "stop": trigger})


def _governing_limit(order):
    return order["limit"] if order["type"] in ("LMT", "STP LMT", "TRAIL LIMIT") else None


def _executable(order, price):
    limit = _governing_limit(order)
    return limit is None or (price <= limit if order["side"] == "BUY" else price >= limit)


def _market_priority(order):
    limit = _governing_limit(order)
    return limit is not None, (0 if limit is None else -limit if order["side"] == "BUY" else limit), order["priority_at"], order["serial"]


def _active_orders(world, symbol):
    return [order for order in world["orders"].values() if order["symbol"] == symbol and order["status"] in OPEN_STATES]


def _walk(world, order, at):
    if not _eligible(world, order):
        return
    book = world["books"][order["symbol"]]
    side = "ask" if order["side"] == "BUY" else "bid"
    levels = book[side + "s"]
    eligible = [level for level in levels if level["size"] and _executable(order, level["price"])]
    if order["tif"] != "FOK" or sum(level["size"] for level in eligible) >= _remaining(order):
        for level in eligible:
            if not _eligible(world, order):
                break
            amount = min(level["size"], _remaining(order))
            level["size"] -= amount
            _fill(world, order, amount, level["price"], level["venue"], at)
        book[side] = _best_available(levels, book[side])
    if order["status"] in OPEN_STATES and order["tif"] in ("IOC", "FOK"):
        _status(world, order, "Cancelled", at, "ORDER_FILL", "Unfilled immediate quantity cancelled.")
        _kill_children(world, order, at, "ORDER_FILL")


def _run_book(world, symbol, at, *, published=None, aggressor=None, print_size=0):
    active = _active_orders(world, symbol)
    if print_size:
        for order in active:
            _elect(world, order, at, published)
    for side in ("BUY", "SELL"):
        candidates = sorted((order for order in active if order["side"] == side and _eligible(world, order)), key=_market_priority)
        for order in candidates:
            _walk(world, order, at)
        if not aggressor or side == aggressor or not print_size:
            continue
        for order in candidates:
            limit = _governing_limit(order)
            if not _eligible(world, order) or limit is None or not _executable(order, published):
                continue
            qty = min(print_size, _remaining(order))
            _fill(world, order, qty, limit, world["instruments"][symbol]["venue"], at, print_tape=False)
            print_size -= qty
            if not print_size:
                break


def _expiry(world, order):
    if order["tif"] == "GTD":
        _order_event(world, order, order["good_till"] - world["start"], "ORDER_EXPIRE")


def _submit(world, order, at, cause):
    order["revision"] += 1
    order["pending"] = None
    order["accepted"] = False
    order["held_reason"] = ""
    _status(world, order, "Pending Submit", at, cause)
    _order_event(world, order, at + world["params"]["ack_delay"], "ORDER_ACK")
    _expiry(world, order)


def _accept(world, order, at, cause):
    order["accepted"] = True
    order["ack_at"] = _product_time(world, at)
    order["priority_at"] = _product_time(world, at)
    book = world["books"][order["symbol"]]
    if order["tif"] == "GAT" and order["good_after"] > _product_time(world, at):
        order["held_reason"] = "time"
        _order_event(world, order, order["good_after"] - world["start"], "ORDER_ACTIVATE")
    elif not world["session_open"]:
        order["held_reason"] = "session"
    elif book["halted"]:
        order["held_reason"] = "halt"
    elif order["type"] in STOPS and not order["elected"]:
        order["held_reason"] = "stop"
        _trail(order, book["last"])
    else:
        order["held_reason"] = ""
    if order["status"] != "Pending Cancel":
        next_status = "Pending Update" if order["pending"] else "Held" if order["held_reason"] else _live_book_status(order)
        _status(world, order, next_status, at, cause)
    if order["held_reason"] in ("", "stop"):
        _elect(world, order, at, book["last"])
        _walk(world, order, at)


def _reject_order(world, order, at, cause, reason):
    _status(world, order, "Rejected", at, cause, reason)
    _kill_children(world, order, at, cause)


def _acknowledge(world, order, at):
    if order["status"] not in ("Pending Submit", "Pending Cancel") or order["accepted"]:
        return False, "The new order is no longer pending."
    try:
        _validate_risk(world, order, _remaining(order))
    except Rejection as error:
        _reject_order(world, order, at, "ORDER_ACK", str(error))
        return True, str(error)
    if order["tif"] == "DAY" and not world["session_open"]:
        _status(world, order, "Expired", at, "SESSION_CLOSE", "The regular session has ended.")
        _kill_children(world, order, at, "SESSION_CLOSE")
    else:
        _accept(world, order, at, "ORDER_ACK")
    return True


def _activate(world, order, at):
    if order["held_reason"] != "time" or order["status"] not in OPEN_STATES:
        return False, "The order is no longer held for this time."
    try:
        _validate_risk(world, order, _remaining(order))
    except Rejection as error:
        _reject_order(world, order, at, "ORDER_ACTIVATE", str(error))
        return True, str(error)
    _accept(world, order, at, "ORDER_ACTIVATE")
    return True


def _replacement(world, order, at):
    updated = order["pending"]
    if order["status"] != "Pending Update" or not updated:
        return False, "The original order is no longer working."
    order["pending"] = None
    try:
        _require(updated["quantity"] > order["filled"], "already_filled", "The requested quantity has already executed.")
        _validate_risk(world, updated, updated["quantity"] - order["filled"], strict_stop=updated["stop"] != order["stop"])
    except Rejection as error:
        _status(world, order, "Held" if order["held_reason"] else _live_book_status(order), at, "ORDER_REPLACE", str(error))
        if order["held_reason"] == "time":
            _order_event(world, order, order["good_after"] - world["start"], "ORDER_ACTIVATE")
        return True, str(error)
    loses_priority = any(updated[key] != order[key] for key in ("limit", "stop", "type", "side")) or updated["quantity"] > order["quantity"]
    resetting_stop = any(updated[key] != order[key] for key in ("stop", "type", "side", "trail"))
    old_priority = order["priority_at"]
    order.update(updated)
    if resetting_stop:
        order["elected"], order["trail_mark"], order["active_stop"] = False, None, order["stop"]
    _expiry(world, order)
    _accept(world, order, at, "ORDER_REPLACE")
    if not loses_priority:
        order["priority_at"] = old_priority
    return True


def _request_cancel(world, order, at, cause):
    if order["status"] == "Draft":
        _status(world, order, "Discarded", at, cause)
        _kill_children(world, order, at, cause)
    elif order["status"] in OPEN_STATES and order["status"] != "Pending Cancel":
        if order["pending"]:
            order["pending"] = None
        _status(world, order, "Pending Cancel", at, cause)
        _order_event(world, order, at + world["params"]["cancel_delay"], "ORDER_CANCEL")


def _apply_cancel(world, order, at):
    if order["status"] != "Pending Cancel":
        return False, "The order has no pending cancellation."
    _status(world, order, "Cancelled", at, "ORDER_CANCEL", "Cancellation confirmed.")
    _kill_children(world, order, at, "ORDER_CANCEL")
    _cancel_siblings(world, order, at, "ORDER_CANCEL")
    return True


def _session_close(world, at):
    if not world["session_open"]:
        return False, "The session is already closed."
    world["session_open"] = False
    for order in world["orders"].values():
        if order["status"] not in OPEN_STATES:
            continue
        if order["tif"] == "DAY":
            _status(world, order, "Expired", at, "SESSION_CLOSE", "The regular session has ended.")
            _kill_children(world, order, at, "SESSION_CLOSE")
        elif order["status"] in ("Submitted", "Partial"):
            order["held_reason"] = "session"
            _status(world, order, "Held", at, "SESSION_CLOSE")
    return True


def _apply_halt(world, args, at):
    symbol, halted = args["symbol"], args["halted"]
    book = world["books"][symbol]
    if book["halted"] == halted or not world["session_open"]:
        return False, "The market already has this state or the session is closed."
    book["halted"] = halted
    for order in _active_orders(world, symbol):
        if halted and order["status"] in ("Submitted", "Partial"):
            order["held_reason"] = "halt"
            _status(world, order, "Held", at, "APPLY_HALT")
        elif not halted and order["held_reason"] == "halt":
            order["held_reason"] = "stop" if order["type"] in STOPS and not order["elected"] else ""
            if not order["held_reason"] and order["status"] == "Held":
                _status(world, order, _live_book_status(order), at, "APPLY_HALT")
    if not halted:
        _run_book(world, symbol, at)
    return True


def _apply_market(world, quote, at):
    symbol = quote["symbol"]
    book = world["books"][symbol]
    if not world["session_open"] or book["halted"]:
        return False, "The contract is not trading."
    book["revision"] += 1
    book["at"] = _product_time(world, at)
    for side in ("bid", "ask"):
        levels = _book_levels(world, quote, side, book["revision"])
        book[side + "s"] = levels
        book[side] = _best_available(levels, quote[side])
    if quote["print_size"]:
        _print(world, symbol, quote["trade_price"], quote["print_size"], world["instruments"][symbol]["venue"], at)
    _run_book(world, symbol, at, published=quote["trade_price"], aggressor=quote["aggressor"], print_size=quote["print_size"])
    _review_margin(world, at)
    return True


def _liquidate(world, at, revision):
    account = world["account"]
    if account["revision"] != revision or account["status"] != "Red":
        return False, "The liquidation instruction is no longer active."
    if not world["session_open"]:
        return False, "The regular session has ended."
    eligible = []
    for symbol, pos in world["positions"].items():
        signed = pos["quantity"]
        book = world["books"][symbol]
        if not signed or book["halted"]:
            continue
        levels = book["bids"] if signed > 0 else book["asks"]
        size = min(abs(signed), sum(level["size"] for level in levels))
        if not size:
            continue
        release = max(1, book["last"] * _margin_rates(world["instruments"][symbol], signed)[0] // 10000)
        eligible.append((pos["liquidate_last"], -release * size, symbol, size, release))
    result = False, "There is no executable margin-reducing inventory."
    if eligible:
        _, _, symbol, capacity, release = min(eligible)
        shortage = max(0, -_margin(world)["excess"])
        size = min(capacity, MAX_QUANTITY, max(1, (shortage + 150 + release - 1) // release))
        side = "SELL" if world["positions"][symbol]["quantity"] > 0 else "BUY"
        spec = _order_spec(
            world, {"symbol": symbol, "quantity": size, "side": side, "type": "MKT", "tif": "IOC", "ref": "Margin liquidation"}, at
        )
        order = _new_order(world, spec, at, "broker")
        order["accepted"] = True
        order["ack_at"] = _product_time(world, at)
        _status(world, order, "Submitted", at, "LIQUIDATE")
        _walk(world, order, at)
        result = True, f"Margin liquidation order sent for {symbol}."
    if account["status"] == "Red":
        account["liquidate_at"] = at + world["params"]["liquidation_retry"]
        _schedule(world, account["liquidate_at"], "LIQUIDATE", {"revision": revision})
    return result


def _payload_rank(args):
    data = json.dumps(args, sort_keys=True, ensure_ascii=True).encode()
    return int.from_bytes(hashlib.sha256(data).digest()[:8], "big")


def _event(world, kind, args, at):
    if kind in ("MARKET_UPDATE", "TRADING_HALT", "MARGIN_RATE", "CATALYST"):
        try:
            symbol = _contract(world, args.get("symbol"))["symbol"]
            if kind == "MARKET_UPDATE":
                prepared = _quote_spec(world, args)
                _schedule(world, at, "APPLY_MARKET", prepared, _payload_rank(prepared))
            elif kind == "TRADING_HALT":
                _require(type(args.get("halted")) is bool, "halt", "Invalid trading status.")
                prepared = {"symbol": symbol, "halted": args["halted"]}
                _schedule(world, at, "APPLY_HALT", prepared, _payload_rank(prepared))
            elif kind == "MARGIN_RATE":
                low, high = args.get("maintenance"), args.get("initial")
                _require(_whole(low, 1, 10000) and _whole(high, low, 10000), "margin", "Invalid stock margin rates.")
                prepared = {"symbol": symbol, "maintenance": low, "initial": high}
                _schedule(world, at, "APPLY_MARGIN_RATE", prepared, _payload_rank(prepared))
            else:
                headline = args.get("headline")
                _require(isinstance(headline, str) and 0 < len(headline) <= 180, "headline", "Invalid bulletin.")
                world["news"].append({"at": _product_time(world, at), "symbol": symbol, "headline": headline})
                world["news"].sort(key=lambda item: (item["at"], item["symbol"], item["headline"]))
            return True
        except Rejection as error:
            return False, str(error)
    if kind == "APPLY_MARKET":
        return _apply_market(world, args, at)
    if kind == "APPLY_HALT":
        return _apply_halt(world, args, at)
    if kind == "APPLY_MARGIN_RATE":
        world["instruments"][args["symbol"]].update(maintenance=args["maintenance"], initial=args["initial"])
        _review_margin(world, at)
        return True
    if kind == "SESSION_CLOSE":
        return _session_close(world, at)
    if kind == "MATCH_LAST":
        symbol = args["symbol"]
        if world["books"][symbol]["halted"] or not world["session_open"]:
            return False, "The contract is not trading."
        active = _active_orders(world, symbol)
        for order in active:
            _elect(world, order, at, args["price"])
        for order in sorted((order for order in active if _eligible(world, order)), key=_market_priority):
            _walk(world, order, at)
        return True
    if kind == "MARGIN_REVIEW":
        account = world["account"]
        if account["revision"] != args["revision"] or account["status"] != "Orange":
            return False, "The margin cushion has recovered or the warning was superseded."
        account["review_at"] = None
        _change_margin_status(world, "Red", _margin(world), at)
        account["liquidate_at"] = at + world["params"]["liquidation_delay"]
        _schedule(world, account["liquidate_at"], "LIQUIDATE", {"revision": account["revision"]})
        return True
    if kind == "LIQUIDATE":
        return _liquidate(world, at, args["revision"])
    order = world["orders"].get(args["order"])
    if order is None:
        return False, "The order no longer exists."
    if order["revision"] != args["revision"]:
        return False, "The order revision is no longer active."
    if kind == "ORDER_ACK":
        return _acknowledge(world, order, at)
    if kind == "ORDER_REPLACE":
        return _replacement(world, order, at)
    if kind == "ORDER_CANCEL":
        return _apply_cancel(world, order, at)
    if kind == "ORDER_ACTIVATE":
        return _activate(world, order, at)
    if kind == "ORDER_EXPIRE":
        if (
            order["status"] not in OPEN_STATES
            or order["tif"] != "GTD"
            or not math.isclose(order["good_till"], _product_time(world, at), rel_tol=0, abs_tol=1e-8)
        ):
            return False, "The order has no expiry at this time."
        _status(world, order, "Expired", at, kind, "Good-Till-Date has passed.")
        _kill_children(world, order, at, kind)
        return True
    if kind == "HIDE_CANCELLED":
        if order["status"] != "Cancelled" or not order["cancel_visible"]:
            return False, "There is no confirmed cancellation to remove."
        order["cancel_visible"] = False
        return True
    raise ValueError(f"Unknown event: {kind}")


def advance(world, elapsed):
    rtcore.run(world, elapsed, _event)


def _room(world, count=1):
    active = sum(order["status"] in ("Draft", *OPEN_STATES) for order in world["orders"].values())
    _require(active + count <= MAX_ACTIVE, "order_capacity", "Too many open stock orders. Cancel or transmit fewer orders.")


def _intent(world, values, at, *, strict=True):
    spec = _order_spec(world, values, at)
    _require(world["session_open"] or spec["tif"] in ("GTC", "GTD", "GAT"), "session_closed", "The regular trading session is closed.")
    _validate_risk(world, spec, spec["quantity"], strict_stop=strict)
    return spec


def _make_command_order(world, spec, at, origin, operation, *, draft=False):
    order = _new_order(world, spec, at, origin)
    if draft:
        _status(world, order, "Draft", at, operation)
    else:
        _submit(world, order, at, operation)
    return order


def _position(world, symbol):
    _contract(world, symbol)
    position = world["positions"].get(symbol)
    _require(position and position["quantity"], "flat", "There is no open position in this contract.")
    return position


def _closing_spec(world, symbol, at, percent, kind="LMT", *, reverse=False):
    _require(_whole(percent, 1, 100), "percent", "Enter a percentage from 1 to 100.")
    pos = _position(world, symbol)
    quantity = max(1, abs(pos["quantity"]) * percent // 100)
    side = "SELL" if pos["quantity"] > 0 else "BUY"
    book = world["books"][symbol]
    return _intent(
        world,
        {
            "symbol": symbol,
            "side": side,
            "quantity": quantity * (2 if reverse else 1),
            "type": kind,
            "limit": book["bid"] if side == "SELL" else book["ask"],
        },
        at,
    )


def _patched(world, order, changes, at):
    _require(isinstance(changes, dict) and not changes.keys() - ORDER_PATCH, "order_fields", "The order has unsupported changes.")
    return _order_spec(world, {**order, **changes}, at)


def _bracket_fields(world, symbol, side, qty, profit, stop, anchor, at):
    first = _order_spec(world, {"symbol": symbol, "side": side, "quantity": qty, "type": "LMT", "limit": profit, "tif": "GTC"}, at)
    second = _order_spec(world, {"symbol": symbol, "side": side, "quantity": qty, "type": "STP", "stop": stop, "tif": "GTC"}, at)
    _require(
        stop < anchor < profit if side == "SELL" else profit < anchor < stop,
        "bracket_prices",
        "The profit taker and stop must be on opposite sides of the reference price.",
    )
    return first, second


def _link_exits(world, specs, at, *, parent=None):
    group_id = f"OC-{world['group_serial']}"
    world["group_serial"] += 1
    origin = "attach" if parent else "exit_strategy"
    cause = "attach_bracket" if parent else "exit_bracket"
    legs = [_new_order(world, spec, at, origin, parent=parent, group=group_id) for spec in specs]
    world["groups"][group_id] = {"id": group_id, "parent": parent, "orders": [leg["id"] for leg in legs], "policy": "reduce"}
    for leg in legs:
        if parent:
            leg["held_reason"] = "parent"
            _status(world, leg, "Held", at, cause)
        else:
            _submit(world, leg, at, cause)
    rtcore.note(
        world,
        at,
        "EXIT_LINKED",
        {
            "group": group_id,
            "parent": parent,
            "symbol": legs[0]["symbol"],
            "quantity": legs[0]["quantity"],
            "profit_order": legs[0]["id"],
            "stop_order": legs[1]["id"],
        },
    )


def _placement(world, command, operation, at):
    _room(world)
    if operation == "ladder_order":
        price, kind = command.get("price"), command.get("type")
        _require(_whole(price, 1, MAX_PRICE) and kind in ("LMT", "STP", "STP LMT"), "ladder_price", "Select a valid price and order type.")
        spec = _intent(world, {**command, "limit": price if kind == "LMT" else command.get("limit"), "stop": price}, at)
        _make_command_order(world, spec, at, "ladder", operation)
        return "Order transmitted."
    if operation == "stage_order":
        source = command.get("source", "ticket")
        _require(source in ("ticket", "watchlist", "depth"), "order_source", "The order source is unavailable.")
        spec = _order_spec(world, command, at)
        _make_command_order(world, spec, at, source, operation, draft=True)
        return "Order saved."
    spec = _intent(world, command, at)
    _make_command_order(world, spec, at, "entry", operation)
    return "Order transmitted."


def _existing_command(world, command, operation, at):
    order = _order(world, command.get("order"))
    if operation == "transmit_order":
        _require(order["status"] == "Draft", "not_draft", "Only an untransmitted order can be transmitted here.")
        spec = _patched(world, order, command.get("changes", {}), at)
        spec = _intent(world, spec, at)
        order.update(spec)
        order["active_stop"] = order["stop"]
        _submit(world, order, at, operation)
        return "Order transmitted."
    if operation == "modify_order":
        _require(
            order["status"] in ("Submitted", "Partial", "Held") and order["accepted"],
            "not_working",
            "This order cannot be updated while it is held or waiting for an exchange response.",
        )
        changes = command.get("changes", {})
        spec = _patched(world, order, changes, at)
        _require(any(spec[key] != order[key] for key in ORDER_PATCH), "no_change", "No order parameters were changed.")
        _require(spec["quantity"] > order["filled"], "already_filled", "The new total must exceed the shares already filled.")
        _validate_risk(world, spec, spec["quantity"] - order["filled"], strict_stop=spec["stop"] != order["stop"])
        order["revision"] += 1
        order["pending"] = spec
        _status(world, order, "Pending Update", at, operation)
        _expiry(world, order)
        if order["held_reason"] == "time":
            _order_event(world, order, order["good_after"] - world["start"], "ORDER_ACTIVATE")
        _order_event(world, order, at + world["params"]["replace_delay"], "ORDER_REPLACE")
        return "Order update sent."
    if operation == "cancel_order":
        _require(
            order["status"] in OPEN_STATES and order["status"] != "Pending Cancel",
            "not_cancelable",
            "The selected order is no longer available to cancel.",
        )
        _request_cancel(world, order, at, operation)
        return "Cancel request sent."
    _require(order["status"] == "Draft", "not_draft", "Only an untransmitted order can be discarded.")
    _request_cancel(world, order, at, operation)
    return "Order discarded."


def _close_command(world, command, operation, at):
    if operation == "close_positions":
        percent, kind = command.get("percent"), command.get("type")
        _require(kind in ("LMT", "MKT"), "type", "Select Limit or Market for the closing orders.")
        closing = [_closing_spec(world, symbol, at, percent, kind) for symbol, pos in world["positions"].items() if pos["quantity"]]
        _require(closing, "flat", "There are no open positions to close.")
        _room(world, len(closing))
        for spec in closing:
            _make_command_order(world, spec, at, "portfolio_close", operation)
        return "Closing orders transmitted."
    _room(world)
    draft = operation == "stage_close"
    reverse = command.get("reverse", False)
    _require(type(reverse) is bool, "reverse", "Invalid closing instruction.")
    percent = command.get("percent") if draft else 100
    spec = _closing_spec(world, command.get("symbol"), at, percent, reverse=reverse)
    _make_command_order(world, spec, at, "portfolio_close" if draft else "ladder_close", operation, draft=draft)
    return "Closing order saved." if draft else "Order transmitted."


def _bracket_command(world, command, operation, at):
    _room(world, 2)
    if operation == "attach_bracket":
        order = _order(world, command.get("order"))
        _require(
            order["status"] in ("Draft", "Submitted", "Partial", "Held")
            and not order["parent"]
            and not order["group"]
            and not any(group["parent"] == order["id"] for group in world["groups"].values()),
            "cannot_attach",
            "A bracket cannot be attached to this order.",
        )
        book = world["books"][order["symbol"]]
        anchor = order["limit"] or order["stop"] or book["last"]
        specs = _bracket_fields(
            world, order["symbol"], _opposite(order["side"]), order["quantity"], command.get("profit"), command.get("stop"), anchor, at
        )
        _link_exits(world, specs, at, parent=order["id"])
        return "Bracket attached."
    symbol, quantity = command.get("symbol"), command.get("quantity")
    position = _position(world, symbol)
    _require(
        _whole(quantity, 1, min(MAX_QUANTITY, abs(position["quantity"]))),
        "exit_quantity",
        "Exit quantity must be no greater than the current position.",
    )
    side = "SELL" if position["quantity"] > 0 else "BUY"
    specs = _bracket_fields(world, symbol, side, quantity, command.get("profit"), command.get("stop"), world["books"][symbol]["last"], at)
    _link_exits(world, specs, at)
    return "Exit orders transmitted."


def _execute(world, command, operation, at):
    if operation in ("stage_order", "place_order", "ladder_order"):
        return _placement(world, command, operation, at)
    if operation in ("transmit_order", "modify_order", "cancel_order", "discard_order"):
        return _existing_command(world, command, operation, at)
    if operation in ("close_positions", "close_position", "stage_close"):
        return _close_command(world, command, operation, at)
    if operation in ("attach_bracket", "exit_bracket"):
        return _bracket_command(world, command, operation, at)
    if operation in ("cancel_contract", "cancel_all"):
        symbol = _contract(world, command.get("symbol"))["symbol"] if operation == "cancel_contract" else None
        for order in world["orders"].values():
            if symbol is None or order["symbol"] == symbol:
                if order["status"] in ("Draft", *OPEN_STATES) and order["held_reason"] != "parent":
                    _request_cancel(world, order, at, operation)
        return "Cancel requests sent."
    symbol, enabled = command.get("symbol"), command.get("enabled")
    pos = _position(world, symbol)
    _require(type(enabled) is bool, "liquidate_last", "Choose Set or Unset Liquidate Last.")
    pos["liquidate_last"] = enabled
    return "Liquidate Last set." if enabled else "Liquidate Last cleared."


def apply_command(world, command, elapsed):
    operation = command.get("operation")
    try:
        entry = COMMANDS.get(operation) if isinstance(operation, str) else None
        _require(entry is not None, "operation", "Unknown workstation command.")
        _require(not command.keys() - entry["args"].keys() - {"operation"}, "arguments", "The order has unsupported parameters.")
        result = _execute(world, command, operation, elapsed)
    except Rejection as error:
        return rtcore.command_result(world, elapsed, command, False, str(error), error.code)
    return rtcore.command_result(world, elapsed, command, True, result)


def terminal_reason(world):
    return None


def _project_order(order):
    keys = (
        "id",
        "symbol",
        "side",
        "type",
        "quantity",
        "filled",
        "limit",
        "stop",
        "trail",
        "offset",
        "good_after",
        "good_till",
        "tif",
        "ref",
        "origin",
        "routing",
        "created_at",
        "updated_at",
        "ack_at",
        "status",
        "reason",
        "parent",
        "group",
        "average_fill",
        "active_stop",
        "held_reason",
    )
    result = {key: order.get(key) for key in keys}
    result["remaining"] = _remaining(order)
    result["pending_visible"] = order["status"] in ("Draft", *OPEN_STATES) or order.get("cancel_visible", False)
    result["can_update"] = bool(order.get("accepted") and order["status"] in ("Submitted", "Partial", "Held"))
    result["can_cancel"] = order["status"] in OPEN_STATES and order["status"] != "Pending Cancel"
    return result


def _project_quote(world, symbol, book):
    mark = book["last"]
    prior = world["instruments"][symbol]["prior"]
    result = {key: book[key] for key in ("at", "last", "last_size", "last_venue", "print_at", "bid", "ask", "high", "low", "volume")}
    for side in ("bid", "ask"):
        levels = [level.copy() for level in book[side + "s"] if level["size"]]
        result[side + "s"] = levels[:16]
        result[side + "_size"] = sum(level["size"] for level in levels if level["price"] == book[side])
    result["change"] = mark - prior
    result["change_pct"] = round(100 * (mark - prior) / prior, 2)
    result["halted"] = book["halted"]
    result["state"] = "Closed" if not world["session_open"] else "Halted" if book["halted"] else "Open"
    result["volume_at_price"] = {key: size for key, size in book["volume_at_price"].items() if abs(int(key) - mark) <= 30}
    return result


def _project_position(world, symbol, position):
    book = world["books"][symbol]
    quantity = position["quantity"]
    mark, prior = book["last"], world["instruments"][symbol]["prior"]
    return {
        **position,
        "last": mark,
        "market_value": mark * quantity,
        "unrealized": (mark - position["average"]) * quantity,
        "daily": (mark - prior) * quantity + position["realized"],
    }


def public_world(world):
    history = sorted(world["orders"].values(), key=lambda item: (item["created_at"], item["id"]), reverse=True)
    active = [order for order in history if order["status"] in ("Draft", *OPEN_STATES)]
    cancelled = [order for order in history if order["status"] == "Cancelled" and order.get("cancel_visible")][:30]
    visible = sorted([*active, *cancelled], key=lambda item: (item["created_at"], item["id"]), reverse=True)
    visible_ids = {order["id"] for order in visible}
    archive = [
        order for order in history if order["id"] not in visible_ids and not order.get("cancel_visible") and order["status"] != "Discarded"
    ]
    visible.extend(archive[: min(100, max(0, 165 - len(visible)))])
    trades = sorted(world["trades"], key=lambda trade: (trade["at"], trade["id"]), reverse=True)[:180]
    account = world["account"]
    clock = _product_time(world)
    news = world["news"][-8:]
    public = {
        "clock": clock,
        "live": {
            "session_remaining": max(0, world["session_end"] - clock),
            "quote_age": {symbol: max(0, clock - book["at"]) for symbol, book in world["books"].items()},
        },
        "session_open": world["session_open"],
        "session_close": world["session_end"],
        "start": world["start"],
        "active_symbol": world["active_symbol"],
        "open_view": world["open_view"],
        "watchlist": list(world["instruments"]),
        "symbols": {
            symbol: {
                "name": item["name"],
                "industry": item["industry"],
                "venue": item["venue"],
                "currency": "USD",
                "default_size": item["default_size"],
                "shortable": item["shortable"],
                "initial": item["initial"],
                "maintenance": item["maintenance"],
            }
            for symbol, item in world["instruments"].items()
        },
        "venues": list(generators.VENUES),
        "quotes": {symbol: _project_quote(world, symbol, book) for symbol, book in world["books"].items()},
        "orders": [_project_order(order) for order in visible],
        "order_count": len(history),
        "trades": copy.deepcopy(trades),
        "trade_count": len(world["trades"]),
        "positions": {symbol: _project_position(world, symbol, position) for symbol, position in world["positions"].items()},
        "account": {
            "id": account["id"],
            "currency": "USD",
            **_margin(world),
            "opening_equity": account["opening_equity"],
            "status": account["status"],
            "notice": account["notice"],
        },
        "news": copy.deepcopy(news),
        "announcement": (
            account["notice"]
            if account["notice"] and world["params"]["announce_margin"]
            else news[-1]["headline"]
            if news and world["params"]["announce_news"]
            else ""
        ),
    }

    # Keep room for a full book and every live row even when a customer uses long references.
    mandatory_orders = len(active) + len(cancelled)
    while len(json.dumps(public)) > PUBLIC_LIMIT:
        if len(public["orders"]) > mandatory_orders:
            del public["orders"][max(mandatory_orders, len(public["orders"]) - 20) :]
        elif len(public["trades"]) > 40:
            del public["trades"][max(40, len(public["trades"]) - 20) :]
        elif len(public["orders"]) > len(active):
            del public["orders"][max(len(active), len(public["orders"]) - 10) :]
        else:
            break
    return public
