"""Run from the repository root with python -m hsr_sim --verify."""

import argparse
import sys
from pathlib import Path

from .battle import simulate
from .report import console, export
from .stats import DATA, load_team
from .verify import verify


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Replay the Archer team on Forgotten Hall XI, node 1.")
    parser.add_argument("--verify", action="store_true",
                        help="exit with a failure if any recording check differs")
    parser.add_argument("--report", type=Path, metavar="DIR",
                        help="write replay.html, timeline.csv and trace.json into DIR")
    parser.add_argument("--team", type=Path, default=DATA / "team.json",
                        help="use a copy of team.json with adjusted stats or rolls")
    parser.add_argument("--choices", type=Path, default=DATA / "choices.json",
                        help="use different decisions or inferred outcomes")
    parser.add_argument("--seed", type=int, help="resample crits and Rin's bounce targets")
    parser.add_argument("--quiet", action="store_true", help="skip the full timeline in the terminal")
    args = parser.parse_args(argv)
    try:
        stats = load_team(args.team)
        battle = simulate(stats=stats, choices_path=args.choices, seed=args.seed)
        review = verify(battle.events)
        console(battle, review, args.quiet)
        if args.report:
            export(battle, review, args.report, args.seed)
            print(f"Report saved in {args.report.resolve()}")
    except (OSError, ValueError, KeyError, IndexError, TypeError, OverflowError) as err:
        print(f"Could not process replay inputs or outputs. {err}", file=sys.stderr)
        return 2
    return int(not battle.won or (args.verify and not review.ok))


if __name__ == "__main__":
    sys.exit(main())
