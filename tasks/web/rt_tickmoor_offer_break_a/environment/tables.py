"""The scenario-facing and browser-facing Tickmoor contract."""

PARAMS = {
    "time_scale": {
        "default": 1,
        "min": 1,
        "max": 1,
        "unit": "product s per es",
        "class": "rule",
        "doc": "One episode second is one Eastern market second.",
    },
    "ack_delay": {"default": 0.85, "min": 0, "max": 5, "unit": "s", "class": "scenario", "doc": "Network and exchange acceptance latency."},
    "replace_delay": {
        "default": 1.35,
        "min": 0,
        "max": 8,
        "unit": "s",
        "class": "scenario",
        "doc": "Latency for an exchange to replace the live parameters of an order.",
    },
    "cancel_delay": {
        "default": 1.8,
        "min": 0,
        "max": 8,
        "unit": "s",
        "class": "scenario",
        "doc": "Latency of cancel confirmation. Resting orders can execute in the meantime.",
    },
    "margin_grace": {
        "default": 105,
        "min": 60,
        "max": 240,
        "unit": "s",
        "class": "scenario",
        "doc": "Cushion recovery period from Orange to the Red broker review.",
    },
    "liquidation_delay": {
        "default": 4,
        "min": 0,
        "max": 15,
        "unit": "s",
        "class": "scenario",
        "doc": "Delay from a red warning to the first forced order.",
    },
    "liquidation_retry": {
        "default": 8,
        "min": 1,
        "max": 30,
        "unit": "s",
        "class": "scenario",
        "doc": "Check again for usable liquidity and residual excess after a liquidation attempt.",
    },
    "announce_margin": {
        "default": True,
        "choices": [True, False],
        "unit": "switch",
        "class": "scenario",
        "doc": "Show margin warning messages outside the Account window as well as colored Account values.",
    },
    "announce_news": {
        "default": True,
        "choices": [True, False],
        "unit": "switch",
        "class": "scenario",
        "doc": "Show the published catalyst in the workstation bulletin strip.",
    },
    "cancelled_display": {
        "default": 30,
        "min": 30,
        "max": 30,
        "unit": "s",
        "class": "rule",
        "doc": "Confirmed canceled orders stay on Classic Pending (All) for thirty seconds.",
    },
}

