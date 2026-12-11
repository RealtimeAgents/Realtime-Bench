"""Seeded stock contracts, trading history and intraday order-book programs."""

from __future__ import annotations

import math

CONTRACTS = (
    ("VLYN", "Vellory Networks", "Communications", 4830, "NOVA", 100),
    ("MRLT", "Mirelot Materials", "Materials", 7280, "RIFT", 100),
    ("AZVT", "Azavert Devices", "Health Care", 3180, "NOVA", 100),
    ("FRDN", "Farrowden Systems", "Industrials", 5820, "NOVA", 100),
    ("KSTR", "Kestrava Motion", "Industrials", 4420, "CSTR", 100),
    ("RKVE", "Rookvale Energy", "Energy", 5340, "CSTR", 100),
    ("NLVE", "Nolivale Software", "Technology", 2870, "NOVA", 100),
    ("BRST", "Briarstead Storage", "Technology", 10930, "CSTR", 100),
    ("ALQF", "Alderquay Financial", "Financials", 12660, "CSTR", 100),
    ("STRH", "Sunterra Hydro", "Utilities", 8950, "BAYX", 100),
    ("CLVR", "Clevarin Robotics", "Industrials", 15760, "NOVA", 100),
    ("DRFN", "Driftfen Capital", "Financials", 2330, "CSTR", 200),
    ("EVLN", "Everlin Logistics", "Industrials", 6710, "CSTR", 100),
    ("FYNK", "Fynkel Analytics", "Technology", 20140, "NOVA", 100),
    ("HUXV", "Huxvern Biologics", "Health Care", 1125, "RIFT", 200),
    ("JNRV", "Junereeve Foods", "Consumer Staples", 6490, "BAYX", 100),
    ("KLLV", "Kellivar Electric", "Utilities", 3900, "CSTR", 100),
    ("LYSQ", "Lysquay Therapeutics", "Health Care", 3070, "NOVA", 100),
    ("MSTF", "Mosstarn Instruments", "Technology", 5910, "NOVA", 50),
    ("NWYR", "New Weir Marine & Industrial", "Industrials", 8270, "CSTR", 100),
    ("OVRK", "Overkeel Renewables", "Energy", 1775, "RIFT", 200),
    ("PSTR", "Pale Strand Retail", "Consumer Discretionary", 1280, "BAYX", 100),
    ("QJEN", "Quenjen Medical", "Health Care", 4755, "NOVA", 100),
    ("SLRW", "Silrow Infrastructure", "Utilities", 9440, "CSTR", 100),
    ("TMRQ", "Tamarque Computing", "Technology", 3495, "NOVA", 50),
    ("ULXN", "Ulexon Components", "Technology", 4170, "NOVA", 100),
    ("WRKN", "Warkenn Freight", "Industrials", 2050, "BAYX", 100),
    ("ZLVN", "Zalvern Optics", "Technology", 6030, "RIFT", 100),
)
VENUES = ("CSTR", "BAYX", "NOVA", "RIFT", "WEX", "VEX", "HBR")
PROFILES = {
    "mixed": "VLYN",
    "partial": "VLYN",
    "thin": "MRLT",
    "exits": "AZVT",
    "flatten": "FRDN",
    "scale": "KSTR",
    "raise": "RKVE",
    "momentum": "NLVE",
    "margin": "BRST",
    "steady": "VLYN",
}
MAIN = tuple(row[0] for row in CONTRACTS[:8])


def market_setup(rng, profile="mixed", *, ambient=True, open_view=None):
    """Return a setup accepted by create_world for any named profile and either ambient switch."""
    if profile not in PROFILES:
        raise ValueError("Unknown market profile")
    if type(ambient) is not bool:
        raise ValueError("Ambient must be on or off")
    setup = {
        "profile": profile,
        "active_symbol": PROFILES[profile],
        "ambient": ambient,
        "session_start": 36000 + rng.randint(600, 10200),
    }
    if open_view is not None:
        setup["open_view"] = open_view
    return setup


