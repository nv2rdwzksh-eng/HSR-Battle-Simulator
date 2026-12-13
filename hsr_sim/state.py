"""Shared rules for the four fixed kits. No video readings enter this module."""

from dataclasses import dataclass
from math import ceil, floor
from random import Random

from .damage import STING, Ally, Enemy, Hit, Monster, break_base, defense_multiplier
from .stats import Stats
from .timeline import Timeline


class Divergence(Exception):
    """The recorded strategy no longer supplies a legal next decision."""


@dataclass(frozen=True)
class Event:
    wave: int
    turn: int
    active: str | None
    av: float
    wave_av: float
    actor: str
    action: str
    target: str
    hits: tuple[Hit, ...]
    damage: int
    sp: int
    gems: int
    charges: int
    punchlines: int
    dragon_stacks: int
    energy: dict[str, float]
    hp: dict[str, float]
    shields: dict[str, float]
    enemy_hp: dict[str, float]
    toughness: dict[str, float]
    buffs: dict[str, dict[str, int]]
    queue: dict[str, int]
    dragon_preview: int | None


class Battlefield:
    sp_cap = 5 + 2 + 2 + 2  # Archer, Rin, enhanced Sparkle
    party = ("archer", "rin", "sparkle", "dan")

    def __init__(self, stats: dict[str, Stats], choices: dict, seed: int | None):
        self.allies = {name: Ally(stats[name]) for name in self.party}
        self.choices = choices
        self.rng = Random(seed) if seed is not None else None
        self.enemies: dict[str, Enemy] = {}
        self.timeline = Timeline()
        self.wave = 0
        self.prior_av = 0.0
        self.turn = 0
        self.turns = dict.fromkeys((*self.party, "dragon"), 0)
        self.events: list[Event] = []
        self.hits: list[Hit] = []
        self.pending_deaths: list[str] = []
        self.sp = 3
        self.gems = 20  # Gem Magecraft at entry
        self.charges = 1  # Hero of Justice
        self.dragon_stacks = 0
        self.punchlines = 0
        self.spent = 0
        self.figment = 0
        self.free_skill = False
        self.bond = False
        self.ideals = 0
        self.active = None
        self.dream_cd = 0.0
        self.joint_available = True
        self.gene = False
        self.nemesis = None
        self.stop_reason = ""

    def spawn(self, name: str, monster: Monster, initial: float | None = None):
        self.enemies[name] = Enemy(monster)
        self.timeline.add(name, monster.speed, monster.initial if initial is None else initial)

    @property
    def living(self) -> list[str]:
        return [k for k, v in self.enemies.items() if v.hp > 0]

    def record(self, actor: str, action: str, target: str = "all"):
        allies, enemies = self.allies, self.enemies
        # Total DMG includes overkill. Do not add individually truncated hits.
        dragon = self.timeline.gauges.get("dragon")
        preview = None
        if dragon and self.active == "archer" and self.living and self.sp >= 2:
            # A selected attack shows an advance preview on the in-game queue.
            preview = max(0, ceil(dragon.av - 1500 / dragon.speed - 1e-10))
        self.events.append(Event(
            wave=self.wave, turn=self.turn, active=self.active,
            av=self.prior_av + self.timeline.elapsed,
            wave_av=self.timeline.elapsed, actor=actor, action=action, target=target,
            hits=tuple(self.hits), damage=floor(sum(h.damage for h in self.hits)),
            sp=self.sp, gems=self.gems, charges=self.charges,
            punchlines=self.punchlines, dragon_stacks=self.dragon_stacks,
            energy={k: v.energy for k, v in allies.items()},
            hp={k: v.hp for k, v in allies.items()},
            shields={k: v.shield for k, v in allies.items()},
            enemy_hp={k: v.hp for k, v in enemies.items()},
            toughness={k: v.toughness for k, v in enemies.items()},
            buffs={k: v.buffs.copy() for k, v in allies.items()},
            queue=self.timeline.display(), dragon_preview=preview,
        ))
        self.hits.clear()

    def gain_sp(self, actor: str, count: int):
        if self.sp + count > self.sp_cap:
            raise Divergence("SP overflow would require a new rotation.")
        self.sp += count
        self.gems += count
        self.allies[actor].buffs["gem"] = 2
        if self.sp >= 4:
            self.allies["archer"].buffs["guardian"] = 1 + (self.active == "archer")

    def spend_sp(self, actor: str, count: int):
        if count == 0:
            return
        if not 0 < count <= self.sp:
            raise Divergence(f"{actor} needs {count} SP, only {self.sp} available")
        self.sp -= count
        self.spent += count
        self.gems += count
        buffs = self.allies[actor].buffs
        buffs["gem"] = 2
        self.figment = min(3, self.figment + count)
        self.allies["sparkle"].buffs["figment"] = 2
        if "dream" in buffs:
            self.allies["sparkle"].gain_energy(count)
        if self.spent >= 3:
            self.free_skill = True
            buffs["tengoku"] = 3
        if self.spent >= 4:
            self.allies["rin"].buffs["crown"] = 3

    def use_ultimate(self, actor: str):
        unit = self.allies[actor]
        if unit.energy < unit.stats.energy_cap:
            raise Divergence(f"{actor} only has {unit.energy:.2f} Energy at intended Ultimate")
        unit.energy = 0
        unit.gain_energy(5)
        self.punchlines += 5
        if actor in ("archer", "rin"):
            unit.buffs["scholar"] = 1

    def attack(self, actor: str) -> float:
        unit = self.allies[actor]
        pct = 0.45  # Nocturne
        flat = 0.0
        if actor in ("archer", "rin"):
            pct += 1.50  # Elegant Conduct
        if actor == "archer":
            pct += 0.24 + 0.40 + 0.10 * self.ideals
            if self.bond:
                flat = self.attack("dan") * 0.15
        return unit.stats.atk + unit.stats.base_atk * pct + flat

    def crit_damage(self, actor: str) -> float:
        unit = self.allies[actor]
        buffs = unit.buffs
        cd = unit.stats.cd + 0.15 * (unit.shield > 0)
        cd += 0.70 * ("gem" in buffs) + 0.32 * ("tengoku" in buffs)
        cd += 1.20 * ("guardian" in buffs)
        if "dream" in buffs:
            cd += self.dream_cd + 0.18  # Sacerdos, one active stack in this run
        return cd

    def vulnerability(self, target: str, source: str) -> float:
        stacks = self.figment if "figment" in self.allies["sparkle"].buffs else 0
        cipher = source in self.allies and "cipher" in self.allies[source].buffs
        return 1 + self.enemies[target].vulnerable + stacks * (0.10 if cipher else 0.04)

    def apply(self, hit: Hit, *, finish_salvo: bool = False):
        enemy = self.enemies[hit.target]
        alive = enemy.hp > 0
        if not alive and not finish_salvo:
            raise Divergence(f"{hit.target} was already defeated before {hit.source}'s hit")
        self.hits.append(hit)
        enemy.hp = max(0.0, enemy.hp - hit.damage)
        enemy.toughness = max(0.0, enemy.toughness - hit.reduction)
        if alive and enemy.hp == 0:
            self.timeline.gauges.pop(hit.target)
            self.pending_deaths.append(hit.target)
            if hit.source in self.allies:
                self.allies[hit.source].gain_energy(10)

    def incoming(self, source: str, target: str, scale: float, element: str):
        monster = self.enemies[source].spec
        ally = self.allies[target]
        hit = Hit(source, target, element, monster.attack * scale,
                  defense=defense_multiplier(monster.level, ally.stats.defense),
                  label="incoming")
        ally.take_hit(hit.damage)
        ally.gain_energy(10)
        self.hits.append(hit)
        if ally.hp <= 0:
            raise Divergence(f"{target} was knocked down")

    def strike(self, actor: str, target: str, scale: float, *, crit: bool = True,
               kind: str = "direct", reduction: float = 0, extra: float = 0,
               finish_salvo: bool = False):
        if target not in self.living and not finish_salvo:
            raise Divergence(f"{actor}'s chosen target {target} is no longer available")
        ally = self.allies[actor]
        enemy = self.enemies[target]
        quantum = actor in ("archer", "rin")
        element = "quantum" if quantum else "physical"
        crown = "crown" in self.allies["rin"].buffs
        ignore = 0.20 if crown else 0.0
        pen = (0.15 if quantum else 0.0) + 0.10 * ("dream" in ally.buffs)
        bonus = extra + ally.stats.quantum + 0.12 * (ally.shield > 0)
        if quantum and kind in ("skill", "ultimate"):
            bonus += 0.20  # Scholar
            if kind == "skill":
                bonus += 0.25 * ("scholar" in ally.buffs)
                bonus += 0.72 * (actor == "rin" and crown)

        if self.rng is not None:
            crit = self.rng.random() < ally.stats.cr
        # The dragon is Dan's attack even where the Bondmate supplies
        # the damage stats. Rapid Evolution still blocks those crits.
        attacker = "dan" if kind == "additional" else actor
        if self.gene and enemy.spec == STING and attacker != self.nemesis:
            crit = False
        if element not in enemy.spec.weaknesses:
            reduction = 0
        reduction = min(reduction, enemy.toughness)
        hit = Hit(
            actor, target, element, self.attack(actor) * scale,
            bonus=1 + bonus, crit=1 + self.crit_damage(actor) * crit,
            defense=defense_multiplier(80, enemy.spec.defense, ignore),
            resistance=1 - enemy.resistance(element) + pen,
            vulnerability=self.vulnerability(target, actor),
            toughness=0.9 if enemy.toughness else 1,
            reduction=reduction, label=kind,
        )
        self.apply(hit, finish_salvo=finish_salvo)
        if reduction and not enemy.toughness:
            self.apply(Hit(
                actor, target, element, break_base(80, element, enemy.spec.toughness, ally.stats.be),
                defense=hit.defense, resistance=hit.resistance,
                vulnerability=hit.vulnerability, toughness=hit.toughness, label="break",
            ), finish_salvo=True)
            if enemy.hp > 0:
                delay = 0.25 + (0.2 * (1 + ally.stats.be) if quantum else 0)
                self.timeline.gauges[target].advance(-delay)