ORDER_FIELDS = {
    "symbol": "listed symbol",
    "side": "BUY or SELL",
    "type": "LMT, MKT, STP, STP LMT, TRAIL or TRAIL LIMIT",
    "quantity": "whole shares, 1–100000",
    "tif": "DAY (default), GTC, GTD, GAT, IOC or FOK",
    "limit": "integer USD cents, for LMT or STP LMT",
    "stop": "integer USD cents, for STP or STP LMT",
    "trail": "integer USD cents of trailing distance",
    "offset": "integer USD cents of limit offset for TRAIL LIMIT",
    "good_after": "absolute product seconds for GAT",
    "good_till": "absolute product seconds for GTD",
    "ref": "optional client reference, up to 32 characters",
}
CHANGES = "object with one or more altered order fields; symbol cannot change"
COMMANDS = {
    "stage_order": {
        "args": {**ORDER_FIELDS, "source": "optional ticket (default), watchlist or depth"},
        "ui": "Click the Watchlist Bid or Ask, or Market Depth Trader price; for a ticket: Order > complete fields > Save",
        "ui_actions": 1,
        "doc": "Saves a durable, untransmitted stock order.",
    },
    "place_order": {
        "args": ORDER_FIELDS,
        "ui": "Order > order parameters > Transmit; or Mosaic Order Entry > order parameters > Submit",
        "ui_actions": 1,
        "doc": "Transmits a stock order for destination acknowledgement.",
    },
    "ladder_order": {
        "args": {
            "symbol": ORDER_FIELDS["symbol"],
            "side": ORDER_FIELDS["side"],
            "type": ORDER_FIELDS["type"],
            "quantity": ORDER_FIELDS["quantity"],
            "price": "chosen ladder price in cents",
            "limit": "optional separate limit price for STP LMT",
        },
        "ui": "BookTrader > Bid Size or Ask Size at the price > Order Confirmation > Transmit; Armed skips confirmation",
        "ui_actions": 2,
        "doc": "Creates an order from a BookTrader price level. T LMT sends a limit order.",
    },
    "transmit_order": {
        "args": {"order": "draft order id", "changes": "optional " + CHANGES},
        "ui": "Pending (All) > edit the staged order line if needed > Transmit",
        "ui_actions": 1,
        "doc": "Transmits a previously staged order with the current row parameters.",
    },
    "modify_order": {
        "args": {"order": "working order id", "changes": CHANGES, "via": "optional 'ladder' to identify the BookTrader move route"},
        "ui": "Pending (All) > edit Quantity, Lmt Price or Aux. Price > Update; or BookTrader Orders > click order > new level > Transmit",
        "ui_actions": 3,
        "doc": "Requests exchange replacement. Quantity remains the full original-plus-remainder total.",
    },
    "cancel_order": {
        "args": {"order": "working order id"},
        "ui": "Pending (All) or Orders panel > Cancel at right",
        "ui_actions": 1,
        "doc": "Requests cancellation; pending requests remain eligible to execute.",
    },
    "discard_order": {
        "args": {"order": "draft order id"},
        "ui": "Pending (All) > order actions > Discard",
        "ui_actions": 2,
        "doc": "Removes an untransmitted draft and its held children.",
    },
    "cancel_contract": {
        "args": {"symbol": ORDER_FIELDS["symbol"]},
        "ui": "BookTrader > Cancel All",
        "ui_actions": 1,
        "doc": "Requests cancellation of working orders and discards drafts on the selected contract.",
    },
    "cancel_all": {
        "args": {},
        "ui": "Classic Trade > Cancel > Cancel All Orders",
        "ui_actions": 3,
        "doc": "Requests cancellation of working orders and discards all stock drafts.",
    },
    "stage_close": {
        "args": {"symbol": ORDER_FIELDS["symbol"], "percent": "integer 1–100"},
        "ui": "Portfolio > position row menu > Trade > percentage (Custom % opens a quantity control)",
        "ui_actions": 2,
        "doc": "Stages an opposite-side limit sized from the selected position or proportion.",
    },
    "close_position": {
        "args": {"symbol": ORDER_FIELDS["symbol"], "reverse": "optional boolean, defaults to false"},
        "ui": "BookTrader > Close Position (or Reverse Position) > Transmit unless armed",
        "ui_actions": 2,
        "doc": "Sends an opposite-side limit at the inside price for the entire position; reverse doubles the amount.",
    },
    "close_positions": {
        "args": {"percent": "integer 1–100", "type": "LMT or MKT"},
        "ui": "Classic Trade > Close All Positions > percentage > Close Position dialog > OK",
        "ui_actions": 4,
        "doc": "Transmits closing orders for the fraction selected across open positions.",
    },
    "exit_bracket": {
        "args": {
            "symbol": ORDER_FIELDS["symbol"],
            "quantity": ORDER_FIELDS["quantity"],
            "profit": "profit-taking limit in cents",
            "stop": "protective stop in cents",
        },
        "ui": "Portfolio > position actions > Trade > Create Target/Stop Exit Bracket > set prices > Preview Orders > Transmit",
        "ui_actions": 9,
        "doc": "Routes opposite-side profit and stop legs in an overfill-protected group.",
    },
    "attach_bracket": {
        "args": {"order": "parent order id", "profit": "opposite-side limit in cents", "stop": "opposite-side stop in cents"},
        "ui": "Pending (All) > order actions > Attach > Bracket > set prices > Transmit",
        "ui_actions": 8,
        "doc": "Attaches a pair of opposite-side legs held until the entry completely fills.",
    },
    "set_liquidate_last": {
        "args": {"symbol": ORDER_FIELDS["symbol"], "enabled": "boolean"},
        "ui": "Portfolio or Account Portfolio or Classic market data line > position actions > Set/Unset Liquidate Last",
        "ui_actions": 2,
        "doc": "Changes the non-binding broker liquidation preference.",
    },
}

