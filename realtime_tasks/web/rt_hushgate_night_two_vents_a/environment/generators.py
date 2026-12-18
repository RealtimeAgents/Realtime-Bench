"""Seeded fixtures, credentials, domestic traffic and recorder history."""

from __future__ import annotations

import calendar
import hashlib

ALARM_ID = "alarm_control_panel.hushgate"
SIREN_ID = "switch.siren"
AREA_ID = "residence"
MODES = {
    "armed_away": "Armed away",
    "armed_home": "Armed home",
    "armed_night": "Armed night",
    "armed_vacation": "Armed vacation",
    "armed_custom_bypass": "Armed custom bypass",
}
FLAGS = ("exit_delay", "entry_delay", "always_on", "allow_open", "arm_after_closing", "trigger_unavailable")
TYPES = ("door", "window", "motion", "tamper", "environmental", "")
STATES = ("off", "on", "unavailable", "unknown")
EVENT_LABELS = {
    "armed": "Alarm is armed",
    "disarmed": "Alarm is disarmed",
    "arming": "Exit delay started",
    "pending": "Entry delay started",
    "triggered": "Alarm is triggered",
    "failed": "Failed to arm",
    "trigger_cleared": "Alarm is no longer triggered",
}

FIXTURES = (
    ("front_door", ("Front Door", "Main Entry Door", "Porch Door"), "door", "Entry", "perimeter"),
    ("back_door", ("Back Door", "Patio Door", "Garden Door"), "door", "Rear entry", "perimeter"),
    ("garage_door", ("Garage Door", "Carport Door", "Garage Entry"), "garage_door", "Garage", "perimeter"),
    ("living_window", ("Living Room Window", "Bay Window", "Lounge Window"), "window", "Living room", "perimeter"),
    ("bedroom_window", ("Bedroom Window", "Upstairs Window", "Primary Bedroom Window"), "window", "Bedroom", "perimeter"),
    ("hall_motion", ("Hallway Motion", "Entry Hall Motion", "Foyer Motion"), "motion", "Entry", "interior"),
    ("living_motion", ("Living Room Motion", "Lounge Motion", "Family Room Motion"), "motion", "Living room", "interior"),
    ("kitchen_smoke", ("Kitchen Smoke", "Kitchen Smoke Detector", "Kitchen Smoke Alarm"), "smoke", "Kitchen", "safety"),
    ("study_window", ("Study Window", "Office Window"), "window", "Study", "perimeter"),
    ("utility_motion", ("Utility Motion", "Laundry Motion"), "motion", "Utility room", "interior"),
    ("workshop_tamper", ("Workshop Cabinet Tamper", "Tool Cabinet Tamper"), "tamper", "Garage", "perimeter"),
    ("laundry_leak", ("Laundry Leak Sensor", "Utility Room Leak Sensor"), "moisture", "Utility room", "safety"),
    ("garage_co", ("Garage Carbon Monoxide", "Garage CO Detector"), "carbon_monoxide", "Garage", "safety"),
    ("pantry_door", ("Pantry Door", "Pantry Contact"), "door", "Kitchen", "interior"),
    ("guest_window", ("Guest Room Window", "Spare Bedroom Window"), "window", "Guest room", "perimeter"),
    ("landing_motion", ("Landing Motion", "Upper Hall Motion"), "motion", "Landing", "interior"),
    ("side_gate", ("Side Gate", "Driveway Gate"), "opening", "Garden", "perimeter"),
)
DEVICE_TYPE = {
    "door": "door",
    "garage_door": "door",
    "lock": "door",
    "opening": "door",
    "window": "window",
    "motion": "motion",
    "moving": "motion",
    "occupancy": "motion",
    "presence": "motion",
    "tamper": "tamper",
    "sound": "tamper",
    "vibration": "tamper",
    "carbon_monoxide": "environmental",
    "gas": "environmental",
    "heat": "environmental",
    "moisture": "environmental",
    "smoke": "environmental",
    "safety": "environmental",
}
PEOPLE = (
    ("Mara Quinn", "Ravi Vale", "Nia Sato", "Ilan Ford", "Talia Chen", "Milo Finch", "Anya Reed", "Lena Ash"),
    ("Devon Bell", "Elise Hart", "Morgan Lane", "Caro Lin", "Kellan Shaw", "Ren Ito", "Nora Keene", "Ivo Costa"),
    ("Pet sitter", "House sitter", "Dog walker"),
)


def sensor_id(slug):
    return f"binary_sensor.{slug}"


def type_defaults(sensor_type):
    modes = []
    if sensor_type in ("door", "window", "tamper"):
        modes = list(MODES)[:4]
    elif sensor_type == "motion":
        modes = ["armed_away", "armed_vacation"]
    return {
        "modes": modes,
        "auto_bypass": [],
        "exit_delay": sensor_type == "motion",
        "entry_delay": sensor_type in ("door", "motion"),
        "always_on": sensor_type == "environmental",
        "allow_open": False,
        "arm_after_closing": sensor_type == "door",
        "trigger_unavailable": False,
    }


