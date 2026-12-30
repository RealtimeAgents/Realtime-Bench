"""Seeded fixtures for Nightbell and for scenarios using its responder console."""

from datetime import datetime, timezone
import re

EPOCH = int(datetime(2026, 11, 18, 8, 58, tzinfo=timezone.utc).timestamp())
DAY = 86400
WEEK = 7 * DAY
USER = "usr_vale"
TYPES = ("Base Incident", "Security Event")
SEVERITIES = ("info", "warning", "error", "critical")
MODES = ("high", "low", "dynamic", "support")
TIMERS = (300, 600, 900, 1800, 3600, 7200)
TIME_ZONES = {"UTC": 0, "UTC-08:00": -480, "UTC-05:00": -300, "UTC+01:00": 60, "UTC+05:30": 330, "UTC+09:00": 540}

TEAM_ROWS = (
    ("web", "Commerce Edge", ("vale", "arden", "saye", "linden"), False, "customer-facing"),
    ("data", "Data Reliability", ("navarro", "bell", "sato", "dane"), False, "storage"),
    ("stream", "Event Transport", ("kerr", "morrow", "desai"), False, "messaging"),
    ("network", "Traffic Engineering", ("dorr", "farah", "ellis"), False, "networking"),
    ("payments", "Payment Operations", ("hollis", "nasser", "arden"), False, "revenue"),
    ("identity", "Identity Systems", ("rusk", "devan", "morrow"), False, "authentication"),
    ("fulfillment", "Fulfillment Systems", ("saye", "reed", "chen"), False, "logistics"),
    ("security", "Trust Operations", ("kline", "alba"), True, "restricted"),
    ("analytics", "Reporting Systems", ("severn", "linden", "dane"), False, "reporting"),
)
USER_ROWS = (
    ("vale", "Rowan Vale"),
    ("arden", "Mina Arden"),
    ("saye", "Ivo Saye"),
    ("linden", "Nell Linden"),
    ("navarro", "Mara Navarro"),
    ("bell", "Theo Bell"),
    ("sato", "Aya Sato"),
    ("dane", "Leo Dane"),
    ("kerr", "Elin Kerr"),
    ("morrow", "Ben Morrow"),
    ("desai", "Sima Desai"),
    ("dorr", "Pia Dorr"),
    ("farah", "Samir Farah"),
    ("ellis", "Mika Ellis"),
    ("hollis", "Ari Hollis"),
    ("nasser", "Zia Nasser"),
    ("rusk", "Inez Rusk"),
    ("devan", "Oren Devan"),
    ("reed", "June Reed"),
    ("chen", "Milo Chen"),
    ("kline", "Nia Kline"),
    ("alba", "Remy Alba"),
    ("severn", "Sera Farrow"),
)
SERVICE_ROWS = (
    ("gateway", "Storefront Gateway", "web", "Storefront", ("query", "ledger", "routing"), 35, "high"),
    ("basket", "Basket API", "web", "Storefront", ("ledger", "query", "cache", "queue"), 20, "dynamic"),
    ("catalog", "Catalog Search", "web", "Storefront", ("query", "index"), 10, "dynamic"),
    ("images", "Media Origin", "web", "Storefront", ("routing",), 3, "low"),
    ("ledger", "Order Ledger", "data", "Data Platform", ("replica", "volumes"), 22, "dynamic"),
    ("query", "Query Router", "data", "Data Platform", ("ledger", "cache"), 15, "high"),
    ("replica", "Replication Plane", "data", "Data Platform", ("volumes",), 11, "high"),
    ("volumes", "Volume Broker", "data", "Data Platform", (), 3, "low"),
    ("cache", "Regional Cache", "data", "Data Platform", ("volumes",), 12, "dynamic"),
    ("index", "Index Workers", "stream", "Data Platform", ("stream",), 9, "low"),
    ("stream", "Event Relay", "stream", "Fulfillment", ("queue",), 13, "dynamic"),
    ("queue", "Queue Brokers", "stream", "Fulfillment", ("routing",), 8, "high"),
    ("routing", "Edge Routing", "network", "Traffic Platform", (), 10, "dynamic"),
    ("dns", "Regional DNS", "network", "Traffic Platform", ("routing",), 3, "high"),
    ("policy", "Ingress Policy", "network", "Traffic Platform", ("dns",), 2, "low"),
    ("settlement", "Settlement Jobs", "payments", "Payments", ("ledger", "queue"), 9, "support"),
    ("payments", "Payment Authorizer", "payments", "Payments", ("settlement", "identity"), 12, "high"),
    ("identity", "Session Authority", "identity", "Identity", ("cache",), 9, "high"),
    ("token", "Token Exchange", "identity", "Identity", ("identity",), 4, "dynamic"),
    ("dispatch", "Dispatch Gateway", "fulfillment", "Fulfillment", ("queue", "ledger"), 9, "high"),
    ("labels", "Label Renderer", "fulfillment", "Fulfillment", ("dispatch",), 5, "low"),
    ("audit", "Audit Vault", "security", "Trust", ("volumes",), 3, "high"),
    ("trust", "Risk Event Intake", "security", "Trust", ("queue",), 4, "dynamic"),
    ("report", "Revenue Extracts", "analytics", "Reporting", ("ledger",), 6, "support"),
    ("exports", "Warehouse Export", "analytics", "Reporting", ("report",), 4, "low"),
    ("legacy", "Legacy Feed", "stream", "Reporting", (), 1, "low"),
    ("sandbox", "Replay Lab", "data", "Data Platform", ("queue",), 1, "low"),
    ("cron", "Weather Import", "analytics", "Reporting", (), 1, "low"),
)
MONITORS = (
    ("p95 latency above {n} ms", "latency", "warning", "Latency rose above the monitor threshold."),
    ("5xx error rate above {n}%", "availability", "error", "The synthetic probe saw repeated upstream errors."),
    ("connection pool exhausted", "database", "critical", "Clients are timing out while borrowing a connection."),
    ("probe timing out", "availability", "error", "Multiple regional probes failed in the same check."),
    ("retry queue depth above {n}", "queue", "warning", "Retries are accumulating faster than consumers drain."),
    ("replica lag above {n} s", "replication", "warning", "Apply delay is above the configured threshold."),
    ("health check failed in {zone}", "availability", "critical", "The service missed consecutive health checks."),
    ("work queue consumer stalled", "queue", "error", "No progress was observed during the sampling window."),
    ("certificate rotation due", "tls", "info", "The current certificate is approaching its rotation date."),
    ("unexpected leader election", "database", "error", "The active leader changed during the last sample."),
    ("request timeout from {zone}", "latency", "error", "Client requests exceeded their configured timeouts."),
    ("validation failures in {zone}", "data-quality", "warning", "The latest batch exceeded its failure threshold."),
)
ZONES = ("bay-1", "moor-2", "ridge-3", "cove-1")