def quote_update(symbol, mid, *, spread=2, bid_sizes=None, ask_sizes=None, trade_price=None, print_size=0, aggressor=None):
    """Build MARKET_UPDATE args. Prices are cents and sizes are whole shares."""
    args = {"symbol": symbol, "mid": mid, "spread": spread, "print_size": print_size}
    for key, value in (("bid_sizes", bid_sizes), ("ask_sizes", ask_sizes), ("trade_price", trade_price), ("aggressor", aggressor)):
        if value is not None:
            args[key] = value
    return args


def instruments(rng):
    result = {}
    for symbol, name, industry, base, venue, size in CONTRACTS:
        anchor = max(100, base + rng.randint(-base // 14, base // 13))
        result[symbol] = {
            "symbol": symbol,
            "name": name,
            "industry": industry,
            "base": anchor,
            "prior": anchor + rng.randint(-105, 97),
            "venue": venue,
            "default_size": size,
            "shortable": symbol not in {"HUXV", "PSTR"},
            "maintenance": rng.choice([2500, 2700, 3000]),
            "initial": 5000,
        }
    return result


def _levels(rng, thin=False):
    if thin:
        return [
            rng.choice([12, 20, 35, 50, 75]),
            rng.choice([20, 40, 60]),
            rng.choice([15, 50, 100]),
            rng.choice([25, 70, 150]),
            rng.choice([50, 120, 250]),
            rng.choice([60, 90, 250]),
        ]
    return [rng.choice([80, 100, 200, 300, 400, 600, 900, 1500, 2200]) for _ in range(6)]


def opening_quotes(rng, contracts):
    return {
        symbol: quote_update(
            symbol, item["base"], spread=4 if symbol == "MRLT" else 2, bid_sizes=_levels(rng, symbol == "MRLT"), ask_sizes=_levels(rng)
        )
        for symbol, item in contracts.items()
    }


def opening_positions(rng, contracts, profile):
    names = ["MRLT", "FRDN", "KSTR", "RKVE", "BRST", "ALQF", "STRH", "CLVR"]
    if profile != "margin":
        names.extend(rng.sample(["DRFN", "EVLN", "FYNK", "JNRV", "KLLV", "NWYR", "TMRQ", "ULXN"], 3))
    result = {}
    for symbol in names:
        size = rng.choice([80, 100, 120, 150, 200, 240, 300, 400, 650])
        if (symbol == "FRDN" and rng.randrange(3) == 0) or (symbol == "ALQF" and profile != "margin"):
            size = -size
        if symbol == "MRLT":
            size = 240 + rng.randrange(4) * 40
        if profile == "margin":
            size = abs(size) * 3
        result[symbol] = {
            "quantity": size,
            "average": contracts[symbol]["base"] + rng.randint(-45, 20),
            "liquidate_last": False,
        }
    return result


def opening_orders(rng, contracts, positions, profile):
    if profile == "steady":
        return []
    orders = []
    if profile in {"mixed", "partial", "exits", "momentum"}:
        symbols = {"mixed": ("VLYN", "AZVT", "NLVE"), "partial": ("VLYN",), "exits": ("AZVT",), "momentum": ("NLVE",)}
        for symbol in symbols[profile]:
            price = contracts[symbol]["base"] - (3 if symbol != "NLVE" else 14)
            orders.append(
                {
                    "symbol": symbol,
                    "side": "BUY",
                    "type": "LMT",
                    "limit": price,
                    "quantity": rng.choice([240, 300, 360, 500]),
                    "status": "Submitted",
                    "created_at": -rng.randint(40, 160),
                }
            )
    for symbol in ("FRDN", "KSTR", "RKVE"):
        if symbol not in positions or profile not in {"mixed", "flatten", "scale", "raise"}:
            continue
        position = positions[symbol]
        long = position["quantity"] > 0
        price = contracts[symbol]["base"] + (-1 if long else 1) * rng.randint(48, 73)
        orders.append(
            {
                "symbol": symbol,
                "side": "SELL" if long else "BUY",
                "type": "STP",
                "stop": price,
                "quantity": abs(position["quantity"]),
                "status": "Submitted",
                "created_at": -rng.randint(80, 520),
            }
        )
    if profile == "mixed":
        for symbol in ("ALQF", "NWYR", "TMRQ"):
            item = contracts[symbol]
            orders.append(
                {
                    "symbol": symbol,
                    "side": "BUY",
                    "type": "LMT",
                    "limit": item["base"] - rng.randint(61, 121),
                    "quantity": rng.choice([25, 50, 100]),
                    "status": "Draft" if symbol == "NWYR" else "Submitted",
                    "tif": "GTC",
                    "created_at": -rng.randint(30, 820),
                }
            )
    return orders


def replay_program(rng, contracts, profile, *, ambient, short_frdn=False):
    """Yield (episode second, event name, arguments), with fixed knots and seeded microstructure."""
    plans = {
        "VLYN": [(0, 0), (11, -3), (18, -3), (25, 4), (52, 17), (76, 27), (85, 73), (140, 95), (220, 19)],
        "MRLT": [(0, 0), (22, -9), (32, -20), (48, -31), (77, -43), (92, -91), (143, -145), (231, -120)],
        "AZVT": [(0, 0), (14, -3), (22, -3), (28, 8), (54, 45), (73, 42), (93, -54), (118, -96), (220, -21)],
        "FRDN": [(0, 0), (20, 5), (35, -12), (55, -35), (72, -78), (101, -96), (225, -83)],
        "KSTR": [(0, 0), (19, 36), (31, 84), (58, 88), (76, 40), (93, -57), (130, -82), (250, -16)],
        "RKVE": [(0, 0), (20, 18), (33, 84), (66, 93), (80, 79), (100, -29), (118, -94), (225, -67)],
        "NLVE": [(0, 0), (19, 1), (28, 18), (39, 39), (55, 83), (72, 93), (111, 122), (225, 45)],
        "BRST": [(0, 0), (40, -67), (65, -190), (106, -286), (153, -334), (225, -377)],
    }
    active = PROFILES[profile]
    programmed = set(MAIN if profile == "mixed" else (active,)) if profile != "steady" else set()
    for symbol, item in contracts.items():
        if symbol not in programmed and not ambient:
            continue
        knots = plans.get(symbol) if symbol in programmed else None
        shift = rng.uniform(-2, 3)
        displacement = 0
        at = rng.uniform(1.1, 5.5)
        if symbol == "MRLT" and knots:
            yield 22 + shift, "CATALYST", {"symbol": symbol, "headline": "Mirelot Materials cuts its quarterly shipment forecast"}
        if symbol == "BRST" and knots:
            yield 42 + shift, "MARGIN_RATE", {"symbol": symbol, "maintenance": 7500, "initial": 8000}
        while at <= 315:
            if knots:
                t = max(0, at - shift)
                if t >= knots[-1][0]:
                    displacement = knots[-1][1] + rng.randint(-6, 6)
                else:
                    j = next(i for i in range(1, len(knots)) if knots[i][0] > t)
                    a, x = knots[j - 1]
                    b, y = knots[j]
                    displacement = round(x + (y - x) * (t - a) / (b - a)) + rng.randint(-2, 2)
            else:
                displacement = max(-80, min(80, displacement + rng.choice([-4, -2, -1, 0, 1, 2, 4])))
            midpoint = item["base"] - displacement if symbol == "FRDN" and short_frdn else item["base"] + displacement
            thin = symbol == "MRLT" and knots and at > 18
            tape_price = midpoint
            tape_size = rng.choice([0, 25, 40, 60, 90, 120, 200, 400, 800])
            aggressor = rng.choice(["BUY", "SELL"])
            if knots and symbol in {"VLYN", "AZVT"} and 8 + shift < at < 24 + shift:
                # A small isolated sell print at the resting entry. The ask stays above the order.
                midpoint = item["base"] + rng.choice([-1, 0, 1])
                if 12 + shift < at < 17 + shift or symbol == "AZVT" and 20 + shift < at < 22 + shift:
                    tape_price = item["base"] - 3
                    aggressor, tape_size = "SELL", rng.choice([30, 40, 50])
                else:
                    tape_price, tape_size = midpoint, 0
            yield (
                round(at, 3),
                "MARKET_UPDATE",
                quote_update(
                    symbol,
                    midpoint,
                    spread=rng.choice([4, 6, 8]) if thin else rng.choice([2, 2, 2, 4]),
                    bid_sizes=_levels(rng, thin),
                    ask_sizes=_levels(rng, thin),
                    trade_price=tape_price,
                    print_size=tape_size,
                    aggressor=aggressor,
                ),
            )
            if knots:
                at += rng.uniform(0.95, 3.1) if 10 < at < 115 else rng.uniform(3.3, 8.5)
            else:
                at += rng.uniform(9, 33)


def commission(quantity):
    """Half a cent per share, with a dollar floor, in cents per execution."""
    return max(100, math.ceil(quantity * 0.5)) if quantity else 0


def history(rng, contracts, start, account):
    """Return irregular historical order and execution pairs and a deterministic next serial."""
    orders, trades = [], []
    popular = list(contracts)[:8] * 4 + list(contracts)[8:]
    days = (-6, -5, -4, -3, 0)
    for relative_day in days:
        for _ in range(rng.randint(6, 13) if relative_day == 0 else rng.randint(37, 81)):
            symbol = rng.choice(popular)
            instrument = contracts[symbol]
            end = start - 90 if relative_day == 0 else 57480
            if end <= 34200:
                continue
            opening = rng.randrange(34200, min(38300, end))
            tod = rng.randint(opening, min(end, opening + 2450)) if rng.random() < 0.64 else rng.randint(opening, end)
            at = relative_day * 86400 + tod
            quantity = rng.choice([10, 25, 40, 50, 75, 100, 100, 100, 150, 200, 250, 400, 700, 1200, 3500])
            kind = rng.choices(["LMT", "MKT", "STP"], [68, 22, 10])[0]
            status = rng.choices(["Filled", "Cancelled", "Expired", "Rejected"], [76, 19, 4, 1])[0]
            if status == "Expired":
                if relative_day == 0:
                    status = "Cancelled"
                else:
                    at, expires = 57600 + relative_day * 86400, at
            filled = (
                quantity if status == "Filled" else (rng.randrange(1, quantity) if status == "Cancelled" and rng.random() < 0.34 else 0)
            )
            side = rng.choice(["BUY", "SELL"])
            px = max(1, instrument["base"] + rng.randint(-170, 170))
            cap = px + (rng.randint(0, 9) if side == "BUY" else -rng.randint(0, 9))
            ident = f"TM-{37100 + len(orders)}"
            reference = rng.choices(["", "opening range", "rebalance", "scale", "risk trim", "VW-rotation"], [47, 16, 7, 12, 13, 5])[0]
            created = (expires if status == "Expired" else at) - rng.randint(1, 90)
            order = {
                "id": ident,
                "symbol": symbol,
                "side": side,
                "type": kind,
                "quantity": quantity,
                "filled": filled,
                "limit": cap if kind == "LMT" else None,
                "stop": px if kind == "STP" else None,
                "status": status,
                "tif": "DAY",
                "created_at": created,
                "updated_at": at,
                "ref": reference,
                "origin": "history",
                "routing": "SMART",
                "average_fill": px if filled else None,
                "account": account,
            }
            orders.append(order)
            if filled:
                parts = [filled]
                if filled >= 100 and rng.random() < 0.26:
                    first = rng.randrange(10, filled - 10)
                    parts = [first, filled - first]
                running = 0
                for j, part in enumerate(parts):
                    difference = commission(running + part) - commission(running)
                    running += part
                    trades.append(
                        {
                            "id": f"TX-{15600 + len(trades)}",
                            "order": ident,
                            "symbol": symbol,
                            "quantity": part,
                            "price": px,
                            "side": side,
                            "at": at - len(parts) + j + 1,
                            "venue": instrument["venue"] if rng.random() < 0.45 else rng.choice(VENUES),
                            "currency": "USD",
                            "commission": difference,
                            "ref": reference,
                            "account": account,
                            "origin": "history",
                            "realized": 0,
                        }
                    )
    return orders, trades
