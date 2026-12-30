"""Seeded airport data, flight plans and traffic streams for Skyfold."""

import math
import random

HOME = "XFHB"

# The shared naming and chart grammar keeps neighboring facilities navigable.
PLACES = (
    ("ACRV", "Cairnvale International", 2),
    ("AGLP", "Glassport Main", 4),
    ("ALRH", "Larkrush Regional", 1),
    ("AMRV", "Morrowvale International", 4),
    ("ASHM", "Ashmere Gateway", 4),
    ("ATBR", "Tarnbridge International", 2),
    ("BCKR", "Copperkeel Regional", 1),
    ("BDWY", "Briarwynd Airport", 1),
    ("BFEN", "Fenreach Regional", 3),
    ("BGRM", "Grimward Airport", 1),
    ("BLVT", "Levanton Gateway", 2),
    ("BMRG", "Breakmere Gateway", 3),
    ("BRPK", "Rookspine International", 4),
    ("BSDA", "Sandacre International", 2),
    ("CASH", "Ashfold Airport", 1),
    ("CDBK", "Driftbank City", 2),
    ("CDCR", "Dovecerne Regional", 1),
    ("CFWT", "Firwater Gateway", 3),
)
REGIONS = (
    (
        "D",
        "Northreach",
        (
            "Alderwych",
            "Highweir",
            "Kestrelhook",
            "Loamcairn",
            "Gullstrand",
            "Sablefen",
            "Driftwick",
            "Ivorybar",
            "Narrowdell",
            "Bronzewater",
            "Thornmark",
            "Juniper Inlet",
        ),
    ),
    (
        "E",
        "Eastridge",
        (
            "Brightmarsh",
            "Rimecross",
            "Wrenwater",
            "Cloudmere",
            "Tallowhurst",
            "Flintmoss",
            "Stonelark",
            "Pinehollow",
            "Silverquay",
            "Frostwich",
            "Cliffreach",
            "Hazelfirth",
        ),
    ),
    (
        "F",
        "Fenlands",
        (
            "Hearthwell",
            "Coldharrow",
            "Willowstade",
            "Ironwash",
            "Rookhaven",
            "Russet Bank",
            "Ambermere",
            "Violetbar",
            "Hawthorn Vale",
            "Northlarch",
            "Terncross",
            "Chalkwater",
        ),
    ),
    (
        "G",
        "Greencoast",
        (
            "Bramblegate",
            "Skykirk",
            "Fablewick",
            "Ochrebridge",
            "Cairnward",
            "Siltmouth",
            "Oysterbell",
            "Ravenfold",
            "Foxingley",
            "Elmspit",
            "Mosskeel",
            "Cragport",
        ),
    ),
    (
        "H",
        "High Basin",
        (
            "Westmorren",
            "Flaxbridge",
            "Cinderwash",
            "Larchbrae",
            "Quartz Vale",
            "Hemlock Ridge",
            "Birchstrath",
            "Glassbloom",
            "Plover Fen",
            "Fennelwick",
            "Copperbight",
            "Deerfoss",
        ),
    ),
    (
        "J",
        "Southridge",
        (
            "Peregrin Fell",
            "Cloverby",
            "Nightholt",
            "Snowharbor",
            "Mistwick",
            "Candlefir",
            "Asterlake",
            "Witch Hazel",
            "Bouldermere",
            "Whitegorse",
            "Redlime",
            "Crownweir",
        ),
    ),
    (
        "K",
        "Outer Cape",
        (
            "Dunlinden",
            "Sorrelward",
            "Rainshelf",
            "Longbarrow",
            "Caperock",
            "Glenroost",
            "Icemallow",
            "Rowantide",
            "Ashlumen",
            "East Bracken",
            "Tidewillow",
            "Grainwater",
        ),
    ),
)
TYPES = {
    "T96": ("M", 130, 355, 150, 1700, 2.5, 3.0),
    "V170": ("M", 115, 330, 135, 1800, 3.0, 3.0),
    "X42": ("M", 95, 270, 115, 1300, 2.5, 3.3),
    "E29": ("M", 115, 340, 140, 1900, 3.0, 3.0),
    "N310": ("H", 145, 360, 160, 1550, 2.0, 2.5),
    "T91": ("H", 150, 365, 165, 1400, 1.9, 2.4),
    "A60": ("J", 150, 370, 170, 1350, 1.7, 2.2),
    "K80": ("L", 75, 215, 92, 1000, 2.5, 3.5),
}
OPERATORS = {
    "VLA": ("Velora Air", 27, ("T96", "E29", "N310")),
    "MRQ": ("Marrow Quay Aviation", 21, ("V170", "T96", "X42")),
    "RVT": ("Rivett Jet", 17, ("E29", "T96")),
    "FLC": ("Fell Coast Regional", 12, ("X42", "V170", "K80")),
    "BLN": ("Baleen Freight", 9, ("N310", "T91")),
    "ATW": ("Asterwing", 7, ("T96", "E29", "T91")),
    "ZPH": ("Zephyrline", 5, ("T91", "N310", "A60")),
    "KST": ("Kestrel Charter", 2, ("K80", "V170")),
}
FIXES = {
    "ARVON": [-22.0, 15.0],
    "SELVY": [-13.2, 9.4],
    "HAVIK": [-9.0, 5.9],
    "KESRI": [-6.1, 6.1],
    "WHARF": [-2.2, 7.6],
    "TALEN": [2.25, 8.9],
    "PIVOT": [4.8, 7.5],
    "KEELI": [8.8, 9.6],
    "SILVO": [12.7, 12.7],
    "WEXON": [19.6, 20.1],
    "GULLI": [23.0, 11.5],
    "ATWEL": [36.5, 9.0],
    "ELVER": [30.8, 4.4],
    "FENRO": [23.2, 2.1],
    "IVRON": [15.0, 0.1],
    "MERIT": [10.5, -1.9],
    "AVENN": [7.5, -1.15],
    "DOVIK": [4.5, -0.9],
    "PEVRA": [2.5, -0.6],
    "DRAKE": [11.9, -5.8],
    "VERRO": [15.2, -9.8],
    "MORLA": [20.0, -13.9],
    "LODEN": [8.2, -11.2],
    "EBREN": [4.9, -8.4],
    "HEDRA": [-2.8, -8.5],
    "BRYER": [-8.2, -14.7],
    "TIRRO": [-14.6, -8.4],
    "CAVEN": [-12.4, 2.0],
    "NOLAN": [-18.5, -1.35],
    "LIRIK": [-7.1, 3.35],
    "DUSKO": [-4.1, 2.3],
    "KORAL": [1.95, 3.25],
    "TRIVO": [3.49, 5.4],
    "ONDEL": [18.5, -2.0],
    "RAKEL": [-5.8, -3.9],
    "WYLEN": [6.9, -15.7],
    "BARVA": [-3.4, 12.5],
    "SOREL": [0.0, 12.6],
    "ENNOR": [10.6, 2.9],
    "CIRRO": [15.5, 15.7],
    "ALUNA": [35.1, -3.5],
    "VAREK": [27.7, -10.2],
    "THANE": [26.2, -15.1],
    "NIRVA": [-21.6, 7.1],
    "KOPEL": [12.5, -13.1],
    "RUDEN": [-38.1, 14.3],
    "TIRVA": [10.6, 18.5],
    "LUMER": [28.1, 16.2],
    "ISLET": [2.2, -4.0],
    "MELRO": [7.2, -12.4],
    "NEMVI": [-6.2, -12.0],
    "TAVIK": [-19.9, -4.5],
    "ORDEN": [31.5, 15.0],
    "VESTA": [38.8, 4.8],
}
AIRWAYS = {
    "V703": ("RUDEN", "NIRVA", "HAVIK", "KORAL", "ENNOR", "GULLI", "ORDEN"),
    "Q729": ("TIRVA", "SOREL", "TRIVO", "PEVRA", "DRAKE", "VERRO", "THANE"),
    "V746": ("TAVIK", "RAKEL", "HEDRA", "EBREN", "VERRO", "VAREK"),
    "J734": ("ARVON", "SELVY", "HAVIK", "TRIVO", "IVRON", "FENRO", "ELVER"),
}
SID_ROWS = (
    ("CIRRA3", "Cirra", ("10", "19"), ("KORAL", "PIVOT", "CIRRO")),
    ("KEELI7", "Keel", ("1", "10", "19", "28"), ("TRIVO", "KEELI", "WEXON")),
    ("MERRO2", "Merrow", ("28",), ("DUSKO", "SELVY", "ARVON")),
    ("HAVIK8", "Havik", ("1", "10", "19", "28"), ("LIRIK", "HAVIK", "NIRVA")),
    ("NIRVA3", "Nirva", ("1", "28"), ("LIRIK", "CAVEN", "NIRVA")),
    ("RUDEN2", "Ruden", ("1", "28"), ("DUSKO", "NOLAN", "RUDEN")),
    ("SILVO3", "Silvo", ("10", "19"), ("TRIVO", "SILVO", "ORDEN")),
    ("FENRO4", "Fenreach", ("1", "28"), ("KORAL", "ENNOR", "FENRO")),
    ("EBREN2", "Ebren", ("28",), ("ISLET", "EBREN", "WYLEN")),
    ("PIVOT4", "Pivot", ("1",), ("TRIVO", "PIVOT", "TIRVA")),
    ("WEXON2", "Wexon", ("1", "28"), ("TRIVO", "KEELI", "CIRRO")),
    ("TIRRO4", "Tirro", ("28",), ("RAKEL", "TIRRO", "TAVIK")),
)
STAR_ROWS = (
    ("AUVEN2", "Auven", ("19",), ("WEXON", "SILVO", "PIVOT")),
    ("ARVON3", "Arvon", ("28",), ("ARVON", "SELVY", "HAVIK", "KORAL", "AVENN")),
    ("EBREN3", "Ebren", ("28",), ("WYLEN", "EBREN", "AVENN")),
    ("ELVER5", "Elver", ("28",), ("ATWEL", "ELVER", "FENRO", "AVENN")),
    ("MORLA9", "Morla", ("28",), ("MORLA", "VERRO", "DRAKE", "AVENN")),
    ("PEVRA2", "Pevra", ("19", "28"), ("THANE", "DRAKE", "PEVRA")),
    ("DOVIK3", "Dovik", ("1", "10", "19", "28"), ("ALUNA", "ONDEL", "DOVIK")),
    ("LIRIK1", "Lirik", ("1", "10", "19", "28"), ("RUDEN", "NIRVA", "LIRIK")),
    ("VERRO3", "Verro", ("28",), ("VAREK", "VERRO", "DRAKE", "AVENN")),
    ("TAVIK3", "Tavik", ("1", "10", "19", "28"), ("TAVIK", "TIRRO", "RAKEL")),
    ("CIRRO3", "Cirro", ("19",), ("ORDEN", "CIRRO", "TRIVO")),
    ("GULLI1", "Gulli", ("19",), ("LUMER", "GULLI", "ENNOR")),
    ("IVRON3", "Ivron", ("28",), ("VESTA", "ELVER", "IVRON", "AVENN")),
)