MARKET_ARGS = {
    "symbol": "listed symbol",
    "mid": "reference midpoint in integer cents",
    "spread": "optional full spread in cents",
    "bid_sizes": "optional 1–12 visible bid levels best first",
    "ask_sizes": "optional 1–12 visible ask levels best first",
    "bid_offsets": "optional 1–12 strictly increasing price offsets from best bid, starting at zero",
    "ask_offsets": "optional 1–12 strictly increasing price offsets from best ask, starting at zero",
    "trade_price": "optional published last price in cents",
    "print_size": "optional whole executed shares, zero for quote only",
    "aggressor": "optional BUY or SELL; if absent the print cannot execute a passive client order",
}
HALT_ARGS = {"symbol": "listed symbol", "halted": "true to suspend, false to resume"}
RATE_ARGS = {"symbol": "listed symbol", "maintenance": "basis points 1–10000", "initial": "basis points maintenance–10000"}
ORDER_ARG = {"order": "order id", "revision": "request revision"}
EVENTS = {
    "MARKET_UPDATE": {
        "source": "timeline",
        "args": MARKET_ARGS,
        "requires": "The symbol and market values are valid.",
        "doc": "Normalizes a quote/print for the next market matching round at this second.",
    },
    "TRADING_HALT": {
        "source": "timeline",
        "args": HALT_ARGS,
        "requires": "The stock exists.",
        "doc": "Stages a session status change to suspend or resume exchange matching.",
    },
    "CATALYST": {
        "source": "timeline",
        "args": {"symbol": "listed symbol", "headline": "public market disclosure"},
        "requires": "The symbol exists and headline is present.",
        "doc": "Publishes a market bulletin.",
    },
    "MARGIN_RATE": {
        "source": "timeline",
        "args": RATE_ARGS,
        "requires": "Valid stock margin rates.",
        "doc": "Stages a change in broker requirements for a stock.",
    },
    "APPLY_MARKET": {
        "source": "internal",
        "args": MARKET_ARGS,
        "requires": "Symbol is trading in the session.",
        "doc": "Refreshes the book, applies the print and runs price-priority matching.",
    },
    "APPLY_HALT": {
        "source": "internal",
        "args": HALT_ARGS,
        "requires": "Halt or resume changes the trading state.",
        "doc": "Changes contract availability, holding/releasing affected orders.",
    },
    "APPLY_MARGIN_RATE": {"source": "internal", "args": RATE_ARGS, "doc": "Updates current rates and account health."},
    "MATCH_LAST": {
        "source": "internal",
        "args": {"symbol": "stock", "price": "execution price in cents", "trade": "execution id"},
        "requires": "The stock is trading",
        "doc": "Checks stop election after a client or broker execution enters the tape.",
    },
    "ORDER_ACK": {
        "source": "internal",
        "args": ORDER_ARG,
        "requires": "Same order and pending revision.",
        "doc": "Acknowledges a new order, holds or matches it, or rejects it if order or risk conditions changed.",
    },
    "ORDER_REPLACE": {
        "source": "internal",
        "args": ORDER_ARG,
        "requires": "The same pending replacement and an unfilled remainder.",
        "doc": "Replaces parameters or retains the live order when the new parameters are no longer permitted.",
    },
    "ORDER_CANCEL": {
        "source": "internal",
        "args": ORDER_ARG,
        "requires": "The same cancel request has an unfilled remainder.",
        "doc": "Confirms cancellation of the remainder and enforces group/parent cancellation rules.",
    },
    "ORDER_ACTIVATE": {
        "source": "internal",
        "args": ORDER_ARG,
        "requires": "The order is held for this start time.",
        "doc": "Releases a GAT order to the destination when its start time arrives.",
    },
    "ORDER_EXPIRE": {
        "source": "internal",
        "args": ORDER_ARG,
        "requires": "The order has a live remainder and this is still its GTD.",
        "doc": "Expires the unfilled order at its deadline.",
    },
    "HIDE_CANCELLED": {
        "source": "internal",
        "args": ORDER_ARG,
        "requires": "The order is still cancelled.",
        "doc": "Removes the cancelled status line from Pending after its display interval.",
    },
    "MARGIN_REVIEW": {
        "source": "internal",
        "args": {"revision": "margin warning generation"},
        "requires": "The account is still Orange on this generation.",
        "doc": "Makes the continuing deficiency Red and schedules liquidation.",
    },
    "LIQUIDATE": {
        "source": "internal",
        "args": {"revision": "margin warning generation"},
        "requires": "The account is still Red on this generation.",
        "doc": "Submits a broker liquidation slice at executable prices.",
    },
    "SESSION_CLOSE": {
        "source": "internal",
        "args": {},
        "requires": "Today's equities session is still open.",
        "doc": "Ends today's matching session and expires unfilled DAY orders.",
    },
    "ORDER_FILL": {
        "source": "derived",
        "args": {
            "order": "order id",
            "trade": "execution id",
            "symbol": "stock",
            "quantity": "execution shares",
            "price": "execution price in cents",
            "filled": "cumulative shares",
            "remaining": "unfilled shares",
            "side": "BUY or SELL",
            "origin": "submitting tool",
        },
        "doc": "An irrevocable execution updated position and cash.",
    },
    "ORDER_STATUS": {
        "source": "derived",
        "args": {
            "order": "order id",
            "symbol": "stock",
            "from": "old state",
            "to": "new state",
            "cause": "applied command or event",
            "filled": "cumulative shares",
        },
        "doc": "Records the lifecycle change of any order.",
    },
    "EXIT_LINKED": {
        "source": "derived",
        "args": {
            "group": "OCA group id",
            "parent": "order id or null",
            "profit_order": "order id",
            "stop_order": "order id",
            "symbol": "stock",
            "quantity": "shares",
        },
        "doc": "A linked pair of protective exit orders was created.",
    },
    "STOP_ELECTED": {
        "source": "derived",
        "args": {"order": "order id", "symbol": "stock", "stop": "trigger price in cents"},
        "doc": "A valid last triggered a simulated stop.",
    },
    "MARGIN_STATUS": {
        "source": "derived",
        "args": {"from": "previous health", "to": "new health", "excess": "USD cents"},
        "doc": "Account health crossed a warning or recovery threshold.",
    },
}

