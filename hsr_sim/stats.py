"""Build the four characters from the showcase's affix counts and step sums."""

import json
from collections import Counter
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

DATA = Path(__file__).with_name("data")

# (low roll, increment per step). The profile has more precision than the
# in-game tooltip for flat stats. A high roll has two steps.
ROLLS = {
    "hp": (33.87004, 4.233755),
    "atk": (16.935019, 2.116877),
    "def": (16.935019, 2.116877),
    "speed": (2.0, 0.3),
    "cr": (0.02592, 0.00324),
    "cd": (0.05184, 0.00648),
    "be": (0.05184, 0.00648),
    "hp_pct": (0.03456, 0.00432),
    "atk_pct": (0.03456, 0.00432),
    "def_pct": (0.0432, 0.0054),
    "ehr": (0.03456, 0.00432),
    "res": (0.03456, 0.00432),
}


def substat(stat: str, count: int, steps: int) -> float:
    if stat not in ROLLS:
        raise ValueError(f"Unknown relic substat {stat!r}")
    if type(count) is not int or type(steps) is not int or not (1 <= count <= 6 and 0 <= steps <= 2 * count):
        raise ValueError(f"Invalid {stat} roll count/step sum: {count}/{steps}")
    low, increment = ROLLS[stat]
    return count * low + steps * increment


@dataclass(frozen=True)
class Stats:
    hp: float
    base_atk: float
    atk: float
    defense: float
    base_speed: float
    speed: float
    cr: float
    cd: float
    quantum: float
    err: float
    be: float
    ehr: float
    res: float
    shield_bonus: float
    energy_cap: int
    eidolon: int


def build(spec: dict) -> Stats:
    base = Counter(spec["base"])
    base.update(spec["cone"]["base"])
    bonus = Counter(spec["traces"])
    sets = Counter()
    for piece in spec["relics"].values():
        sets[piece["set"]] += 1
        bonus.update(piece["main"])
        for stat, (count, steps) in piece["rolls"].items():
            bonus[stat] += substat(stat, count, steps)

    if sets[122] >= 2:
        bonus["cr"] += 0.08
    if sets[324] >= 2:
        bonus["cd"] += 0.16
    if sets[121] >= 2:
        bonus["speed"] += base["speed"] * 0.06
    if sets[317] >= 2:
        bonus["err"] += 0.05
    if sets[128] >= 2:
        bonus["shield"] += 0.10
    if sets[128] >= 4:
        bonus["shield"] += 0.12
    cone = spec["cone"]["id"]
    bonus["cr"] += {23046: 0.16, 23061: 0.18}.get(cone, 0)
    if cone == 21053:
        bonus["shield"] += 0.12

    def total(stat: str) -> float:
        return base[stat] * (1 + bonus[stat + "_pct"]) + bonus[stat]

    return Stats(
        hp=total("hp"), base_atk=base["atk"], atk=total("atk"),
        defense=total("def"), base_speed=base["speed"], speed=base["speed"] + bonus["speed"],
        cr=base["cr"] + bonus["cr"], cd=base["cd"] + bonus["cd"],
        quantum=bonus["quantum"], err=1 + bonus["err"], be=bonus["be"],
        ehr=bonus["ehr"], res=bonus["res"], shield_bonus=bonus["shield"],
        energy_cap=spec["energy"], eidolon=spec["eidolon"],
    )


def load_team(path: Path = DATA / "team.json") -> dict[str, Stats]:
    specs = json.loads(path.read_text(encoding="utf-8"))
    # The implemented kits and conditional equipment effects are specific to
    # these builds. Reject unsupported edits instead of applying stale passives.
    expected = {
        # character, enhanced, basic, cone, rank, cavern set, planar set
        "archer": (1015, 0, 2, 23046, 1, 122, 324),
        "rin": (1508, 0, 4, 23061, 1, 122, 324),
        "sparkle": (1306, 1, 6, 21018, 5, 121, 317),
        "dan": (1414, 0, 3, 21053, 1, 128, 317),
    }
    if not isinstance(specs, dict) or specs.keys() != expected.keys():
        raise ValueError("Expected the four team members from PLAN.md")
    for name, (uid, enhancement, basic, cone, rank, cavern, planar) in expected.items():
        s = specs[name]
        if (s["id"], s["enhanced"], s["level"]) != (uid, enhancement, 80):
            raise ValueError(f"Unsupported character or level for {name}")
        if s["eidolon"] not in ((0, 1) if name == "archer" else (0,)):
            raise ValueError(f"Unsupported Eidolon for {name}")
        if s["skills"] != dict(basic=basic, skill=10, ultimate=10, talent=10):
            raise ValueError(f"Unsupported skill levels for {name}")
        lc = s["cone"]
        if (lc["id"], lc["rank"], lc["level"]) != (cone, rank, 80):
            raise ValueError(f"Unsupported Light Cone for {name}")
        pieces = s["relics"]
        slots = ("head", "hands", "body", "feet", "sphere", "rope")
        if not isinstance(pieces, dict) or set(pieces) != set(slots):
            raise ValueError(f"Expected six relics for {name}")
        for slot in slots:
            piece = pieces[slot]
            required = planar if slot in ("sphere", "rope") else cavern
            if piece["level"] != 15 or piece["set"] != required:
                raise ValueError(f"Unsupported relic configuration for {name} ({slot})")
            if not isinstance(piece["rolls"], dict):
                raise ValueError(f"Invalid substats for {name} ({slot})")
            main = piece["main"]
            if (not isinstance(main, dict) or len(main) != 1
                    or not main.keys() <= ROLLS.keys() | {"quantum", "err"}):
                raise ValueError(f"Invalid main stat for {name} ({slot})")
    team = {name: build(spec) for name, spec in specs.items()}
    for name, stats in team.items():
        if any(not isfinite(x) or x < 0 for x in vars(stats).values()):
            raise ValueError(f"Invalid stats for {name}")
        if min(stats.hp, stats.speed, stats.energy_cap) <= 0:
            raise ValueError(f"Non-positive HP, speed or Energy cap for {name}")
    return team