def _runways():
    result = {}
    for pavement, primary, reverse, hdg, x, y, length in (
        ("west-south", "28L", "10R", 280, 0.74, -0.29, 1.70),
        ("west-north", "28R", "10L", 280, 0.91, 0.26, 1.95),
        ("north-west", "1L", "19R", 10, -0.22, -0.61, 1.27),
        ("north-east", "1R", "19L", 10, 0.05, -0.58, 1.43),
    ):
        for end, reciprocal, heading, east, north in (
            (primary, reverse, hdg, x, y),
            (reverse, primary, (hdg + 180) % 360, x + math.sin(math.radians(hdg)) * length, y + math.cos(math.radians(hdg)) * length),
        ):
            result[end] = {
                "id": end,
                "pavement": pavement,
                "reciprocal": reciprocal,
                "heading": heading,
                "x": round(east, 5),
                "y": round(north, 5),
                "length": length,
                "group": end[:-1],
            }
    return result


def directory(rng):
    """A sorted directory backed by real selectable simulated facilities."""
    data = list(PLACES) + [(HOME, "Fogharbor International", 4)]
    for prefix, _, towns in REGIONS:
        used = set()
        for place in towns:
            code = prefix + "".join(c for c in place.upper() if c.isalpha())[:3]
            while code in used:
                code = code[:3] + chr(ord(code[-1]) + 1)
            used.add(code)
            traffic = rng.choices([1, 2, 3, 4], [52, 29, 14, 5])[0]
            suffix = {1: "Airport", 2: "Regional Airport", 3: "Gateway Airport", 4: "International Airport"}
            data.append((code, f"{place} {suffix[traffic]}", traffic))
    return {
        code: {
            "id": code,
            "name": name + (" Airport" if not name.endswith("Airport") else ""),
            "level": level,
            "operations": rng.randint(28 * level**3, 85 * level**3) * 100,
            "variation": rng.randint(1, 999999),
        }
        for code, name, level in sorted(data)
    }