def support_hours():
    return {"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "17:00", "zone": "UTC", "during": "high", "outside": "low", "raise": False}


def assignment_rule(delay, *targets):
    return {"delay": delay, "targets": [{"kind": kind, "id": ident} for kind, ident in targets]}


def directory(rng, now, delay):
    """Create a connected inventory. Delays are product seconds and now is an absolute timestamp."""
    teams = {}
    users = {}
    for suffix, name in USER_ROWS:
        uid = f"usr_{suffix}"
        users[uid] = {
            "id": uid,
            "name": name,
            "role": "Responder",
            "active": True,
            "teams": [],
            "email": f"{name.lower().replace(' ', '.')}@nightbell.example",
            "high": [{"channel": "Push", "delay": 0}, {"channel": "Phone", "delay": 60}, {"channel": "SMS", "delay": 120}],
            "low": [{"channel": "Email", "delay": 0}],
        }
    users["usr_alba"]["role"] = "Observer"
    policies = {}
    schedules = {}
    shift_boundary = (now // DAY) * DAY + 9 * 3600
    for index, (slug, name, people, private, tag) in enumerate(TEAM_ROWS):
        tid = f"team_{slug}"
        members = [f"usr_{name}" for name in people]
        teams[tid] = {"id": tid, "name": name, "tags": [tag], "private": private, "members": members}
        for uid in members:
            users[uid]["teams"].append(tid)
        pid = f"ep_{slug}"
        sid = f"sch_{slug}"
        rotation = members[:3]
        active_index = 0 if slug in ("web", "data") else rng.randrange(len(rotation))
        # Seed the roster around the episode with the ordinary rotation already in progress.
        boundary = shift_boundary + (0 if slug in ("network", "fulfillment") else (index + 1) * DAY)
        layers = [
            [
                {
                    "start": boundary + week * WEEK,
                    "end": boundary + (week + 1) * WEEK,
                    "user": rotation[(active_index + week + 1) % len(rotation)],
                }
                for week in range(-14, 10)
            ]
        ]
        if slug in ("stream", "fulfillment"):
            layers.append([{"start": boundary - DAY, "end": boundary + 8 * 3600, "user": members[-1]}])
        schedules[sid] = {"id": sid, "name": f"{name} Primary", "team": tid, "policy": pid, "layers": layers}
        first_delay = delay if slug == "web" else rng.choice((180, 240, 300, 300, 420))
        primary = (("schedule", sid),)
        if slug == "network":
            primary += (("user", members[-1]),)
        levels = [assignment_rule(first_delay, *primary), assignment_rule(rng.choice((180, 300, 300, 420)), ("user", members[1]))]
        if slug in ("web", "data", "payments"):
            levels.append(assignment_rule(300, ("user", members[-1])))
        policies[pid] = {
            "id": pid,
            "name": f"{name} On-Call",
            "description": f"Incident response for {name}.",
            "team": tid,
            "levels": levels,
            "repeats": 1 if slug in ("web", "data", "network") else 0,
            "handoff": "when in use by a service",
        }
    workdays = []
    for offset in range(-99, 57):
        start = shift_boundary + offset * DAY
        if datetime.fromtimestamp(start, timezone.utc).weekday() < 5:
            person = ("usr_severn", "usr_linden", "usr_dane")[(offset // 7) % 3]
            workdays.append({"start": start, "end": start + 8 * 3600, "user": person})
    schedules["sch_batch"] = {
        "id": "sch_batch",
        "name": "Batch Daytime Coverage",
        "team": "team_analytics",
        "policy": "ep_batch",
        "layers": [workdays],
    }
    policies["ep_batch"] = {
        "id": "ep_batch",
        "name": "Batch Daytime On-Call",
        "description": "Weekday batch monitoring.",
        "team": "team_analytics",
        "levels": [assignment_rule(300, ("schedule", "sch_batch"))],
        "repeats": 0,
        "handoff": "when in use by a service",
    }
    services = {}
    for slug, name, team, business, uses, weight, mode in SERVICE_ROWS:
        sid = f"svc_{slug}"
        services[sid] = {
            "id": sid,
            "name": name,
            "description": f"{name} production monitors and operational health.",
            "policy": "ep_batch" if slug == "cron" else f"ep_{team}",
            "state": {"legacy": "disabled", "sandbox": "maintenance"}.get(slug, "enabled"),
            "business": business,
            "channel": "" if slug in ("token", "cron", "legacy") else f"#ops-{team}",
            "integration": rng.choice(("Signal Collector", "Metric Bridge", "Synthetic Probes")),
            "uses": [f"svc_{dependency}" for dependency in uses],
            "mode": mode,
            "support": support_hours(),
            "ack_timeout": 600 if slug in ("basket", "cache", "dispatch") else None,
            "auto_resolve": 900 if slug in ("images", "index", "cron") else None,
            "resolution_form": slug == "payments",
            "weight": weight,
        }
    services["svc_settlement"]["support"]["raise"] = True
    return {"users": users, "teams": teams, "policies": policies, "schedules": schedules, "services": services}


def monitor_event(rng, service, *, key=None, title=None, severity=None, description=None, number=None, component=None, zone=None):
    """Arguments for MONITOR_TRIGGER, with overrides for task-owned monitoring events."""
    if service not in {f"svc_{row[0]}" for row in SERVICE_ROWS}:
        raise ValueError(f"Unknown service {service!r}")
    if severity is not None and severity not in SEVERITIES:
        raise ValueError(f"Unknown severity {severity!r}")
    if number is not None and (type(number) is not int or not 1 <= number <= 9999999):
        raise ValueError("Incident number must be between 1 and 9999999")
    for value, label, limit in (
        (key, "key", 180),
        (title, "title", 240),
        (description, "description", 2400),
        (component, "component", 100),
        (zone, "zone", 100),
    ):
        if value is not None and (not isinstance(value, str) or len(value) > limit):
            raise ValueError(f"Invalid monitor {label}")
    template, default_component, default_severity, details = rng.choice(MONITORS)
    component = component or default_component
    zone = zone or rng.choice(ZONES)
    name = next(row[1] for row in SERVICE_ROWS if f"svc_{row[0]}" == service)
    n = rng.choice((350, 420, 550, 600, 850)) if component == "latency" else rng.choice((5, 8, 12, 18, 30, 45))
    title = title or f"{name}: {template.format(n=n, zone=zone)}"
    key = key or f"{service[4:]}:{component}:{zone}:{rng.randrange(0x100000):05x}"
    result = {
        "service": service,
        "key": key,
        "title": title,
        "severity": severity or default_severity,
        "description": description or details,
        "source": f"{component}.{zone}.prod",
        "component": component,
        "class": "metric",
        "group": zone,
    }
    if number is not None:
        result["number"] = number
    return result


def incidents_before_start(rng, cadence):
    """Open monitor samples already in production, separate from archival incidents."""
    zone = rng.choice(ZONES)
    latency = rng.choice((420, 480, 550, 620))
    wait = rng.randint(30, 75)
    upstream = rng.choice(("svc_ledger", "svc_query"))
    name = next(row[1] for row in SERVICE_ROWS if f"svc_{row[0]}" == upstream)
    return [
        dict(
            monitor_event(
                rng,
                "svc_gateway",
                number=740311,
                severity="critical",
                title=f"Storefront Gateway: edge health checks failing in {zone}",
                description=f"The ingress probe is failing from {zone}. The regional edge pool is the first failing hop.",
                component="availability",
                zone=zone,
            ),
            age=min(cadence - 20, wait),
            priority=2,
        ),
        dict(
            monitor_event(
                rng,
                "svc_basket",
                number=740310,
                severity="error",
                title=f"Basket API: checkout writes timing out in {zone}",
                description=f"Trace summary: Basket API waits {latency} ms on {name}. The write was rejected by the upstream connection pool.",
                component="latency",
                zone=zone,
            ),
            age=min(cadence - 17, wait + 13),
            priority=3,
        ),
        dict(
            monitor_event(
                rng,
                upstream,
                number=740309,
                severity="error",
                title=f"{name}: primary connection pool exhausted",
                description="The primary refused connections after all session slots were allocated.",
                component="database",
                zone=zone,
            ),
            age=min(cadence - 15, wait + 20),
            priority=1,
        ),
        dict(monitor_event(rng, "svc_stream", number=740306, severity="warning"), age=92),
        dict(monitor_event(rng, "svc_dispatch", number=740305, severity="error"), age=580, acknowledged_at=548),
        dict(monitor_event(rng, "svc_images", number=740303, severity="info"), age=620),
    ]


def handoff_samples(rng, frontend, dependency, *, frontend_number, dependency_number, age, scope=None):
    """Pre-existing upstream trouble and a frontend symptom for a documented dependency edge."""
    sources = {f"svc_{row[0]}": row for row in SERVICE_ROWS}
    if frontend not in sources or dependency not in sources or dependency[4:] not in sources[frontend][4]:
        raise ValueError("The frontend must use the dependency in the service inventory")
    if {frontend, dependency} & {"svc_legacy", "svc_sandbox"}:
        raise ValueError("Handoff samples need two enabled services")
    if frontend_number == dependency_number or any(
        type(number) is not int or not 1 <= number <= 9999999 or 739400 <= number < 740240
        for number in (frontend_number, dependency_number)
    ):
        raise ValueError("Handoff samples need two distinct incident numbers outside the archive")
    if type(age) not in (int, float) or not 0 <= age <= DAY - 30:
        raise ValueError("Handoff sample age must be between 0 and 86370 seconds")
    upstream = sources[dependency][1]
    surface = sources[frontend][1]
    zone = scope or rng.choice(ZONES)
    symptom = monitor_event(
        rng,
        frontend,
        number=frontend_number,
        severity="error",
        title=f"{surface}: requests failing in {zone}",
        description=f"Failed request trace: {upstream} did not respond before the client timeout in {zone}.",
        component="latency",
        zone=zone,
    )
    root = monitor_event(
        rng,
        dependency,
        number=dependency_number,
        severity="critical",
        title=f"{upstream}: availability checks failing in {zone}",
        description=f"Multiple production probes to {upstream} failed in {zone}.",
        component="availability",
        zone=zone,
    )
    return [dict(symptom, age=age), dict(root, age=age + 30)]


def archive_samples(rng, count):
    """Generate monitor samples with bursty ages and service frequencies."""
    eligible = [row for row in SERVICE_ROWS if row[0] not in ("legacy", "sandbox")]
    weights = [row[5] for row in eligible]
    centres = [65 * DAY, 35 * DAY, 20 * DAY, 12 * DAY, 6 * DAY, 2 * DAY, 26000, 6300]
    samples = []
    for _ in range(count):
        centre = rng.choices(centres, weights=(3, 5, 10, 10, 17, 31, 28, 18))[0]
        spread = rng.choice((0.006, 0.01, 0.09, 0.18))
        age = max(1250, round(centre + rng.gauss(0, centre * spread)))
        service = "svc_" + rng.choices(eligible, weights=weights)[0][0]
        samples.append((age, monitor_event(rng, service)))
    return sorted(samples, key=lambda entry: -entry[0])


def ambient_timeline(rng):
    """Use monitor bursts, quiet stretches and quiet recovery at uncompressed product time."""
    episodes = []
    first = rng.randint(22, 66)
    families = (
        ("svc_routing", "svc_dns", "svc_gateway"),
        ("svc_stream", "svc_queue", "svc_dispatch"),
        ("svc_cache", "svc_query", "svc_catalog"),
    )
    for centre in (first, rng.randint(128, 193), rng.randint(208, 272)):
        family = rng.choice(families)
        event = monitor_event(rng, family[0], severity=rng.choice(("warning", "error", "critical")))
        episodes.append((centre, "MONITOR_TRIGGER", event))
        if rng.random() < 0.75:
            repeated = {**event, "severity": rng.choice(("warning", "error", "critical"))}
            episodes.append((centre + rng.randint(6, 20), "MONITOR_TRIGGER", repeated))
        if rng.random() < 0.6:
            follower = monitor_event(rng, rng.choice(family[1:]))
            episodes.append((centre + rng.randint(12, 33), "MONITOR_TRIGGER", follower))
        if rng.random() < 0.7:
            episodes.append((centre + rng.randint(38, 103), "MONITOR_RECOVERY", {"service": event["service"], "key": event["key"]}))
    return episodes


def parse_effort(text):
    """Translate the displayed day/hour/minute form into product seconds."""
    match = re.fullmatch(r"(?:(\d{1,3})d\s*)?(?:(\d{1,3})h\s*)?(?:(\d{1,3})m)?", text.strip())
    if not match or not any(match.groups()):
        return None
    days, hours, minutes = map(lambda value: int(value or 0), match.groups())
    return days * DAY + hours * 3600 + minutes * 60
