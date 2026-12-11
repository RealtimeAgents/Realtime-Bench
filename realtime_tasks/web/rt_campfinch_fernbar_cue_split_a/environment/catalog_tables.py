"""Interface declarations for the Campfinch engine."""

PARAMS = {
    "time_scale": {
        "default": 1,
        "unit": "product s per es",
        "class": "rule",
        "min": 1,
        "max": 1,
        "doc": "The reservation clock runs in real time.",
    },
    "hold_duration": {
        "default": 900,
        "unit": "product s",
        "class": "rule",
        "min": 900,
        "max": 900,
        "doc": "Time from an accepted Add to Cart or Request Tickets.",
    },
    "camp_claim_delay": {
        "default": 39,
        "unit": "product s",
        "class": "scenario",
        "min": 5,
        "max": 120,
        "doc": "Center of the seeded rebooking delay after a campsite cancellation or cart expiry.",
    },
    "release_claim_delay": {
        "default": 34,
        "unit": "product s",
        "class": "scenario",
        "min": 1,
        "max": 60,
        "doc": "Center of the seeded claims immediately after a campground block release.",
    },
    "ticket_claim_delay": {
        "default": 32,
        "unit": "product s",
        "class": "scenario",
        "min": 1,
        "max": 60,
        "doc": "Center of the seeded sell-through time for a popular night-before entry window.",
    },
    "alert_delay": {
        "default": 1.5,
        "unit": "product s",
        "class": "scenario",
        "min": 0,
        "max": 15,
        "doc": "Time from a matching cancellation to delivery of the notification.",
    },
    "announce_alerts": {
        "default": True,
        "unit": "bool",
        "class": "scenario",
        "choices": [True, False],
        "doc": "Deliver matching availability alerts. Release and demand remain quiet.",
    },
    "auto_claim": {
        "default": True,
        "unit": "bool",
        "class": "scenario",
        "choices": [True, False],
        "doc": "Run the seed-drawn competitive campers and visitors.",
    },
    "ambient_activity": {
        "default": True,
        "unit": "bool",
        "class": "scenario",
        "choices": [True, False],
        "doc": "Schedule unrelated seeded campground bookings and cancellations.",
    },
}


def _command(args, ui, actions, doc):
    return {"args": args, "ui": ui, "ui_actions": actions, "doc": doc}


CAMP_ARGS = {"site": "campsite id", "date": "ISO check-in date", "nights": "integer number of consecutive nights"}
EVENT_STAY = CAMP_ARGS | {"claim_after": "optional product seconds, null for no follow-up"}

COMMANDS = {
    "log_in": _command(
        {"email": "account email", "password": "account password"},
        "Sign Up / Log In → Email, Password → Log In",
        6,
        "Sign in to the matching account.",
    ),
    "create_account": _command(
        {"first": "first name", "last": "last name", "email": "account email", "password": "password"},
        "Sign Up / Log In → Create an account → fields → Create an account",
        11,
        "Create and sign in to a new account.",
    ),
    "log_out": _command({}, "Account → Log Out", 2, "Leave the account without releasing its holds."),
    "favorite": _command(
        {"id": "facility, ticket type or campsite id"},
        "Facility or site → Favorite",
        1,
        "Toggle this listing in the signed-in account's favorites.",
    ),
    "set_alert": _command(
        {
            "kind": "camp or ticket",
            "id": "facility id for camping, ticket type id for timed entry",
            "date": "ISO first arrival date",
            "end": "ISO last arrival date or same date",
            "people": "minimum group size for camping, 1 for tickets",
            "equipment": "equipment name or empty text",
            "length": "whole feet, zero when inapplicable",
            "slot": "ticket slot index or null for any",
        },
        "Set Availability Alert → date and preferences → Set Availability Alert",
        4,
        "Subscribe for matching inventory cancellations.",
    ),
    "add_campsite": _command(
        CAMP_ARGS,
        "Campsite List → select available nights → Add to Cart",
        2,
        "Hold consecutive available nights for 15 minutes and display the site review.",
    ),
    "request_ticket": _command(
        {"ticket": "ticket type id", "date": "ISO date", "slot": "zero-based entry window"},
        "Ticket → Date → Entry Window → Request Tickets",
        4,
        "Hold one vehicle ticket and open Order Details.",
    ),
    "save_details": _command(
        {
            "item": "cart item id",
            "contact": "Group Leader Details fields",
            "size": "group size",
            "same_group": "optional boolean, share size across held camping stays",
        },
        "Site review → Proceed → Group Leader Details and Group Size → Proceed to Cart",
        1,
        "Save the details of a held item and move it to Shopping Cart.",
    ),
    "modify_campsite": _command(
        {"item": "cart item id"} | CAMP_ARGS,
        "Modify Campsites / Dates → select replacement → Add to Cart",
        3,
        "Replace the held nights atomically, keeping the expiry time.",
    ),
    "remove_item": _command({"item": "cart item id"}, "Order Details or Shopping Cart → Remove", 1, "Return the held item to inventory."),
    "pay": _command(
        {"method": "saved or new", "card": "saved card id, or card values for new"},
        "Shopping Cart → Proceed to Payment → saved card or card fields → Next → Place Order",
        3,
        "Confirm all cart items and issue the receipt.",
    ),
    "cancel_booking": _command(
        {"reservation": "reservation id"},
        "Account → Reservations → booking → Cancel Reservation → Cancel Reservation",
        3,
        "Cancel an eligible booking, apply its fee rules and return its inventory.",
    ),
    "change_booking": _command(
        {"reservation": "reservation id"} | CAMP_ARGS,
        "Account → Reservations → booking → Change Reservation → availability → select → Review Changes → Confirm Changes",
        5,
        "Change an eligible campsite reservation, applying the displayed date-change fee.",
    ),
}


