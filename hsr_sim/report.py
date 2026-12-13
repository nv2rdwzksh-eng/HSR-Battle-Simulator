"""Terminal, spreadsheet-friendly CSV and portable offline report."""

import csv
import json
from dataclasses import asdict
from html import escape
from itertools import groupby
from math import floor
from pathlib import Path

from .battle import Battle
from .state import Event
from .verify import Review, boss_percent

NAMES = {
    "archer": "Archer", "rin": "Rin", "sparkle": "Sparkle", "dan": "Dan Heng",
    "dragon": "Souldragon", "boss": "Harbinger", "left": "Left Rebel",
    "right": "Right Rebel", "inner_left": "Inner L Sting", "outer_left": "Outer L Sting",
    "inner_right": "Inner R Sting", "outer_right": "Outer R Sting", "aha": "Aha", "all": "All",
}


def name(key):
    return " + ".join(NAMES.get(k, k) for k in key.split("+"))


def timecode(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:05.2f}"


def counts(battle: Battle, review: Review):
    matching = sum(ref is not None and ref.total == e.damage
                   for ref, e in zip(review.references, battle.events))
    return matching, review.expected_totals


def console(battle: Battle, review: Review, quiet: bool):
    if not quiet:
        print("  #  Video    W   T       AV  Actor          Action                          Target          Damage  SP Gem")
        for i, (e, ref) in enumerate(zip(battle.events, review.references), 1):
            ts = timecode(ref.seconds) if ref else "   -   "
            delta = "*" if review.errors[i - 1] else " "
            damage = f"{e.damage:,}" if e.hits else "-"
            target = "Party (3)" if "+" in e.target else name(e.target)
            print(f"{delta}{i:2}  {ts:>7}  {e.wave}  {e.turn:2}  {e.av:7.3f}  {name(e.actor):13}  "
                  f"{e.action:30}  {target:13} {damage:>9}  {e.sp:2} {e.gems:3}")
    result = "Victory" if battle.won else f"Stopped. {battle.stop_reason}"
    av = battle.events[-1].av if battle.events else 0
    matches, total = counts(battle, review)
    print(f"{result} | {len(battle.events)} events | {av:.3f} AV | "
          f"{matches}/{total} Total DMG values matched")
    if review.ok:
        print("All recording checks passed.")
    else:
        for message in review.messages:
            print(message)


def export(battle: Battle, review: Review, dest: Path, seed: int | None):
    dest.mkdir(parents=True, exist_ok=True)
    events = battle.events
    payload = {
        "seed": seed, "won": battle.won, "stop_reason": battle.stop_reason,
        "stats": {k: asdict(v.stats) for k, v in battle.allies.items()},
        "choices": battle.choices,
        "events": [asdict(e) for e in events],
        "review": asdict(review),
    }
    (dest / "trace.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False,
                                                allow_nan=False) + "\n", encoding="utf-8")
    with (dest / "timeline.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["event", "video_seconds", "wave", "turn", "turn_owner", "av", "wave_av", "actor", "action",
                         "target", "direction", "damage", "video_total", "delta", "sp", "gems",
                         "charges", "punchlines", "dragon_stacks", "boss_hp_pct", "boss_toughness",
                         *[f"{k}_energy" for k in battle.party], "differences"])
        for i, (e, ref, errors) in enumerate(zip(events, review.references, review.errors), 1):
            total = ref.total if ref else None
            writer.writerow([i, ref.seconds if ref else None, e.wave, e.turn, name(e.active or "Entry"),
                             round(e.av, 6), round(e.wave_av, 6),
                             name(e.actor), e.action, name(e.target), direction(e),
                             e.damage if e.hits else None, total, e.damage - total if total else None,
                             e.sp, e.gems, e.charges, e.punchlines, e.dragon_stacks, boss_percent(e),
                             e.toughness.get("boss"), *[round(e.energy[k], 4) for k in battle.party],
                             " | ".join(errors)])
    (dest / "replay.html").write_text(render(battle, review, seed), encoding="utf-8")