OPEN_STATES = ("Pending Submit", "Held", "Submitted", "Partial", "Pending Update", "Pending Cancel")
END_STATES = ("Filled", "Cancelled", "Rejected", "Expired", "Discarded")

_ORDER_TRANSITIONS = {
    "stage_order": [("New", "Draft")],
    "stage_close": [("New", "Draft")],
    "discard_order": [("Draft", "Discarded"), ("Held", "Cancelled")],
    "place_order": [("New", "Pending Submit")],
    "ladder_order": [("New", "Pending Submit")],
    "close_position": [("New", "Pending Submit")],
    "close_positions": [("New", "Pending Submit")],
    "transmit_order": [("Draft", "Pending Submit")],
    "exit_bracket": [("New", "Pending Submit")],
    "attach_bracket": [("New", "Held")],
    "modify_order": [(status, "Pending Update") for status in ("Held", "Submitted", "Partial")],
    "cancel_order": [(status, "Pending Cancel") for status in OPEN_STATES if status != "Pending Cancel"],
    "cancel_contract": [(status, "Pending Cancel") for status in OPEN_STATES if status != "Pending Cancel"]
    + [("Draft", "Discarded"), ("Held", "Cancelled")],
    "cancel_all": [(status, "Pending Cancel") for status in OPEN_STATES if status != "Pending Cancel"]
    + [("Draft", "Discarded"), ("Held", "Cancelled")],
    "ORDER_ACK": [
        ("Pending Submit", "Held"),
        ("Pending Submit", "Submitted"),
        ("Pending Submit", "Rejected"),
        ("Pending Cancel", "Rejected"),
    ],
    "ORDER_REPLACE": [("Pending Update", status) for status in ("Held", "Submitted", "Partial")],
    "ORDER_CANCEL": [(status, "Cancelled") for status in OPEN_STATES],
    "ORDER_ACTIVATE": [("Held", "Submitted"), ("Held", "Rejected"), ("Pending Update", "Rejected"), ("Pending Cancel", "Rejected")],
    "APPLY_HALT": [("Submitted", "Held"), ("Partial", "Held"), ("Held", "Submitted"), ("Held", "Partial")],
    "STOP_ELECTED": [("Held", "Submitted"), ("Held", "Partial")],
    "ORDER_FILL": [(status, "Filled") for status in OPEN_STATES]
    + [("Submitted", "Partial"), ("Held", "Pending Submit")]
    + [(status, "Cancelled") for status in OPEN_STATES],
    "ORDER_EXPIRE": [(status, "Expired") for status in OPEN_STATES] + [("Held", "Cancelled")],
    "SESSION_CLOSE": [(status, "Expired") for status in OPEN_STATES] + [("Submitted", "Held"), ("Partial", "Held"), ("Held", "Cancelled")],
    "LIQUIDATE": [("New", "Submitted")],
}

STATE_MACHINES = {
    "order": {
        "states": ["New", "Draft", *OPEN_STATES, *END_STATES],
        "transitions": [{"from": old, "to": new, "cause": cause} for cause, pairs in _ORDER_TRANSITIONS.items() for old, new in pairs],
    },
    "margin": {
        "states": ["Normal", "Yellow", "Orange", "Red"],
        "transitions": [
            {"from": old, "to": new, "cause": "MARGIN_REVIEW" if new == "Red" else "MARGIN_STATUS"}
            for old, new in (
                ("Normal", "Yellow"),
                ("Normal", "Orange"),
                ("Yellow", "Normal"),
                ("Yellow", "Orange"),
                ("Orange", "Yellow"),
                ("Orange", "Normal"),
                ("Orange", "Red"),
                ("Red", "Yellow"),
                ("Red", "Normal"),
            )
        ],
    },
    "market": {
        "states": ["Open", "Halted", "Closed"],
        "transitions": [
            {"from": old, "to": new, "cause": cause}
            for old, new, cause in (
                ("Open", "Halted", "APPLY_HALT"),
                ("Halted", "Open", "APPLY_HALT"),
                ("Open", "Closed", "SESSION_CLOSE"),
                ("Halted", "Closed", "SESSION_CLOSE"),
            )
        ],
    },
}