def _event(source, args, requires, doc):
    return {"source": source, "args": args, "requires": requires, "doc": doc}


EVENTS = {
    "CAMPGROUND_WINDOW_OPENS": _event(
        "internal",
        {"facility": "campground id", "dates": "list of ISO dates"},
        "A date still has unreleased inventory.",
        "Open the newly reservable nights.",
    ),
    "CAMP_ARRIVAL_CUTOFF": _event(
        "internal",
        {"date": "ISO arrival date"},
        "Unheld inventory still exists on the arrival day.",
        "Close advance sales for the affected date.",
    ),
    "TICKET_BATCH_OPENS": _event(
        "internal",
        {"ticket": "ticket type id", "date": "ISO date", "evening": "boolean"},
        "The batch is in season and has not opened.",
        "Add 60% advance or 40% night-before capacity.",
    ),
    "CAMPER_CANCELS": _event(
        "timeline",
        {"reservation": "other camper's reservation id", "claim_after": "optional product seconds, null for no follow-up"},
        "Another camper's stay is Confirmed.",
        "Queue a cancellation to post at this instant.",
    ),
    "CAMP_CANCELLATION_POSTS": _event(
        "internal",
        {"reservation": "other camper's reservation id", "claim_after": "optional product seconds, null for no follow-up"},
        "Another camper's stay is still Confirmed.",
        "Cancel the stay and return nights to inventory.",
    ),
    "TIMED_ENTRY_CANCELS": _event(
        "timeline",
        {
            "ticket": "ticket type id",
            "date": "ISO date",
            "slot": "slot index",
            "count": "number returned, defaults to 1",
            "claim_after": "optional product seconds, null for no follow-up",
        },
        "This slot has a sold ticket and is at least 24 hours before entry.",
        "Queue a cancellation to post at this instant.",
    ),
    "TICKET_CANCELLATION_POSTS": _event(
        "internal",
        {
            "ticket": "ticket type id",
            "date": "ISO date",
            "slot": "slot index",
            "count": "number returned",
            "claim_after": "product seconds or null",
        },
        "The slot still has enough other visitors' purchases.",
        "Return inventory and queue any alerts.",
    ),
    "CAMPER_TRIES_TO_BOOK": _event(
        "timeline", CAMP_ARGS, "The requested dates are inside the calendar.", "Queue a competing booking attempt at this time."
    ),
    "VISITORS_TRY_TO_BOOK": _event(
        "timeline",
        {
            "ticket": "ticket type id",
            "date": "ISO date",
            "slot": "slot index",
            "count": "number requested, bounded by the remaining quantity",
        },
        "The ticket window exists.",
        "Queue competing purchases for the slot.",
    ),
    "CAMPER_BOOKS": _event("internal", CAMP_ARGS, "All requested site-nights are available.", "Consume the whole stay for another camper."),
    "VISITORS_BOOK": _event(
        "internal",
        {"ticket": "ticket type id", "date": "ISO date", "slot": "slot index", "count": "positive number requested"},
        "There is some available capacity.",
        "Consume up to the requested ticket quantity.",
    ),
    "CART_EXPIRES": _event(
        "internal",
        {"item": "cart item id"},
        "The item is held and its expiry matches this instant.",
        "End the hold and release the inventory.",
    ),
    "RESERVATION_COMPLETES": _event(
        "internal",
        {"reservation": "reservation id", "end": "absolute itinerary end"},
        "An unchanged and uncancelled reservation has reached its end.",
        "Move the reservation into past trips.",
    ),
    "ALERT_DELIVERED": _event(
        "internal",
        {
            "alert": "saved alert id",
            "site": "camp site id or null",
            "date": "first available date",
            "nights": "number of nights",
            "slot": "entry window index or null",
            "audience": "number of matching recipients",
        },
        "The matching alert exists and delivery is enabled.",
        "Add the availability notification.",
    ),
    "INVENTORY_AVAILABLE": _event(
        "derived",
        {
            "kind": "camp or ticket",
            "id": "site id or ticket type id",
            "date": "ISO first available date",
            "nights": "camp nights or 1",
            "slot": "ticket slot index or null",
            "reason": "opening, cancellation, expiry, removal or change",
        },
        "Inventory has returned or opened.",
        "Record an inventory opening regardless of cause.",
    ),
    "HOLD_STARTED": _event(
        "derived",
        {
            "item": "cart item id",
            "kind": "camp or ticket",
            "id": "site id or ticket type id",
            "date": "ISO date",
            "expires_at": "absolute UTC seconds",
        },
        "A valid item has been held.",
        "Record the inventory and deadline secured in the cart.",
    ),
    "RESERVATION_CONFIRMED": _event(
        "derived",
        {
            "reservation": "reservation id",
            "item": "cart item id",
            "kind": "camp or ticket",
            "id": "site id or ticket type id",
            "date": "ISO date",
        },
        "Checkout has succeeded.",
        "Record the completed reservation and receipt.",
    ),
}


