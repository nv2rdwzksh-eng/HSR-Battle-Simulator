"""Two waves of Survival of the Fittest XI, node 1."""

from .damage import BOSS, REBEL, STING, Hit, break_base, defense_multiplier
from .state import Battlefield, Divergence
from .timeline import Timeline


class Encounter(Battlefield):
    def start_wave(self):
        self.wave += 1
        self.enemies.clear()
        self.prior_av += self.timeline.elapsed
        self.timeline = Timeline()
        for name, ally in self.allies.items():
            # Rin's trace uses her intrinsic 102 SPD, not her equipped SPD.
            bonus = 0.20 * ally.stats.base_speed if name == "rin" else 0.0
            self.timeline.add(name, ally.stats.speed + bonus)
        if self.wave == 1:
            self.spawn("left", REBEL)
            self.spawn("right", REBEL)
            self.timeline.gauges["dan"].advance(0.40)
        else:
            self.timeline.add("dragon", 165)
            self.spawn("boss", BOSS)
            # The Aha icon stays behind the party throughout this wave.
            self.timeline.add("aha", 90)

    def rebel_turn(self, name: str):
        if self.turns.get(name, 0):
            raise Divergence(f"{name} Rebel survived to take a second turn")
        self.turns[name] = 1
        for target in ("dan", "sparkle", "rin"):
            self.incoming(name, target, 2.8, "imaginary")
        self.record(name, "Sweep the Left!", "dan+sparkle+rin")
        if name == "left":
            self.record(name, "Performance Rehearsal", "left")
        else:
            for target in ("archer", "rin", "sparkle"):
                self.incoming(name, target, 2.8, "imaginary")
            self.record(name, "Sweep the Right!", "archer+rin+sparkle")

    def boss_turn(self):
        if self.gene or self.enemies["boss"].exposed:
            raise Divergence("Harbinger reached an unrecorded turn")
        self.incoming("boss", "rin", 2.65, "fire")
        self.record("boss", "Malignform Elytra", "rin")
        self.gene = True
        self.timeline.gauges["boss"].speed *= 1.5
        for name in ("outer_left", "inner_left", "inner_right", "outer_right"):
            # The observed queue has a 44 AV group and a 58 AV group.
            self.spawn(name, STING, initial=0.75 if name.endswith("left") else 1.0)
        self.record("boss", "Rend, Putrefy, Engorge")
        self.nemesis = self.choices["nemesis"]
        if self.nemesis != "archer":
            raise Divergence("This rotation requires Archer as Nemesis")
        for name in (self.nemesis, "dragon"):
            self.timeline.gauges[name].advance(1)
        self.record("boss", "Nemesis", self.nemesis)

    def end_duplication(self):
        self.gene = False
        self.nemesis = None
        boss = self.enemies["boss"]
        boss.exposed = True
        gauge = self.timeline.gauges["boss"]
        gauge.speed = boss.spec.speed
        gauge.advance(-2.25)  # phase delay plus physical break
        if boss.toughness:
            # The boss inflicts this on itself. Apply exposure now, before
            # Entomon Eulogy grants its fourth vulnerability stack.
            self.apply(Hit(
                "boss", "boss", "physical",
                break_base(boss.spec.level, "physical", boss.spec.toughness),
                defense=defense_multiplier(boss.spec.level, boss.spec.defense),
                vulnerability=self.vulnerability("boss", "boss"),
                toughness=0.9, reduction=boss.toughness, label="break",
            ))
        self.record("boss", "Gene Duplication ends", "boss")

    def resolve_deaths(self):
        # The enhanced dragon's queued Mind's Eye has priority over this queue.
        while self.pending_deaths:
            source = self.pending_deaths.pop(0)
            monster = self.enemies[source].spec
            if monster != STING:
                continue
            if self.living == ["boss"] and self.gene:
                self.end_duplication()
            for name in self.living:
                enemy = self.enemies[name]
                self.apply(Hit(
                    source, name, "wind", monster.hp * 0.15,
                    defense=defense_multiplier(monster.level, enemy.spec.defense),
                    resistance=1 - enemy.resistance("wind"),
                    vulnerability=self.vulnerability(name, source),
                    toughness=0.9 if enemy.toughness else 1,
                    reduction=min(30, enemy.toughness) if "wind" in enemy.spec.weaknesses else 0,
                    label="death",
                ))
                enemy.eulogy_stacks += 1
            self.record(source, "Entomon Eulogy")