def draw_sensors(rng):
    """Return all discoverable sensors in fixture order, with the first eight configured."""
    result = {}
    for index, (slug, names, device_class, area, label) in enumerate(FIXTURES):
        entity_id = sensor_id(slug)
        name = rng.choice(names)
        sensor_type = DEVICE_TYPE[device_class]
        result[entity_id] = {
            "id": entity_id,
            "name": name,
            "device_class": device_class,
            "type": sensor_type,
            "area": area,
            "device": name,
            "labels": [label],
            "state": "off",
            "updated_at": -86400.0,
            "configured": index < 8,
            "enabled": index < 8,
            **type_defaults(sensor_type),
        }
    result[sensor_id("front_door")]["exit_delay"] = True
    result[sensor_id("garage_door")]["arm_after_closing"] = False
    result[sensor_id("back_door")]["arm_after_closing"] = False
    result[sensor_id("bedroom_window")]["modes"].remove("armed_night")
    return result


def draw_users(rng):
    """Return setup rows including plaintext credentials for scenario instructions."""
    codes = rng.sample(range(1000, 10000), k=len(PEOPLE))
    return {
        user_id: {
            "name": rng.choice(pool),
            "code": str(codes[index]),
            "enabled": True,
            "can_arm": True,
            "can_disarm": index < 2,
            "created_at": -86400.0 * (180 - 42 * index),
        }
        for index, (user_id, pool) in enumerate(zip(("resident_owner", "resident_partner", "resident_helper"), PEOPLE, strict=True))
    }


def digest_code(salt, code):
    return hashlib.sha256(f"{salt}:{code}".encode()).hexdigest()


def user_salt(rng):
    return f"{rng.getrandbits(96):024x}"


def draw_targets(users):
    result = {}
    for key, name, kind, area in (
        (SIREN_ID, "Siren", "switch", "Entry"),
        ("switch.entry_chime", "Entry Chime", "switch", "Entry"),
        ("light.porch", "Porch Light", "light", "Entry"),
        ("light.driveway", "Driveway Lights", "light", "Garage"),
        ("light.hall", "Hall Lights", "light", "Entry"),
        ("input_boolean.alarm_lamp", "Alarm Indicator", "input_boolean", "Living room"),
        ("script.flash_lights", "Flash Exterior Lights", "script", "Garden"),
        ("notify.persistent", "Persistent notification", "notify", "Residence"),
        ("notify.kitchen_tablet", "Kitchen Tablet", "notify", "Kitchen"),
        ("notify.hall_tablet", "Entry Tablet", "notify", "Entry"),
    ):
        result[key] = {
            "id": key,
            "name": name,
            "kind": kind,
            "area": area,
            "state": None if kind == "notify" else "off",
            "updated_at": -86400.0,
        }
    for user_id, user in users.items():
        if user_id == "resident_helper":
            continue
        key = f"notify.{user_id}"
        result[key] = {
            "id": key,
            "name": f"{user['name'].split()[0]}'s phone",
            "kind": "notify",
            "area": "Residence",
            "state": None,
            "updated_at": -86400.0,
        }
    return result


def draw_rules():
    result = {}
    for key, kind, name, event, target, title, message, turn_on in (
        (
            "rule_entry",
            "notification",
            "Entry delay started",
            "pending",
            "notify.resident_owner",
            "Entry delay started",
            "The alarm will trigger in {{delay}} seconds.",
            None,
        ),
        ("rule_trigger", "notification", "Alarm triggered", "triggered", "notify.persistent", "Alarm triggered", "{{open_sensors}}.", None),
        ("rule_siren_off", "action", "Siren off", "trigger_cleared", SIREN_ID, "", "", False),
        ("rule_siren_on", "action", "Siren on", "triggered", SIREN_ID, "", "", True),
    ):
        result[key] = {
            "id": key,
            "kind": kind,
            "name": name,
            "event": event,
            "target": target,
            "enabled": True,
            "modes": [],
            "title": title,
            "message": message,
            "turn_on": turn_on,
            "created_at": -86400.0 * 41,
        }
    return result


def draw_epoch(rng):
    """The episode starts during early afternoon UTC on a seeded autumn day."""
    return calendar.timegm((2026, 11, rng.randint(4, 26), 13, rng.randint(0, 22), rng.randint(0, 59)))


