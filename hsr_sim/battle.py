"""Player decisions, kit interactions, and the recording-specific rotation."""

import json
from pathlib import Path

from .encounter import Encounter
from .state import Divergence
from .stats import DATA, Stats, load_team


class Battle(Encounter):
    def enter(self):
        self.start_wave()
        # The four overworld techniques were used in Dan, Sparkle, Rin,
        # Archer order. Entry passives resolve before the free Terra Omnibus.
        self.gain_sp("sparkle", 3)
        self.allies["sparkle"].gain_energy(20)
        self.gems += 10
        self.charges += 1
        for name in self.living:
            self.strike("archer", name, 2, kind="technique", reduction=60)
        self.record("archer", "Clairvoyance")
        self.bond = True
        self.timeline.add("dragon", 165)
        self.allies["dan"].gain_energy(30)
        self.shield()
        self.record("dan", "Terra Omnibus", "archer")

    def shield(self, dragon: bool = False):
        strength = (0.20 * self.attack("dan") + 400) * (1 + self.allies["dan"].stats.shield_bonus)
        lowest = min(self.allies, key=lambda key: self.allies[key].shield)
        for name, unit in self.allies.items():
            share = 1.0
            if dragon:
                share = 0.50 + 0.25 * (name == lowest)
            unit.shield = min(strength * 3, unit.shield + share * strength)
            unit.buffs["shield"] = 3

    def bond_attack(self):
        if self.bond:
            self.allies["dan"].gain_energy(6)
            self.timeline.gauges["dragon"].advance(0.15)

    def minds_eye(self, target: str):
        if not self.charges or not self.living:
            return
        if target not in self.living:
            target = self.rng.choice(self.living) if self.rng else self.living[0]
        self.charges -= 1
        self.strike("archer", target, 2, kind="follow-up", reduction=30)
        self.allies["archer"].gain_energy(5)
        self.gain_sp("archer", 1)
        self.bond_attack()
        self.record("archer", "Mind's Eye", target)

    def dan_basic(self):
        target = self.choices["dan_basic"][self.turns["dan"] - 1]
        for share in (0.30, 0.70):
            self.strike("dan", target, 0.70 * share, crit=False, reduction=30 * share, kind="basic")
        self.allies["dan"].gain_energy(20)
        self.gain_sp("dan", 1)
        self.record("dan", "Aegis Vitae", target)
        self.minds_eye(target)
        if self.living and self.turns["dan"] == self.choices["rin_ult_after_dan_basic"]:
            self.rin_ultimate()

    def dan_ultimate(self):
        self.use_ultimate("dan")
        self.shield()
        self.dragon_stacks = 2
        for target in self.living:
            self.strike("dan", target, 3, crit=False, reduction=60, kind="ultimate")
        primary = self.choices["dan_ult_primary"]
        self.record("dan", "A Dragon's Zenith Knows No Rue", primary)
        self.minds_eye(primary)

    def dragon(self):
        self.shield(dragon=True)
        if not self.dragon_stacks:
            self.record("dragon", "Of Virtue, Forms Unfold")
        else:
            self.dragon_stacks -= 1
            rolls = self.choices["outcomes"]["dragon_physical_crits"][1 - self.dragon_stacks]
            primary = self.choices["dragon_primary"]
            if primary not in self.living:
                primary = self.living[0]
            highest = max(self.living, key=lambda k: self.enemies[k].hp)
            targets = self.living
            for i in range(1, 5):
                for target in targets:
                    self.strike("dan", target, 0.20, crit=i in rolls, reduction=15,
                                kind="follow-up", finish_salvo=i > 1)
            for target in targets:
                self.strike("archer", target, 0.8, kind="additional", finish_salvo=True)
            self.strike("archer", highest, 0.4, kind="additional", finish_salvo=True)
            self.record("dragon", "Enhanced Souldragon", primary)
            self.minds_eye(primary)
        self.resolve_deaths()
        if self.turns["dragon"] == self.choices["dan_ult_after_dragon"]:
            self.dan_ultimate()

    def sparkle(self):
        self.spend_sp("sparkle", 0 if self.free_skill else 1)
        self.free_skill = False
        self.allies["sparkle"].gain_energy(30)
        self.dream_cd = 0.24 * self.crit_damage("sparkle") + 0.45
        self.allies["archer"].buffs["dream"] = 2
        self.timeline.gauges["archer"].advance(0.50)
        self.record("sparkle", "Dreamdiver", "archer")

    def sparkle_ultimate(self):
        self.use_ultimate("sparkle")
        self.gain_sp("sparkle", 6)
        for name, ally in self.allies.items():
            ally.buffs["cipher"] = 3
            if name != "archer":  # Archer is already taking this turn
                self.timeline.gauges[name].advance(0.24)
        self.record("sparkle", "The Hero with a Thousand Faces")

    def rin_ultimate(self):
        self.use_ultimate("rin")
        primary = self.choices["rin_ult_primary"]
        self.gain_sp("rin", 1)
        self.gems += 12
        for target in self.living:
            self.enemies[target].rin_debuff = 3
            self.strike("rin", target, 6 if target == primary else 2, kind="ultimate",
                        reduction=90 if target == primary else 60)
        self.record("rin", "An Gal Ta Ki Gal Se", primary)
        self.minds_eye(primary)
        self.resolve_deaths()

    def rin(self):
        turn = self.turns["rin"]
        if self.gems < 15 and self.sp < 7:
            raise Divergence("Rin's enhanced skill is unavailable")
        cost = max(0, self.sp - 2)
        self.spend_sp("rin", cost)
        self.gems += 2 * cost
        outcomes = self.choices["outcomes"]
        targets = self.living
        for i in range(1, 5):
            for target in targets:
                misses = outcomes["rin_aoe_noncrit"].get(target, [])
                # Finish the opening salvo on a lethally hit target. Remaining
                # bounces select only targets with strictly positive HP.
                self.strike("rin", target, 0.90 / 4, crit=i not in misses,
                            reduction=15, kind="skill", finish_salvo=i > 1)
        misses = outcomes["rin_bounce_noncrit"][turn - 1]
        for i in range(1, 34):
            if self.gems < 3 or not self.living:
                break
            self.gems -= 3
            if self.rng:
                target = self.rng.choice(self.living)
            elif len(self.living) == 1:
                target = self.living[0]
            else:
                if i > len(outcomes["rin_bounces"]):
                    raise Divergence("No recorded target for a further Rin bounce")
                target = outcomes["rin_bounces"][i - 1]
            self.strike("rin", target, 0.90, crit=i not in misses, reduction=6, kind="skill")
        self.allies["rin"].buffs.pop("scholar", None)
        self.allies["rin"].gain_energy(30)
        self.record("rin", "Second Magic Experiment")
        self.joint_available = True
        self.resolve_deaths()

    def joint_attack(self):
        self.joint_available = False
        targets = self.living
        for i in range(4):
            for target in targets:
                self.strike("archer", target, 0.75, kind="joint", finish_salvo=i > 0)
        for i in range(1, 6):
            for target in targets:
                misses = self.choices["outcomes"]["joint_noncrit"].get(target, [])
                self.strike("rin", target, 0.60, crit=i not in misses, reduction=12,
                            kind="joint", finish_salvo=True)
        self.gain_sp("rin", 4)
        self.allies["rin"].gain_energy(10)
        self.bond_attack()
        self.record("rin", "Freeform Tohsaka Style")
        self.resolve_deaths()

    def archer_ultimate(self, target: str):
        self.use_ultimate("archer")
        # Fourteen 4% hits followed by the 44% finisher. All land even if
        # the target reaches zero HP before the animation ends.
        for i, share in enumerate([0.04] * 14 + [0.44]):
            self.strike("archer", target, 10 * share, reduction=90 * share,
                        kind="ultimate", finish_salvo=i > 0)
        self.charges = min(4, self.charges + 2)
        self.bond_attack()
        self.record("archer", "Unlimited Blade Works", target)
        self.resolve_deaths()

    def archer(self):
        turn = self.turns["archer"]
        if turn == self.choices["sparkle_ult_before_chain"]:
            self.sparkle_ultimate()
        chain = self.choices["chains"][turn - 1]
        unit = self.allies["archer"]
        for index, target in enumerate(chain["skills"], 1):
            if index > 5:
                raise Divergence("Circuit Connection is limited to five skills")
            self.spend_sp("archer", 2)
            self.strike("archer", target, 3.60, reduction=60, kind="skill",
                        extra=min(index - 1, 2))
            unit.gain_energy(30)
            unit.buffs.pop("scholar", None)
            self.ideals = min(4, self.ideals + 1)
            self.bond_attack()
            # Freeform checks the remaining pool BEFORE The Unreached Dream
            # pays out. Its animation and 4-SP refund occur after E1.
            joint = self.joint_available and (self.sp <= 3 or index == 5)
            if index == 3 and unit.stats.eidolon >= 1:
                self.gain_sp("archer", 2)
            self.record("archer", "Caladbolg II", target)
            self.resolve_deaths()
            if not self.living:
                return
            if joint:
                self.joint_attack()
            if not self.living:
                return
            if index == chain.get("ult_after"):
                self.archer_ultimate(chain["ultimate"])
            if not self.living or self.sp < 2:
                return

    def take_turn(self):
        actor = self.timeline.take_turn()
        self.turn += 1
        self.active = actor
        self.spent = 0
        if actor in ("left", "right"):
            self.rebel_turn(actor)
        elif actor == "boss":
            self.boss_turn()
        elif actor in self.turns:
            self.turns[actor] += 1
            if self.turns[actor] > {"dan": 2, "rin": 2, "sparkle": 2,
                                     "archer": 3, "dragon": 3}[actor]:
                raise Divergence(f"No further recorded decisions for {actor}")
            actions = {"dan": self.dan_basic, "rin": self.rin, "sparkle": self.sparkle,
                       "archer": self.archer, "dragon": self.dragon}
            actions[actor]()
            if actor in self.allies:
                self.allies[actor].end_turn()
        else:
            raise Divergence(f"{actor} has reached an unrecorded action")
        self.active = None
        self.resolve_deaths()

    def run(self):
        try:
            self.enter()
            while True:
                if not self.living:
                    if self.wave == 2:
                        return self
                    self.start_wave()
                self.take_turn()
        except Divergence as error:
            self.stop_reason = str(error)
            return self

    @property
    def won(self) -> bool:
        return self.wave == 2 and not self.living and not self.stop_reason


