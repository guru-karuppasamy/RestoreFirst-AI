"""Fictional infrastructure inventory. Dependency edges point provider -> consumer."""
ASSETS = [
    dict(id="ROAD-01", name="Main access road", kind="Road", icon="road", weight=2, cost=40000, hours=2, crews=1, deps=[], access=[], x=92, y=195),
    dict(id="ELEC-01", name="Electrical substation", kind="Power", icon="power", weight=5, cost=120000, hours=3, crews=1, deps=[], access=["ROAD-01"], x=340, y=65),
    dict(id="WATER-01", name="Water pumping station", kind="Water", icon="water", weight=4, cost=60000, hours=3, crews=1, deps=["ELEC-01"], access=["ROAD-01"], x=340, y=195),
    dict(id="COM-01", name="Communication tower", kind="Telecom", icon="signal", weight=3, cost=50000, hours=3, crews=1, deps=["ELEC-01"], access=["ROAD-01"], x=590, y=65),
    dict(id="HOSP-01", name="Community hospital", kind="Healthcare", icon="health", weight=6, cost=100000, hours=4, crews=1, deps=["ELEC-01"], access=["ROAD-01"], x=590, y=195),
    dict(id="SHELTER-01", name="Relief shelter", kind="Shelter", icon="home", weight=4, cost=35000, hours=2, crews=1, deps=["ELEC-01","WATER-01"], access=["ROAD-01"], x=590, y=325),
    dict(id="DRAIN-01", name="Drainage pump", kind="Drainage", icon="drain", weight=2, cost=70000, hours=4, crews=1, deps=["ELEC-01"], access=["ROAD-01"], x=340, y=325),
]
BY_ID = {a["id"]: a for a in ASSETS}
TOTAL_WEIGHT = sum(a["weight"] for a in ASSETS)
DEMO = {
    "ROAD-01": ("blocked", "offline", 0, "Debris blocks the road. No structural damage confirmed."),
    "ELEC-01": ("damaged", "offline", 0, "Physical transformer damage confirmed in this fictional exercise."),
    "WATER-01": ("intact", "offline", 0, "Pump undamaged; electricity unavailable."),
    "COM-01": ("intact", "backup", 4, "Tower undamaged, four hours of backup remaining."),
    "HOSP-01": ("intact", "backup", 8, "Hospital undamaged, eight hours of backup remaining."),
    "SHELTER-01": ("intact", "offline", 0, "Shelter undamaged; power and water unavailable."),
    "DRAIN-01": ("damaged", "offline", 0, "Physical pump damage confirmed in this fictional exercise."),
}
DEMO_SCENARIO = dict(title="Chennai flood exercise", description="A flooded neighbourhood has a blocked access road, damaged substation and damaged drainage pump. Other assets are physically intact; the hospital and tower have limited backup power.", state="Tamil Nadu", cause="Heavy rain", month=12, budget=200000, crews=2, horizon=12)
