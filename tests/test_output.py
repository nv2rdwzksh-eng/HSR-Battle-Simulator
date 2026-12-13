import csv
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from hsr_sim.__main__ import main
from hsr_sim.battle import simulate
from hsr_sim.report import render
from hsr_sim.stats import DATA
from hsr_sim.verify import verify


class OutputTests(unittest.TestCase):
    def invoke(self, *args):
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["--quiet", *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_turns_and_interrupts(self):
        events = simulate().events
        groups = [(turn, list(group)) for turn, group in groupby(events, key=lambda e: e.turn)]
        self.assertEqual([turn for turn, _ in groups], list(range(16)))
        self.assertEqual([group[0].active for _, group in groups], [
            None, "left", "right", "dan", "dragon", "rin", "sparkle", "archer",
            "boss", "archer", "dragon", "dan", "rin", "sparkle", "dragon", "archer",
        ])
        for _, group in groups:
            self.assertEqual(len({e.av for e in group}), 1)
            self.assertEqual(len({e.active for e in group}), 1)
        self.assertEqual([e.actor for e in groups[10][1]], ["dragon", "archer", "inner_left"])
        self.assertEqual([e.actor for e in groups[11][1]], ["dan", "archer", "rin"])

    def test_exports(self):
        with TemporaryDirectory(dir=Path.cwd()) as temp:
            path = Path(temp) / "battle report"
            code, stdout, stderr = self.invoke("--report", str(path), "--verify")
            self.assertEqual(code, 0, stderr)
            self.assertIn("33/33", stdout)
            data = json.loads((path / "trace.json").read_text(encoding="utf-8"))
            self.assertTrue(data["won"])
            self.assertIsNone(data["seed"])
            self.assertEqual(len(data["events"]), 46)
            self.assertEqual(data["events"][42]["hits"][-1]["label"], "ultimate")
            with (path / "timeline.csv").open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 46)
            self.assertEqual([r["delta"] for r in rows if r["video_total"]], ["0"] * 33)
            self.assertEqual(rows[-1]["turn_owner"], "Archer")
            self.assertEqual(rows[36]["direction"], "forced break")
            self.assertEqual(rows[36]["damage"], "69033")
            self.assertEqual(rows[36]["video_total"], "")
            page = (path / "replay.html").read_text(encoding="utf-8")
            self.assertNotIn("{{", page)
            self.assertEqual(page.count('<details class="event"'), 46)
            self.assertIn('data-time="171.25"', page)
            self.assertIn("Victory in 166.065 AV", page)

    def test_different_rolls_fail_strict_comparison(self):
        code, stdout, _ = self.invoke("--seed", "15", "--verify")
        self.assertEqual(code, 1)
        self.assertIn("Victory", stdout)
        self.assertIn("recorded", stdout)
        self.assertEqual(self.invoke("--seed", "15")[0], 0)

    def test_partial_trial_remains_inspectable(self):
        battle = simulate(seed=6)
        self.assertFalse(battle.won)
        self.assertIn("Energy", battle.stop_reason)
        review = verify(battle.events)
        self.assertFalse(review.ok)
        self.assertTrue(review.missing)
        page = render(battle, review, 6)
        self.assertIn("Random trial with seed 6", page)
        self.assertIn("Missing archer", page)
        self.assertIn("Stopped", page)
        self.assertEqual(self.invoke("--seed", "6")[0], 1)

    def test_invalid_edits_are_rejected(self):
        with TemporaryDirectory(dir=Path.cwd()) as temp:
            path = Path(temp) / "input.json"
            team = json.loads((DATA / "team.json").read_text(encoding="utf-8"))
            team["rin"]["relics"]["feet"]["rolls"]["cr"] = [1, 3]
            path.write_text(json.dumps(team), encoding="utf-8")
            code, _, stderr = self.invoke("--team", str(path))
            self.assertEqual(code, 2)
            self.assertIn("roll count", stderr)
            choices = json.loads((DATA / "choices.json").read_text(encoding="utf-8"))
            choices["chains"][0]["skills"][0] = "nonexistent"
            path.write_text(json.dumps(choices), encoding="utf-8")
            code, _, stderr = self.invoke("--choices", str(path))
            self.assertEqual(code, 2)
            self.assertIn("Unknown enemy target", stderr)

    def test_missing_input_has_an_actionable_error(self):
        code, _, stderr = self.invoke("--team", "absent-builds.json")
        self.assertEqual(code, 2)
        self.assertIn("absent-builds.json", stderr)
        self.assertNotIn("Traceback", stderr)