def facility(entry):
    rng = random.Random(entry["variation"])
    code = entry["id"]
    home = code == HOME
    runways = _runways()
    fixes = {name: list(point) for name, point in FIXES.items()}
    if not home:
        runways = {
            end: runway
            for end, runway in runways.items()
            if entry["level"] >= 3 or runway["pavement"] in (("west-south", "north-west") if entry["level"] == 2 else ("west-south",))
        }
        for point in fixes.values():
            point[0] = round(point[0] * rng.uniform(0.89, 1.13), 3)
            point[1] = round(point[1] * rng.uniform(0.89, 1.13), 3)
    groups = {runway["group"] for runway in runways.values()}
    procedures = {}
    for kind, rows in (("SID", SID_ROWS), ("STAR", STAR_ROWS)):
        for index, (name, spoken, supported, path) in enumerate(rows):
            allowed = [group for group in supported if group in groups]
            if allowed and (home or index < entry["level"] * 3 + 2):
                restrictions = {
                    fix: {
                        "altitude": (3000 + offset * 1200 if kind == "SID" else 11000 - offset * 2300),
                        "speed": 250 if offset < 2 or kind == "SID" else 210,
                    }
                    for offset, fix in enumerate(path)
                }
                procedures[name] = {
                    "id": name,
                    "name": spoken,
                    "kind": kind,
                    "groups": allowed,
                    "fixes": list(path),
                    "restrictions": restrictions,
                }
    locality = entry["name"].split()[0]
    return {
        "id": code,
        "name": entry["name"],
        "radio": f"{locality} Approach",
        "region": next((region for prefix, region, _ in REGIONS if code.startswith(prefix)), "Greymantle Coast"),
        "operations": entry["operations"],
        "level": entry["level"],
        "elevation": rng.randint(9, 24)
        if home
        else rng.choices([rng.randint(8, 120), rng.randint(180, 680), rng.randint(850, 2400)], [6, 3, 1])[0],
        "ceiling": 19000,
        "runways": runways,
        "fixes": fixes,
        "procedures": procedures,
        "airways": {name: list(path) for name, path in AIRWAYS.items()},
        "preferred_arrivals": [end for end in ("28L", "28R") if end in runways],
        "preferred_departures": [end for end in ("28L", "1L", "1R") if end in runways],
        "neighbors": [other for other in (HOME, "BMRG", "BFEN") if other != code],
        "chart_seed": 91 if home else entry["variation"],
    }