def load_choices(path: Path) -> dict:
    choices = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(choices, dict) or not isinstance(choices["outcomes"], dict):
        raise ValueError("Expected a rotation with recorded outcomes")
    if not isinstance(choices["chains"], list) or not choices["chains"]:
        raise ValueError("Expected at least one Archer skill chain")
    targets = {"left", "right", "boss", "inner_left", "inner_right", "outer_left", "outer_right"}

    def target(key):
        if key not in targets:
            raise ValueError(f"Unknown enemy target {key!r}")

    for key in ("dan_ult_primary", "dragon_primary", "rin_ult_primary"):
        target(choices[key])
    for key in choices["dan_basic"] + choices["outcomes"]["rin_bounces"]:
        target(key)
    for chain in choices["chains"]:
        if not isinstance(chain, dict) or not isinstance(chain["skills"], list) or not chain["skills"]:
            raise ValueError("Each Archer chain needs a list of skill targets")
        for key in chain["skills"]:
            target(key)
        if "ult_after" in chain:
            index = chain["ult_after"]
            if type(index) is not int or not 1 <= index <= len(chain["skills"]):
                raise ValueError("Archer's Ultimate must follow a skill within its chain")
            target(chain["ultimate"])
    outcomes = choices["outcomes"]
    for key in ("rin_aoe_noncrit", "joint_noncrit"):
        if not isinstance(outcomes[key], dict):
            raise ValueError(f"Expected target-specific hit numbers for {key}")
    return choices


def simulate(*, seed: int | None = None, stats: dict[str, Stats] | None = None,
             choices_path: Path = DATA / "choices.json") -> Battle:
    choices = load_choices(choices_path)
    return Battle(load_team() if stats is None else stats, choices, seed).run()