def _machine(states, transitions):
    return {"states": states, "transitions": [{"from": a, "to": b, "cause": c} for a, b, c in transitions]}


STATE_MACHINES = {
    "site_night": _machine(
        ["Not Yet Released", "Available", "Held", "Reserved", "Unavailable", "Walk-up Only"],
        [
            ("Not Yet Released", "Available", "CAMPGROUND_WINDOW_OPENS"),
            ("Available", "Held", "add_campsite"),
            ("Available", "Held", "modify_campsite"),
            ("Available", "Reserved", "CAMPER_BOOKS"),
            ("Held", "Reserved", "pay"),
            ("Available", "Reserved", "change_booking"),
            ("Reserved", "Available", "CAMP_CANCELLATION_POSTS"),
            ("Reserved", "Available", "cancel_booking"),
            ("Reserved", "Available", "change_booking"),
            ("Held", "Available", "CART_EXPIRES"),
            ("Held", "Available", "remove_item"),
            ("Held", "Available", "modify_campsite"),
            ("Available", "Unavailable", "CAMP_ARRIVAL_CUTOFF"),
            ("Not Yet Released", "Unavailable", "CAMP_ARRIVAL_CUTOFF"),
            ("Held", "Unavailable", "CART_EXPIRES"),
            ("Held", "Unavailable", "remove_item"),
            ("Held", "Not Yet Released", "CART_EXPIRES"),
            ("Held", "Not Yet Released", "remove_item"),
            ("Held", "Unavailable", "modify_campsite"),
            ("Held", "Not Yet Released", "modify_campsite"),
            ("Reserved", "Not Yet Released", "cancel_booking"),
            ("Reserved", "Not Yet Released", "change_booking"),
            ("Not Yet Released", "Held", "add_campsite"),
            ("Not Yet Released", "Held", "modify_campsite"),
            ("Not Yet Released", "Reserved", "change_booking"),
        ],
    ),
    "cart_item": _machine(
        ["Details", "In Cart", "Expired", "Removed", "Purchased"],
        [(stage, to, cause) for stage in ("Details", "In Cart") for to, cause in (("Expired", "CART_EXPIRES"), ("Removed", "remove_item"))]
        + [
            ("Details", "In Cart", "save_details"),
            ("In Cart", "In Cart", "save_details"),
            ("In Cart", "Details", "modify_campsite"),
            ("Details", "Details", "modify_campsite"),
            ("In Cart", "Purchased", "pay"),
        ],
    ),
    "reservation": _machine(
        ["Confirmed", "Cancelled", "Completed", "No-show"],
        [
            ("Confirmed", "Cancelled", "cancel_booking"),
            ("Confirmed", "Cancelled", "CAMP_CANCELLATION_POSTS"),
            ("Confirmed", "Confirmed", "change_booking"),
            ("Confirmed", "Completed", "RESERVATION_COMPLETES"),
        ],
    ),
    "ticket_inventory": _machine(
        ["Unreleased", "Released"],
        [
            ("Unreleased", "Released", "TICKET_BATCH_OPENS"),
        ],
    ),
    "session": _machine(
        ["Signed Out", "Signed In"],
        [
            ("Signed Out", "Signed In", "log_in"),
            ("Signed Out", "Signed In", "create_account"),
            ("Signed In", "Signed Out", "log_out"),
        ],
    ),
}