def runway_point(runway, distance, lateral=0):
    """Point along the outbound final course of a runway, in local east/north NM."""
    angle = math.radians(runway["heading"])
    return (
        runway["x"] - distance * math.sin(angle) + lateral * math.cos(angle),
        runway["y"] - distance * math.cos(angle) - lateral * math.sin(angle),
    )


def procedure_for(airport, kind, runway, preferred=None):
    options = {
        name: procedure
        for name, procedure in airport["procedures"].items()
        if procedure["kind"] == kind and airport["runways"][runway]["group"] in procedure["groups"]
    }
    return options.get(preferred) or next(iter(options.values()))


def make_flight(rng, airport, category, *, callsign=None, runway=None, status=None, **overrides):
    """Produce a complete independent flight record. Override coordinates/clearances for a scenario."""
    if category not in ("arrival", "departure", "overflight"):
        raise ValueError(f"Unknown flight category {category!r}")
    if runway is None:
        runway = rng.choice(airport["preferred_departures" if category == "departure" else "preferred_arrivals"])
    if runway not in airport["runways"]:
        raise ValueError(f"Unknown runway {runway!r}")
    operator = rng.choices(list(OPERATORS), weights=[value[1] for value in OPERATORS.values()])[0]
    model = rng.choice(OPERATORS[operator][2])
    wake, lo, hi, landing, vertical, accel, turn = TYPES[model]
    kind = "SID" if category == "departure" else "STAR"
    options = [
        proc for proc in airport["procedures"].values() if proc["kind"] == kind and airport["runways"][runway]["group"] in proc["groups"]
    ]
    procedure = rng.choice(options)
    path = list(procedure["fixes"])
    outside = rng.choice([code for code in ("ACRV", "AGLP", "BMRG", "BFEN", "BRPK", "CFWT", HOME) if code != airport["id"]])
    ground = category == "departure"
    status = status or ("parked" if ground else "airborne")
    active_route = [] if ground else list(path)
    x, y = rng.uniform(-0.50, 0.25), rng.uniform(-0.45, 0.25)
    if not ground:
        x, y = airport["fixes"][path[0]]
        x *= rng.uniform(1.08, 1.25)
        y *= rng.uniform(1.08, 1.25)
        radius = math.hypot(x, y)
        if radius > 40.8:
            x, y = x * 40.8 / radius, y * 40.8 / radius
    if category == "overflight":
        destination = next(code for code in ("BFEN", "BMRG", "AGLP") if code not in (outside, airport["id"]))
    else:
        destination = outside if ground else airport["id"]
    altitude = airport["elevation"] if ground else rng.randrange(8000, 17501, 100)
    actual_runway = airport["runways"][runway]
    if status == "hold_short":
        x, y = runway_point(actual_runway, 0.07, 0.09)
    flight = {
        "callsign": callsign or f"{operator}{rng.randint(26, 9879)}",
        "airport": airport["id"],
        "category": category,
        "status": status,
        "operator": operator,
        "model": model,
        "wake": wake,
        "rules": rng.choices(["I", "V"], [99, 1])[0],
        "squawk": f"{rng.randint(512, 4030):04o}",
        "cid": f"{rng.randint(100, 999):03d}",
        "origin": airport["id"] if ground else outside,
        "destination": destination,
        "created": 0.0,
        "updated": 0.0,
        "airborne_since": None if status in ("parked", "taxiing", "hold_short", "rolling") else -90.0,
        "x": x,
        "y": y,
        "altitude": altitude,
        "heading": actual_runway["heading"] if ground else 130.0,
        "speed": 0.0 if ground else min(hi, rng.randrange(275, 351, 5)),
        "anchor": 0.0,
        "vx": 0.0,
        "vy": 0.0,
        "vz": 0.0,
        "turn_rate": 0.0,
        "speed_rate": 0.0,
        "target_heading": None,
        "turn_direction": None,
        "target_speed": None,
        "target_altitude": None if ground else rng.choice([8000, 9000, 11000, 12000]),
        "expedite": False,
        "minimum_speed": lo,
        "maximum_speed": hi,
        "landing_speed": landing,
        "vertical_rate": vertical,
        "acceleration": accel,
        "turn_limit": turn,
        "filed_altitude": rng.choice([31000, 33000, 35000, 37000, 39000, 41000]) if ground else math.ceil(altitude / 1000) * 1000,
        "filed_runway": runway,
        "runway": runway,
        "approach": None,
        "filed_procedure": procedure["id"],
        "filed_route": path,
        "procedure": None if ground else procedure["id"],
        "route": active_route,
        "route_end_heading": None,
        "route_mode": "heading" if ground else "route",
        "filed_clearance": False,
        "via": None,
        "restrictions": {},
        "hold": None,
        "holds": {},
        "legs_completed": [],
        "action_at": None,
        "ready_since": 0.0 if status == "hold_short" else None,
        "scratch": "",
        "leader": [8, 2],
        "halo": None,
        "trail": [],
        "strip": True,
        "final_gate": False,
    }
    flight.update(overrides)
    if category == "departure" and status in ("parked", "hold_short"):
        flight["speed"] = 0.0
    else:
        flight["speed"] = min(flight["speed"], flight["maximum_speed"])
    return flight


