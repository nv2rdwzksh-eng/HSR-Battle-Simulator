"""Compare events to observations. Nothing in the engine imports this module."""

import csv
import json
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import accumulate
from math import floor

from .damage import BOSS
from .state import Event
from .stats import DATA


@dataclass(frozen=True)
class Observation:
    seconds: float
    wave: int
    actor: str
    action: str
    target: str
    total: int | None
    sp: int
    gems: int
    boss_percent: int | None


def observations() -> list[Observation]:
    with (DATA / "recording.csv").open(encoding="utf-8", newline="") as stream:
        return [
            Observation(
                float(r["seconds"]), int(r["wave"]), r["actor"], r["action"], r["target"],
                int(r["total"]) if r["total"] else None, int(r["sp"]), int(r["gems"]),
                int(r["boss_percent"]) if r["boss_percent"] else None,
            )
            for r in csv.DictReader(stream)
        ]


def boss_percent(event: Event) -> int | None:
    if "boss" in event.enemy_hp:
        return floor(100 * event.enemy_hp["boss"] / BOSS.hp)
    return None


def compare(event: Event, ref: Observation, checkpoints: dict) -> list[str]:
    errors = []

    def check(key, value, expected):
        if value != expected:
            errors.append(f"{key} {value} (recorded {expected})")

    for key in ("wave", "actor", "action", "target", "sp", "gems"):
        check(key, getattr(event, key), getattr(ref, key))
    if ref.total is not None:
        check("Total DMG", event.damage, ref.total)
    if ref.boss_percent is not None:
        check("boss HP %", boss_percent(event), ref.boss_percent)
    for key, expected in checkpoints.items():
        if key == "subtotals":
            # Only some animation frames are legible. Require the observed
            # partial sums to appear in order within the simulated hit list.
            sums = iter(map(floor, accumulate(h.damage for h in event.hits)))
            for value in expected:
                if value not in sums:
                    errors.append(f"missing intermediate total {value}")
                    break
        elif key == "hit_damage":
            check("hits", [floor(h.damage) for h in event.hits], expected)
        elif isinstance(expected, dict):
            for name, value in expected.items():
                actual = getattr(event, key).get(name)
                check(f"{key}/{name}", floor(actual) if actual is not None else None, value)
        else:
            check(key, getattr(event, key), expected)
    return errors


@dataclass
class Review:
    # Parallel to the simulation, even if a whole action is missing or extra.
    references: list[Observation | None]
    errors: list[list[str]]
    missing: list[str]
    checkpoints: list[dict]
    expected_totals: int

    @property
    def ok(self) -> bool:
        return not self.missing and not any(self.errors)

    @property
    def messages(self) -> list[str]:
        return self.missing + [
            f"Event {i} - {', '.join(problems)}"
            for i, problems in enumerate(self.errors, 1) if problems
        ]


def verify(events: list[Event]) -> Review:
    refs = observations()
    checkpoints = json.loads((DATA / "checkpoints.json").read_text(encoding="utf-8"))
    review = Review(
        references=[None] * len(events), errors=[[] for _ in events], missing=[],
        checkpoints=[{} for _ in events], expected_totals=sum(r.total is not None for r in refs),
    )

    def keys(items):
        return [(e.wave, e.actor, e.action) for e in items]

    matcher = SequenceMatcher(None, keys(events), keys(refs), autojunk=False)
    for op, a, b, c, d in matcher.get_opcodes():
        if op == "equal":
            for i, j in zip(range(a, b), range(c, d)):
                review.references[i] = refs[j]
                review.checkpoints[i] = checkpoints.get(str(j + 1), {})
                review.errors[i] = compare(events[i], refs[j], review.checkpoints[i])
        else:
            for i in range(a, b):
                review.errors[i].append(f"unexpected {events[i].actor} {events[i].action}")
            for ref in refs[c:d]:
                review.missing.append(f"Missing {ref.actor} {ref.action} at {ref.seconds:.2f}s")
    return review
