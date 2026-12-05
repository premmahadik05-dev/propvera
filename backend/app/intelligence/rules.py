"""Explainable, deterministic triage rules. No AI, no network. Every result says which rule fired and why.

These rules SUGGEST. A person still sets the category and priority, and anything marked emergency needs human review and
the organization's own escalation procedure. The rules are keyword patterns, so they will miss unusual wording; that is why
"no rule matched" is a valid and common outcome.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

RANK = {"normal": 1, "high": 2, "emergency": 3}


@dataclass
class Signal:
    id: str
    label: str
    priority: str          # the minimum priority this rule suggests
    safety: bool
    explanation: str
    matched: str = ""


# (id, label, priority, safety, pattern, explanation)
_RULES = [
    ("gas_smell", "Possible gas leak", "emergency", True,
     r"\b(smell|smells|smelled|odou?r)\b[^.]{0,30}\bgas\b|\bgas\b[^.]{0,20}\b(smell|leak|odou?r)\b|\bsmell of gas\b|\bnatural gas\b",
     "A gas smell can indicate a leak. Occupants should be told to leave and the gas utility or emergency services contacted under your safety procedure."),
    ("fire_smoke", "Fire, smoke or burning smell", "emergency", True,
     r"\b(on fire|caught fire|fire in|there is a fire|smoke coming|smoke from|smoke in|burning smell|smells? (like )?burn(ing|t)|smoldering)\b",
     "Fire or smoke is an immediate safety risk. Follow your emergency procedure."),
    ("co_alarm", "Carbon monoxide alarm or suspected CO", "emergency", True,
     r"\bcarbon monoxide\b|\bco (alarm|detector)\b",
     "A carbon monoxide alarm needs urgent attention because the gas is odourless."),
    ("electrical_hazard", "Sparks, shock or exposed wiring", "emergency", True,
     r"\b(spark(s|ing|ed)?|arcing|electric(al)? shock|got shocked|exposed wir(e|es|ing)|burning outlet|outlet (is )?(hot|burn)\w*)\b",
     "Sparking, shocks or exposed wiring can cause fire or injury."),
    ("flooding", "Flooding, burst pipe or sewage", "emergency", True,
     r"\b(flood(ed|ing)?|burst pipe|pipe (has )?burst|pipe burst|sewage|sewer backup|raw sewage)\b",
     "Active flooding, a burst pipe or sewage can cause rapid damage and health risk."),
    ("trapped", "Person trapped or stuck in a lift", "emergency", True,
     r"\b(stuck in (the |an? )?(elevator|lift)|trapped in|locked in)\b",
     "A trapped person needs an immediate response."),
    ("water_electric", "Water near electrical fittings", "high", True,
     r"(?=.*\b(water|leak\w*|wet|drip\w*|flood\w*)\b)(?=.*\b(outlet|socket|light fixture|fixture|electric\w*|wiring|breaker|fuse box|switch)\b)",
     "Water together with electrical fittings can be a shock or fire risk. A person should confirm quickly."),
    ("continuous_leak", "Continuous or heavy leak", "high", False,
     r"(?=.*\b(leak\w*|drip\w*|pour\w*|gush\w*)\b)(?=.*\b(continuous\w*|constant\w*|non-?stop|all night|heavy|pouring|gushing|running|won'?t stop|will not stop)\b)",
     "A leak that does not stop can cause water damage and may reach electrics."),
    ("no_heat", "No heating", "high", False,
     r"\b(no heat|heating (is )?(not working|broken|off)|heater (is )?(not working|broken)|furnace (is )?(not working|broken|out)|boiler (is )?(not working|broken))\b",
     "Loss of heating is urgent in cold weather and for vulnerable residents. Your own weather and resident context decides how urgent."),
    ("no_water", "No running water", "high", False,
     r"\b(no (running )?water|water (is )?(off|out|not working)|no water pressure)\b",
     "Loss of water supply affects habitability."),
    ("security", "Lock, door or break-in problem", "high", True,
     r"\b(locked out|broken lock|lock (is )?broken|door (won'?t|will not|doesn'?t) (lock|close)|break-?in|broken in|window (is )?(broken|smashed))\b",
     "A security problem can leave the home unsafe."),
    ("structural", "Possible structural problem", "high", True,
     r"\b(ceiling (collaps\w*|fell|is sagging|sagging)|sagging (ceiling|floor)|wall (is )?(collaps\w*|bulging)|large crack\w*|crack\w* in (the )?(foundation|load))\b",
     "Possible structural damage needs a qualified inspection. This tool cannot assess it."),
    ("no_hot_water", "No hot water", "normal", False, r"\bno hot water\b|\bwater heater\b[^.]{0,20}\b(broken|not working|leak\w*)\b", "Loss of hot water is a significant inconvenience."),
    ("leak", "Leak or drip", "normal", False, r"\b(leak\w*|drip\w*)\b", "Leaks can worsen. Ask when it started and whether it is getting worse."),
    ("ac", "Cooling problem", "normal", False, r"\b(ac|a/c|air condition\w*|no cooling|not cooling)\b", "Loss of cooling matters more in hot weather."),
    ("mold", "Mould or damp", "normal", False, r"\b(mou?ld|mildew|damp)\b", "Mould can affect health and may point to a hidden leak."),
    ("pests", "Pests", "normal", False, r"\b(roach\w*|cockroach\w*|mice|mouse|rats?|bed ?bugs?|termites?|ants)\b", "Pests tend to spread if not treated early."),
    ("smoke_alarm", "Smoke alarm issue (no fire reported)", "normal", True, r"\bsmoke (detector|alarm)\b", "A chirping or faulty smoke alarm should be fixed promptly, but no fire was reported."),
]
_COMPILED = [(i, l, p, s, re.compile(rx, re.I | re.S), e) for i, l, p, s, rx, e in _RULES]

AREAS = ["bathroom", "kitchen", "bedroom", "living room", "hallway", "balcony", "basement", "attic", "garage", "laundry", "ceiling", "floor", "roof", "stairs", "entrance", "front door", "window", "garden", "stairwell", "lobby"]
COMPONENTS = ["sink", "faucet", "tap", "toilet", "shower", "bathtub", "drain", "pipe", "water heater", "boiler", "furnace", "thermostat", "radiator", "air conditioner", "outlet", "socket", "light", "switch", "breaker", "wiring",
              "fridge", "refrigerator", "dishwasher", "oven", "stove", "washer", "dryer", "lock", "door", "window", "ceiling", "wall", "floor", "roof", "smoke detector", "elevator", "lift"]
_TIME = re.compile(r"\b(today|yesterday|tonight|since|ago|hours?|days?|weeks?|morning|evening|night|started|began|last)\b", re.I)
_SHUTOFF = re.compile(r"\b(shut|valve|turned off|stopp\w+|isolat\w+)\b", re.I)
_ELEC = re.compile(r"\b(outlet|socket|electric\w*|wiring|breaker|fuse|switch|light)\b", re.I)


@dataclass
class Triage:
    signals: list[Signal] = field(default_factory=list)
    suggested_priority: str | None = None
    safety_concern: bool = False
    areas: list[str] = field(default_factory=list)
    components: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    next_action: str = ""
    requires_human_review: bool = True

    def as_dict(self) -> dict:
        return {"method": "deterministic rules (no AI)", "suggested_priority": self.suggested_priority, "safety_concern": self.safety_concern,
                "signals": [s.__dict__ for s in self.signals], "areas": self.areas, "components": self.components,
                "missing_information": self.missing_information, "next_action": self.next_action,
                "requires_human_review": self.requires_human_review,
                "note": "Keyword rules suggest a starting point only. A person decides priority; emergencies need human escalation. No rule matching does not mean the issue is minor."}


def _found(words: list[str], text: str) -> list[str]:
    return [w for w in words if re.search(r"\b" + re.escape(w) + r"s?\b", text)]


def triage(title: str, description: str, entry_permission: bool | None = None, due_hours: dict | None = None) -> Triage:
    text = f"{title}. {description}".lower()
    t = Triage()
    fired: dict[str, Signal] = {}
    for rid, label, pri, safety, rx, expl in _COMPILED:
        m = rx.search(text)
        if not m:
            continue
        if rid == "smoke_alarm" and "fire_smoke" in fired:
            continue
        if rid == "leak" and ("continuous_leak" in fired or "flooding" in fired):
            continue
        fired[rid] = Signal(rid, label, pri, safety, expl, (m.group(0) or "")[:60].strip())
    t.signals = sorted(fired.values(), key=lambda s: -RANK[s.priority])
    if t.signals:
        t.suggested_priority = t.signals[0].priority
        t.safety_concern = any(s.safety and s.priority in ("emergency", "high") for s in t.signals)
    t.areas, t.components = _found(AREAS, text), _found(COMPONENTS, text)
    leaky = any(s.id in ("leak", "continuous_leak", "flooding", "water_electric") for s in t.signals)
    if leaky and not _ELEC.search(text):
        t.missing_information.append("Is the water near any electrical fixtures, outlets or the fuse box?")
    if leaky and not _SHUTOFF.search(text):
        t.missing_information.append("Is the water still flowing, and can the supply be shut off?")
    if "gas_smell" in fired:
        t.missing_information.append("Has everyone left the unit, and is anyone feeling unwell?")
    if not t.areas:
        t.missing_information.append("Which room or area is affected?")
    if not _TIME.search(text):
        t.missing_information.append("When did the problem start, and is it getting worse?")
    if entry_permission is False:
        t.missing_information.append("Entry permission has not been given. Arrange access with the resident.")
    p = t.suggested_priority
    dh = due_hours or {}
    if p == "emergency":
        t.next_action = "Escalate to a manager now and arrange an urgent response under your emergency procedure. Do not wait for routine review."
    elif p == "high":
        t.next_action = "Review today and request an inspection" + (f" (your high-priority due window is {dh.get('high')} hours)" if dh.get("high") else "") + "."
    elif p == "normal":
        t.next_action = "Review, confirm the category, and schedule routine work."
    else:
        t.next_action = "No rule matched. Read the request and decide the category and priority yourself."
    return t


# ------------------------------------------------------------------ duplicates
_STOP = set("the a an and or of to in on at is are was were it its my our we i you this that with for from has have had be been not no there very since after when again still please can could would".split())


def tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in _STOP}


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0