def opening_traffic(rng, airport):
    ends = list(reversed(airport["preferred_departures"]))
    departures = [
        make_flight(rng, airport, "departure", runway=ends[i % len(ends)], x=x, y=y, leader=leader, created=-rng.randint(20, 90) + i * 90)
        for i, (x, y, leader) in enumerate(((0.72, -0.28, [7, 3]), (0.18, -0.28, [8, 4]), (0.49, -0.1, [9, 3])))
    ]
    for i, flight in enumerate(departures):
        flight["created"] = -75 + i * 12 - rng.randint(0, 8)
    if airport["id"] == HOME:
        filed = airport["procedures"]["WEXON2"]
        departures[0].update(filed_procedure=filed["id"], filed_route=list(filed["fixes"]))
    target = airport["preferred_arrivals"][0]
    arrivals = [
        make_flight(
            rng,
            airport,
            "arrival",
            runway=target,
            x=-16.15 + rng.uniform(-0.35, 0.35),
            y=11.8 + rng.uniform(-0.3, 0.3),
            heading=127.0,
            altitude=rng.randrange(14900, 15400, 100),
            target_altitude=11000,
            speed=345.0,
            route=["HAVIK", "KORAL", "AVENN"],
            filed_route=["ARVON", "SELVY", "HAVIK", "KORAL", "AVENN"],
            filed_procedure="ARVON3",
            procedure="ARVON3",
            created=-48.0,
            airborne_since=-1200.0,
        ),
        make_flight(
            rng,
            airport,
            "arrival",
            runway=airport["preferred_arrivals"][-1],
            x=33.5 + rng.random() * 0.55,
            y=3.25 + rng.uniform(-0.17, 0.17),
            heading=239.0,
            altitude=rng.randrange(8800, 9500, 100),
            target_altitude=8000,
            speed=290.0,
            route=["FENRO", "IVRON", "AVENN"],
            created=-29.0,
            strip=False,
            airborne_since=-1600.0,
            filed_procedure="ELVER5",
            procedure="ELVER5",
            filed_route=["ATWEL", "ELVER", "FENRO", "IVRON", "AVENN"],
        ),
    ]
    flights = departures + arrivals
    used = set()
    for flight in flights:
        prefix = flight["operator"]
        while flight["callsign"] in used:
            flight["callsign"] = f"{prefix}{rng.randint(26, 9879)}"
        used.add(flight["callsign"])
    return flights


