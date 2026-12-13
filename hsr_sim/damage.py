"""Damage factors and mutable combat units for Stage 11, node 1."""

from dataclasses import dataclass, field
from math import prod

from .stats import Stats


def defense_multiplier(level: int, defense: float, ignore: float = 0) -> float:
    k = 200 + 10 * level
    return k / (k + max(0.0, defense * (1 - ignore)))


def break_base(level: int, element: str, max_toughness: float, be: float = 0) -> float:
    # Native Nanoka units (30 per standard Basic). Both break hits in this
    # encounter resolve against the still-intact toughness multiplier.
    by_level = {80: 3767.5535, 92: 6578.3735}
    element_factor = {"physical": 2.0, "quantum": 0.5}
    return by_level[level] * element_factor[element] * (0.5 + max_toughness / 120) * (1 + be)


@dataclass(frozen=True)
class Hit:
    """Every factor is multiplicative. Keep fractional damage through the action."""

    source: str
    target: str
    element: str
    base: float
    bonus: float = 1.0
    crit: float = 1.0
    defense: float = 1.0
    resistance: float = 1.0
    vulnerability: float = 1.0
    toughness: float = 1.0
    reduction: float = 0.0  # toughness points actually removed
    label: str = "direct"
    damage: float = field(init=False)

    def __post_init__(self):
        value = prod((self.base, self.bonus, self.crit, self.defense,
                      self.resistance, self.vulnerability, self.toughness))
        object.__setattr__(self, "damage", value)


@dataclass
class Ally:
    stats: Stats
    hp: float = field(init=False)
    energy: float = field(init=False)
    shield: float = 0
    buffs: dict[str, int] = field(default_factory=dict)

    def __post_init__(self):
        self.hp = self.stats.hp
        self.energy = self.stats.energy_cap / 2

    def gain_energy(self, value: float) -> None:
        self.energy = min(self.stats.energy_cap, self.energy + self.stats.err * value)

    def take_hit(self, amount: float) -> None:
        absorbed = min(self.shield, amount)
        self.shield -= absorbed
        self.hp = max(0.0, self.hp - (amount - absorbed))

    def end_turn(self) -> None:
        self.buffs = {k: n - 1 for k, n in self.buffs.items() if n > 1}
        if "shield" not in self.buffs:
            self.shield = 0.0


@dataclass(frozen=True)
class Monster:
    id: int
    hp_base: float
    speed_base: float
    toughness: int
    weaknesses: tuple[str, ...]
    initial: float = 1.0
    level: int = 92

    # Nanoka 1036, floor XI, node 1. HardLevelGroup 3, EliteGroup 266.
    @property
    def hp(self) -> float:
        return self.hp_base * 321.594641 * 2

    @property
    def speed(self) -> float:
        return self.speed_base * 1.32

    @property
    def attack(self) -> float:
        return 18 * 34.23456

    @property
    def defense(self) -> float:
        return 10 * (self.level + 20)


REBEL = Monster(5013010, 1674, 132, 360, ("physical", "fire", "wind"), 0.25)
BOSS = Monster(3024030, 7440, 144, 600, ("physical", "fire", "wind"))
STING = Monster(8022012, 651, 132, 180, ("quantum", "imaginary"))


@dataclass
class Enemy:
    spec: Monster
    hp: float = field(init=False)
    toughness: float = field(init=False)
    eulogy_stacks: int = 0
    exposed: bool = False
    rin_debuff: int = 0

    def __post_init__(self):
        self.hp = self.spec.hp
        self.toughness = self.spec.toughness

    def resistance(self, element: str) -> float:
        return 0 if element in self.spec.weaknesses else 0.20

    @property
    def vulnerable(self) -> float:
        return 0.10 * self.eulogy_stacks + 0.50 * self.exposed + 0.20 * bool(self.rin_debuff)
