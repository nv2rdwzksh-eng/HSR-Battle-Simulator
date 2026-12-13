import unittest
from dataclasses import replace
from math import floor

from hsr_sim.battle import simulate
from hsr_sim.verify import boss_percent, observations, verify


class RecordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.battle = simulate()
        cls.events = cls.battle.events

    def test_recording(self):
        self.assertTrue(self.battle.won, self.battle.stop_reason)
        self.assertEqual(len(self.events), 46)
        self.assertEqual(sum(r.total is not None for r in observations()), 33)
        result = verify(self.events)
        self.assertTrue(result.ok, result.messages)
        self.assertAlmostEqual(self.events[-1].av, 166.06472730231715)
        self.assertEqual(self.events[-1].enemy_hp["boss"], 0)

    def test_total_is_truncated_after_summing_overkill(self):
        first = self.events[0]
        self.assertEqual([floor(h.damage) for h in first.hits], [29121, 29121])
        self.assertEqual(first.damage, 58243)
        self.assertEqual(boss_percent(self.events[-2]), 3)
        self.assertGreater(self.events[-1].damage, self.events[-2].enemy_hp["boss"])

    def test_wave_reset_and_buffs(self):
        last, first = self.events[19:21]
        self.assertEqual(first.wave, 2)
        self.assertEqual(last.queue["dragon"], 0)
        self.assertEqual(first.queue["dragon"], 8)
        self.assertAlmostEqual(first.wave_av, 10000 / (144 * 1.32))
        self.assertEqual((first.sp, first.gems, first.charges), (last.sp, last.gems, last.charges))
        self.assertIn("dream", first.buffs["archer"])
        self.assertNotIn("dream", self.events[29].buffs["archer"])

    def test_circuit_and_refund_order(self):
        skills = [e for e in self.events if e.action == "Caladbolg II"]
        self.assertEqual([e.sp for e in skills], [6, 4, 4, 6, 4, 2, 2, 0, 0, 2, 2, 0])
        self.assertEqual([e.gems for e in skills], [8, 10, 14, 20, 22, 24, 28, 30, 3, 9, 13, 15])
        joints = [e for e in self.events if e.action == "Freeform Tohsaka Style"]
        self.assertEqual([e.sp for e in joints], [8, 4])
        self.assertEqual(len({e.av for e in skills}), 3)

    def test_rapid_evolution_and_deferred_explosion(self):
        dragon, follow, death = self.events[29:32]
        self.assertEqual(dragon.enemy_hp["inner_left"], 0)
        self.assertTrue(all(h.crit == 1 for h in dragon.hits if h.target != "boss"))
        self.assertTrue(any(h.crit > 1 for h in dragon.hits if h.target == "boss"))
        self.assertEqual(follow.actor, "archer")
        self.assertGreater(follow.hits[0].crit, 1)
        self.assertEqual(death.actor, "inner_left")
        self.assertEqual(follow.av, death.av)
        self.assertGreater(death.enemy_hp["inner_right"], 0)
        self.assertEqual(round(self.events[34].enemy_hp["inner_right"]), 1543)

    def test_break_sequence(self):
        skill, forced, death = self.events[35:38]
        self.assertIn("break", [h.label for h in skill.hits])
        self.assertEqual([self.events[n-1].toughness["boss"] for n in (26, 27, 29, 30, 32, 33)],
                         [600, 570, 540, 480, 450, 420])
        self.assertEqual(skill.toughness["boss"], 420)
        self.assertEqual(forced.toughness["boss"], 0)
        self.assertAlmostEqual(forced.hits[0].vulnerability, 2.12)
        self.assertEqual(forced.hits[0].toughness, 0.9)
        self.assertEqual(death.hits[0].toughness, 1)
        self.assertAlmostEqual(self.events[40].hits[0].vulnerability, 2.40)
        self.assertEqual([boss_percent(e) for e in (skill, forced, death)], [80, 78, 77])

    def test_mutations_are_reported_and_realign(self):
        changed = self.events.copy()
        changed[10] = replace(changed[10], damage=0, target="right")
        changed.pop(20)
        review = verify(changed)
        self.assertFalse(review.ok)
        self.assertEqual(len(review.missing), 1)
        self.assertEqual(len(review.errors[10]), 2)
        self.assertFalse(any(review.errors[11:]))
        self.assertEqual(review.references[-1].seconds, 171.25)

    def test_toughness_difference_detected_despite_unchanged_damage(self):
        changed = self.events.copy()
        explosion = changed[26]
        changed[26] = replace(explosion, toughness={**explosion.toughness, "boss": 600})
        result = verify(changed)
        self.assertEqual(result.messages, ["Event 27 - toughness/boss 600 (recorded 570)"])

    def test_invariants(self):
        previous = 0
        for event in self.events:
            self.assertGreaterEqual(event.av, previous)
            previous = event.av
            self.assertTrue(0 <= event.sp <= self.battle.sp_cap)
            self.assertTrue(0 <= event.charges <= 4)
            self.assertGreaterEqual(event.gems, 0)
            for k, ally in self.battle.allies.items():
                self.assertTrue(0 < event.hp[k] <= ally.stats.hp)
                self.assertTrue(0 <= event.energy[k] <= ally.stats.energy_cap)
            self.assertTrue(all(v >= 0 for v in event.toughness.values()))
            self.assertTrue(all(v >= 0 for v in event.enemy_hp.values()))