def direction(e: Event) -> str:
    if not e.hits:
        return "support"
    return {"incoming": "incoming", "death": "enemy effect", "break": "forced break"}.get(
        e.hits[0].label, "outgoing")


def table(headings: str, rows) -> str:
    head = "".join(f'<th scope="col">{escape(s)}</th>' for s in headings.split("|"))
    cells = ["<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in row) + "</tr>" for row in rows]
    return (f'<div class="scroll"><table><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(cells)}</tbody></table></div>')


def detail(e: Event) -> str:
    turn = f"Turn {e.turn} · {escape(name(e.active))}" if e.active else "Combat entry"
    parts = [f"<p><b>{turn}</b> &nbsp;·&nbsp; AV {e.av:.3f} &nbsp;·&nbsp; Wave AV {e.wave_av:.3f}</p>"]
    if e.hits:
        rows = []
        subtotal = 0.0
        for h in e.hits:
            subtotal += h.damage
            factors = (h.bonus, h.crit, h.defense, h.resistance, h.vulnerability, h.toughness)
            rows.append([name(h.source), name(h.target), h.label, f"{h.base:,.2f}",
                         *(f"{x:.4f}" for x in factors), f"{h.damage:,.2f}", f"{floor(subtotal):,}"])
        parts.extend([
            f"<h3>Damage calculation · {direction(e)}</h3>",
            table("Source|Target|Hit|Base|DMG|CRIT|DEF|RES|Vuln.|Tough.|Damage|Running sum", rows),
            "<p>The six multipliers use full precision. The running sum includes overkill.</p>",
        ])
    party = table("Ally|HP|Shield|Energy", (
        (name(k), f"{floor(v):,}", f"{floor(e.shields[k]):,}", f"{e.energy[k]:.2f}")
        for k, v in e.hp.items()))
    enemies = table("Enemy|HP|Toughness", (
        (name(k), f"{floor(v):,}", f"{e.toughness[k]:g}") for k, v in e.enemy_hp.items()))
    queue = " &nbsp;·&nbsp; ".join(f"{escape(name(k))} {v}" for k, v in e.queue.items())
    parts.extend([
        f'<div class="states"><div><h3>Party after action</h3>{party}</div>',
        f'<div><h3>Enemy field</h3>{enemies}</div></div>',
        f"<p><b>Archer charges</b> {e.charges}"
        f" &nbsp;·&nbsp; <b>Dragon charges</b> {e.dragon_stacks}"
        f" &nbsp;·&nbsp; <b>Punchlines</b> {e.punchlines}</p>",
        f"<p><b>Remaining AV</b> &nbsp; {queue}</p>",
    ])
    return "".join(parts)


def turns(events: list[Event]) -> str:
    rows = []
    previous = 0
    for turn, group in groupby(enumerate(events, 1), key=lambda pair: pair[1].turn):
        items = list(group)
        first, e = items[0]
        last = items[-1][0]
        span = str(first) if first == last else f"{first}–{last}"
        rows.append([turn or "Entry", e.wave, name(e.active) if e.active else "Techniques",
                     f"{e.av - previous:.3f}", f"{e.wave_av:.3f}", f"{e.av:.3f}", span])
        previous = e.av
    return table("Turn|Wave|Turn owner|AV elapsed|Wave AV|Total AV|Events", rows)


def evidence(checkpoints: dict) -> str:
    if not checkpoints:
        return ""
    labels = {
        "subtotals": "Intermediate totals", "hit_damage": "Hit values", "hp": "HP",
        "shields": "Shield", "queue": "Remaining AV", "dragon_preview": "Dragon AV preview",
        "punchlines": "Punchlines", "dragon_stacks": "Dragon charges", "charges": "Archer charges",
        "toughness": "Toughness from bar length",
    }
    rows = []
    for key, data in checkpoints.items():
        if isinstance(data, dict):
            value = " · ".join(f"{name(unit)} {n:,}" for unit, n in data.items())
        elif isinstance(data, list):
            value = " → ".join(f"{n:,}" for n in data)
        else:
            value = str(data)
        rows.append(f"<p><b>{escape(labels[key])}</b> &nbsp; {escape(value)}</p>")
    return '<div class="evidence"><h3>Additional checks from the recording</h3>' + "".join(rows) + "</div>"


def event_row(i, e, ref, errors, checkpoints):
    ts = timecode(ref.seconds) if ref else "—"
    at = ref.seconds if ref else ""
    total = ref.total if ref else None
    amount = f"{e.damage:,}" if e.hits else "—"
    recorded = f"{total:,}" if total is not None else "—"
    delta = f"{e.damage - total:+,}" if total is not None and total != e.damage else ""
    issue = escape(" · ".join(errors))
    percent = boss_percent(e)
    hp = f"{percent}%" if percent is not None else "—"
    target = name(e.target)
    if e.target == "all":
        target = "All enemies" if e.hits or e.actor == "boss" else "Party"
    if e.action == "Rend, Putrefy, Engorge":
        target = "Field"
    return f"""
<details class="event" data-who="{escape(e.actor)}" data-wave="{e.wave}"
         data-error="{int(bool(errors))}" data-time="{at}">
 <summary class="line">
  <span class="no">{i:02}</span><span class="time">{ts}</span><span class="av">{e.av:.2f}</span>
  <span class="unit">{escape(name(e.actor))}</span><span class="action">{escape(e.action)}</span>
  <span class="target">{escape(target)}</span>
  <span class="damage">{amount}</span><span class="recorded">{recorded}</span>
  <span class="sp">{e.sp}</span><span class="gems">{e.gems}</span><span class="hp">{hp}</span>
 </summary>
 <div class="panel">
  <p class="alert">{issue}</p>
  <p class="compact">{escape(target)} · {e.sp} SP · {e.gems} gems · Boss {hp}</p>
  <p class="compact">Calculated {amount} · Recorded total {recorded} {delta}</p>
  {detail(e)}
  {evidence(checkpoints)}
 </div>
</details>"""


def render(battle: Battle, review: Review, seed: int | None) -> str:
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    matches, total = counts(battle, review)
    av = battle.events[-1].av if battle.events else 0
    status = "Victory" if battle.won else "Stopped"
    comparison = "All checks passed" if review.ok else "Differences found"
    title = f"{status} in {av:.3f} AV" if battle.won else status
    summary = f"{comparison} · {matches} of {total} damage totals match"
    mode = f"Random trial with seed {seed}" if seed is not None else "Reconstructed rolls"
    stats = table("Character|HP|ATK|DEF|SPD|CRIT Rate|CRIT DMG|Energy cap", (
        (name(k), f"{s.hp:,.2f}", f"{s.atk:,.2f}", f"{s.defense:,.2f}", f"{s.speed:.3f}",
         f"{s.cr:.3%}", f"{s.cd:.3%}", s.energy_cap)
        for k, ally in battle.allies.items() for s in [ally.stats]))
    sections = []
    for wave, label in [(1, "Rocking Rebels"), (2, "Harbinger of Death")]:
        rows = [event_row(i, e, ref, errors, review.checkpoints[i - 1])
                for i, (e, ref, errors) in enumerate(zip(battle.events, review.references, review.errors), 1)
                if e.wave == wave]
        if rows:
            sections.append(f'<section data-group="{wave}"><h2>Wave {wave} <span>{label}</span></h2>'
                            + "".join(rows) + "</section>")
    actors = dict.fromkeys(e.actor for e in battle.events)
    options = "".join(f'<option value="{escape(k)}">{escape(name(k))}</option>' for k in actors)
    issues = [battle.stop_reason, *review.missing]
    values = {
        "RESULT": title, "COMPARISON": summary, "MODE": mode, "STATS": stats,
        "ISSUES": escape(" · ".join(s for s in issues if s)), "OPTIONS": options,
        "COUNT": str(len(battle.events)), "ROWS": "".join(sections),
        "TURNS": turns(battle.events),
        "STATUS": "pass" if review.ok else "fail",
    }
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    return template