def ambient_timeline(rng, sensors):
    """Ordinary movement, with bursts and long gaps; fixture reports use absolute episode seconds."""
    motion = [key for key, sensor in sensors.items() if sensor["type"] == "motion"]
    if not motion:
        return []
    events = []
    first = rng.uniform(38, 84)
    for index, at in enumerate((first, first + rng.uniform(31, 48), rng.uniform(184, 250))):
        key = rng.choice(motion)
        if index == 0 and sensor_id("utility_motion") in motion:
            key = sensor_id("utility_motion")
        for instant, value in ((at, "on"), (at + rng.uniform(4, 14), "off")):
            events.append({"at": round(instant, 2), "type": "SENSOR_CHANGED", "args": {"sensor": key, "state": value}})
    return events


def passage(rng, sensor, start, duration=(6, 19)):
    """Pairs of timeline edges for a normal entry or exit, leaving the contact closed."""
    end = round(start + rng.uniform(*duration), 2)
    return [
        {"at": float(start), "type": "SENSOR_CHANGED", "args": {"sensor": sensor, "state": "on"}},
        {"at": end, "type": "SENSOR_CHANGED", "args": {"sensor": sensor, "state": "off"}},
    ]


def recorder_history(rng, sensors, users, targets, days=10):
    """Seed the current morning and available prior days of household activity."""
    rows = []

    def item(at, entity_id, state, who=None, via=None, detail=None):
        entity = sensors.get(entity_id) or targets.get(entity_id)
        name = entity["name"] if entity else "Hushgate"
        kind = "alarm" if entity is None else entity.get("type") or entity.get("kind") or "sensor"
        rows.append(
            {
                "id": f"history_{len(rows) + 1}",
                "at": float(at),
                "entity_id": entity_id,
                "name": name,
                "kind": kind,
                "state": state,
                "actor_id": who,
                "actor": users[who]["name"] if who in users else None,
                "via": via,
                "detail": detail,
            }
        )

    def pulse(sensor, at, length, who=None):
        if sensor in sensors:
            item(at, sensor, "on", who)
            item(at + length, sensor, "off", who)

    physical = [key for key, s in sensors.items() if s["type"] != "environmental"]
    front, rear = sensor_id("front_door"), sensor_id("back_door")
    owner = "resident_owner"
    partner = "resident_partner"
    for day in range(days - 1, -1, -1):
        base = -day * 86400
        morning = base - rng.randint(12600, 20500)
        leave = morning + rng.randint(900, 2700)
        arrive = (base + rng.randint(12400, 23000)) if day else -rng.randint(2100, 2550)
        resident = rng.choice((owner, partner))
        if day == days - 1:
            item(morning - 60, ALARM_ID, "disarmed")
            item(morning - 60, SIREN_ID, "off")
            for key in sensors:
                item(morning - 60, key, "off")
        for _ in range(rng.randint(4, 11)):
            if not physical:
                break
            at = morning + rng.randint(0, 660)
            key = rng.choice(physical)
            if at > max((row["at"] for row in rows if row["entity_id"] == key), default=-1e9):
                pulse(key, at, rng.randint(4, 18), resident if rng.random() < 0.35 else None)
        if day % 7 == 4:
            # A short setup is intentionally cancelled before the original exit deadline.
            item(leave - 70, ALARM_ID, "arming", owner)
            item(leave - 58, ALARM_ID, "disarmed", owner)
        item(leave, ALARM_ID, "arming", resident)
        end = rng.randint(19, 32)
        pulse(front, leave + 5, end - 5, resident)
        item(leave + end + 5, ALARM_ID, "armed_away", resident)
        pulse(front, arrive, 11, resident)
        item(arrive, ALARM_ID, "pending")
        if day == 3:
            item(arrive + 30, ALARM_ID, "triggered", detail=front)
            item(arrive + 30, SIREN_ID, "on", via="Switch")
            item(arrive + 46, ALARM_ID, "disarmed", resident)
            item(arrive + 46, SIREN_ID, "off", via="Switch")
        else:
            item(arrive + rng.randint(14, 25), ALARM_ID, "disarmed", resident)
        if day:
            for _ in range(rng.randint(11, 26)):
                if not physical:
                    break
                key = rng.choice(physical)
                at = arrive + rng.randint(600, 9100)
                if at > max((row["at"] for row in rows if row["entity_id"] == key), default=-1e9):
                    pulse(key, at, rng.randint(4, 20))
            night = base + 35200
            item(night, ALARM_ID, "armed_night", partner)
            item(night + 24000, ALARM_ID, "disarmed", owner)
        else:
            pulse(rear, -rng.randint(360, 490), 14, partner)
            pulse(sensor_id("hall_motion"), -rng.randint(84, 160), 9)
    if sensor_id("bedroom_window") in sensors:
        item(-6240, sensor_id("bedroom_window"), "unavailable")
        item(-6198, sensor_id("bedroom_window"), "off")
    return sorted(rows, key=lambda row: row["at"])