def spawn_times(rng, method, rate, duration, *, period=1800, offset=0, variation=0, category="arrival", speed=250, entrail=(5.5, 10)):
    """Return positive radar seconds. Rate is aircraft/hour, period and offset are seconds."""
    if method not in ("random", "cyclic", "wave", "surge") or rate <= 0 or period <= 0 or variation < 0:
        raise ValueError("Invalid traffic stream")
    t = 0.0
    result = []
    while t < duration:
        phase = ((t + offset) % period) / period
        if method == "random":
            delay = rng.expovariate(rate / 3600)
        elif method == "cyclic":
            factor = 1 - 4 * abs(((phase + 0.25) % 1) - 0.5)
            delay = 3600 / max(0.1, rate + variation * factor)
        elif method == "wave":
            delay = 3600 / max(0.1, rate + variation * math.sin(2 * math.pi * phase))
        elif category == "departure":
            share = min(0.75, rate * 10 / 3600)
            delay = 10 if phase < share else max(15, period * (1 - phase))
        else:
            close, far = entrail
            minimum, maximum = speed / far, speed / close
            share = min(1, max(0, (rate - minimum) / (maximum - minimum))) if maximum > minimum else 1
            delay = 3600 * (close if phase < share else far) / speed
        t += max(1.0, delay)
        if t < duration:
            result.append(round(t, 3))
    return result


