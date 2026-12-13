import json
import math
import unittest
from dataclasses import replace
from unittest.mock import patch

from hsr_sim.battle import Battle, simulate
from hsr_sim.damage import BOSS, REBEL, STING, Ally, break_base, defense_multiplier
from hsr_sim.state import Divergence
from hsr_sim.stats import DATA, load_team, substat
from hsr_sim.timeline import Timeline


class BuildTests(unittest.TestCase):
    def test_roll_steps(self):
        self.assertAlmostEqual(substat("speed", 3, 4), 2.3 + 2.3 + 2.6)
        self.assertAlmostEqual(substat("cr", 2, 2), 0.05832)
        self.assertAlmostEqual(substat("cd", 1, 2), 0.0648)
        self.assertAlmostEqual(substat("atk", 2, 3), 40.220669)
        with self.assertRaises(ValueError):
            substat("speed", 1, 3)

    def test_profile(self):
        specs = json.loads((DATA / "team.json").read_text(encoding="utf-8"))
        pieces = [p for s in specs.values() for p in s["relics"].values()]
        self.assertEqual(len(pieces), 24)
        self.assertTrue(all(len(p["rolls"]) == 4 for p in pieces))
        team = load_team()
        self.assertEqual([int(team[k].hp) for k in Battle.party], [3258, 2968, 5510, 3514])
        self.assertAlmostEqual(team["archer"].base_atk, 1203.048)
        self.assertAlmostEqual(team["archer"].atk, 3127.12054752)
        self.assertAlmostEqual(team["archer"].cr, 1.00824)
        self.assertAlmostEqual(team["archer"].quantum, 0.612803)
        self.assertAlmostEqual(team["rin"].speed, 131.632)
        self.assertAlmostEqual(team["rin"].err, 1.194394)
        self.assertAlmostEqual(team["sparkle"].cd, 1.88048)
        self.assertAlmostEqual(team["dan"].shield_bonus, 0.34)

    def test_stage(self):
        self.assertEqual([int(spec.hp) for spec in (REBEL, STING, BOSS)], [1076698, 418716, 4785328])
        self.assertEqual(BOSS.defense, 1120)
        self.assertAlmostEqual(defense_multiplier(80, 1120, 0.2), 100 / 189.6)
        self.assertEqual(defense_multiplier(80, 1120, 2), 1.0)
        self.assertAlmostEqual(break_base(92, "physical", 600), 6578.3735 * 11)

    def test_shield_first(self):
        unit = Ally(load_team()["dan"])
        hp = unit.hp
        unit.shield = 10.5
        unit.take_hit(7)
        self.assertEqual(unit.hp, hp)
        unit.take_hit(8)
        self.assertEqual(unit.shield, 0)
        self.assertEqual(unit.hp, hp - 4.5)


class TurnTests(unittest.TestCase):
    def test_near_ties_use_unrounded_av(self):
        t = Timeline()
        t.add("sparkle", 151.892)
        t.add("rin", 152.032)
        self.assertEqual(t.display(), {"rin": 66, "sparkle": 66})
        self.assertEqual(t.take_turn(), "rin")
        self.assertEqual(t.display()["sparkle"], 1)
        self.assertEqual(t.take_turn(), "sparkle")
        self.assertAlmostEqual(t.elapsed, 10000 / 151.892)

    def test_advance_uses_full_distance_and_speed_preserves_progress(self):
        t = Timeline()
        t.add("a", 100)
        t.add("b", 200)
        self.assertEqual(t.take_turn(), "b")
        t.gauges["a"].speed *= 2
        self.assertEqual(t.gauges["a"].av, 25)
        t.gauges["a"].advance(0.24)
        self.assertEqual(t.gauges["a"].av, 13)
        t.gauges["a"].advance(1)
        self.assertEqual(t.take_turn(), "a")
        self.assertEqual(t.elapsed, 50)

    def test_same_av_stable_order_and_invalid_speed(self):
        t = Timeline()
        t.add("z", 165, 0)
        t.add("a", 165, 0)
        self.assertEqual([t.take_turn(), t.take_turn()], ["z", "a"])
        self.assertEqual(t.elapsed, 0)
        with self.assertRaises(ValueError):
            t.add("bad", 0)


class IndependenceTests(unittest.TestCase):
    def test_engine_never_reads_recorded_values(self):
        team = load_team()
        choices = json.loads((DATA / "choices.json").read_text(encoding="utf-8"))
        with patch("pathlib.Path.open", side_effect=AssertionError("Unexpected file dependency")):
            battle = Battle(team, choices, None).run()
        self.assertTrue(battle.won)

    def test_attack_change_moves_damage(self):
        team = load_team()
        team["archer"] = replace(team["archer"], atk=team["archer"].atk + 100)
        altered = simulate(stats=team)
        self.assertGreater(altered.events[0].damage, simulate().events[0].damage)

    def test_speed_change_moves_turn(self):
        team = load_team()
        team["sparkle"] = replace(team["sparkle"], speed=155)
        battle = simulate(stats=team)
        first = next(e for e in battle.events if e.actor in ("sparkle", "rin"))
        self.assertEqual(first.actor, "sparkle")
        self.assertTrue(math.isclose(first.av, 10000 / 155))

    def test_no_e1_no_refund(self):
        team = load_team()
        team["archer"] = replace(team["archer"], eidolon=0)
        battle = simulate(stats=team)
        third = [e for e in battle.events if e.action == "Caladbolg II"][2]
        self.assertEqual(third.sp, 2)
        self.assertFalse(battle.won)
        self.assertTrue(battle.stop_reason)

    def test_seeded_outcomes_are_reproducible(self):
        a = simulate(seed=17)
        self.assertEqual(a.events, simulate(seed=17).events)
        self.assertNotEqual(a.events, simulate().events)

    def test_resource_guards(self):
        battle = Battle(load_team(), {}, None)
        with self.assertRaises(Divergence):
            battle.spend_sp("archer", 4)
        with self.assertRaises(Divergence):
            battle.use_ultimate("archer")