def traffic_plan(rng, airport, duration=1800):
    streams = [
        ("departure", "surge", 18, 290, rng.randint(5, 55)),
        ("arrival", "random", 24, 640, rng.randint(10, 65)),
        ("arrival", "wave", 15, 750, rng.randint(54, 115)),
        ("departure", "cyclic", 12, 840, rng.randint(22, 80)),
        ("overflight", "random", 9, 1100, rng.randint(38, 140)),
    ]
    scheduled = []
    factor = 0.62 + 0.13 * airport["level"]
    for category, method, rate, period, first in streams:
        offsets = spawn_times(
            rng, method, rate * factor, duration, period=period, variation=4, offset=rng.uniform(0, 60), category=category
        )
        times = [float(first)] + [offset + first for offset in offsets if offset + first < duration]
        for at in times:
            flight = make_flight(rng, airport, category, created=at)
            if category == "arrival" and "28R" in airport["preferred_arrivals"]:
                end = "28R" if flight["y"] >= 0 else "28L"
                flight.update(runway=end, filed_runway=end)
                if end == "28R" and flight["route"][-1] == "AVENN":
                    flight["route"][-1] = "MERIT"
            if category == "overflight":
                flight.update(
                    route=["ATWEL", "NIRVA"],
                    target_altitude=12000,
                    strip=True,
                    origin="ACRV" if airport["id"] != "ACRV" else "AGLP",
                    destination="BMRG" if airport["id"] != "BMRG" else "BFEN",
                )
            scheduled.append({"at": at, "flight": flight})
    return sorted(scheduled, key=lambda item: item["at"])


def history(rng, airport):
    """Prior shifts with normal, diverted, failed and missed-approach movements."""
    archive = {}
    activity = []
    for day in range(1, 16):
        count = rng.randint(7, 16) + (rng.randint(3, 15) if day % 4 in (0, 1) else 0)
        for _ in range(count):
            at = -(day * 86400 + rng.randint(0, 7200) + rng.choice([25200, 50400, 54000, 64800]))
            category = rng.choices(["arrival", "departure", "overflight"], [49, 46, 5])[0]
            flight = make_flight(rng, airport, category)
            failed = rng.random() < 0.075
            result = "landed" if category == "arrival" and not failed else "exited"
            identity = f"{flight['callsign']}/{-at}"
            archive[identity] = {
                "id": identity,
                "callsign": flight["callsign"],
                "operator": flight["operator"],
                "category": category,
                "airport": airport["id"],
                "origin": flight["origin"],
                "destination": flight["destination"],
                "runway": flight["runway"],
                "procedure": flight["filed_procedure"],
                "model": flight["model"],
                "status": result,
                "created": at - rng.randint(280, 700),
                "updated": at,
                "score": 0 if category == "overflight" else ((-20 if category == "arrival" else -10) if failed else 10),
            }
            if result == "landed" and rng.random() < 0.07:
                activity.append({"flight": identity, "at": at - rng.randint(85, 245), "event": "GO_AROUND"})
            activity.append({"flight": identity, "at": at, "event": "LANDING" if result == "landed" else "SECTOR_EXIT"})
    return archive, sorted(activity, key=lambda item: item["at"])
