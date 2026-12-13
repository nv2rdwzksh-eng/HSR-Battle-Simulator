# HSR Battle Simulator

An offline Python simulator for the Archer recording described in the original project’s `PLAN.md`. The scenario is **Survival of the Fittest XI, Node 1** in Forgotten Hall. It follows the supplied team through both waves, from the opening Techniques to the final hit on the Harbinger.

## Run the replay

From the project folder, use Python 3.10 or newer. The simulator and tests use only the standard library.

```powershell
python -m hsr_sim --verify --report reports
python -m unittest
```

Open `reports/replay.html` in a browser. **Regular turn order** lists the 15 turns and the events each one contains. Expand any event to inspect the damage factors, running hit totals, HP, shields, Energy, Toughness and remaining Action Values (AV). You can filter by wave or actor. To compare against the video, select **Open local recording** and choose `Archer-Battle-Recording.mp4`. Expanding a row seeks to its reference timestamp. The file stays local. The simulation also runs without the video.

The command writes three files into the requested directory, replacing earlier copies with the same names.

| File | Contents |
| --- | --- |
| `replay.html` | Self-contained comparison with the recording and optional local video playback |
| `timeline.csv` | One row per event with turn owner, actor, target, timestamps, calculated and recorded totals, resources and differences |
| `trace.json` | Full-precision hit factors, character stats, choices, gauge readings, buffs, HP and comparison results |

## Reproduction result

The default run wins in **166.065 AV**, with 20 events in the first wave and 26 in the second. Video time includes menus, player input and animations. AV measures combat progress. Several events can share one AV, including separate units whose gauges reach zero together.

| Compared with the supplied recording | Result |
| --- | --- |
| Ordered combat events, actors, actions and targets | 46 of 46 |
| Final Total DMG readouts | 33 of 33 exact, maximum absolute difference 0 |
| Legible intermediate damage totals during animations | 50 of 50 in order |
| Visible Harbinger HP percentages | 26 of 26 |
| Sampled action queue numbers | 90 of 90, plus 2 Souldragon advance previews |

These are checks against the **same recording used to reconstruct the choices**. The figures describe this run. They do not establish accuracy on other encounters, teams or random rolls. Some counters, timestamps, phase boundaries and targets are inferred from surrounding frames. A blank recorded total means that the event had no separate Total DMG readout. Individual hits such as the Harbinger’s 69,033 self-Break have separate checks.

## Turn order

Dan Heng uses Earthrend, Sparkle uses Unreliable Narrator, Rin uses Conversion Charge and Archer starts combat with Clairvoyance. Entry includes the three setup Techniques’ effects, Archer’s opening damage and Dan Heng’s automatic Terra Omnibus on Archer. It occupies events 1–2 before any gauge advances.

| Wave | Owners of successive regular turns | Wave AV |
| --- | --- | ---: |
| 1 | Left Rebel → Right Rebel → Dan Heng → Souldragon → Rin → Sparkle → Archer | 65.836 |
| 2 | Harbinger → Archer → Souldragon → Dan Heng → Rin → Sparkle → Souldragon → Archer | 100.228 |

The terminal’s `T` column groups events by regular turn. Entry is turn 0. For example, events 30–32 show the enhanced Souldragon, Archer’s Mind’s Eye and the inner-left Sting’s delayed explosion on turn 10. Events 41–46 occupy a single Archer turn, including Rin’s joint follow-up and Archer’s Ultimate. The final two skills each deal 825,573 displayed damage.

## How the calculation works

- **Builds.** [team.json](hsr_sim/data/team.json) contains the four level-80 builds, their traces and Light Cones, and all 24 level-15 relics. Each substat stores `[roll count, sum of steps]`. The value is `count × low roll + sum of steps × increment`, where a mid roll contributes one step and a high roll contributes two. Flat stats retain the extra precision from the profile data. All 96 substats were checked against the profile values.
- **Action order.** [timeline.py](hsr_sim/timeline.py) tracks remaining distance on a 10,000-unit gauge. Time to act is distance divided by SPD. Each advance removes a fraction of a full gauge. Rin reaches 152.032 effective SPD with her trace, ahead of Sparkle at 151.892, even though both initially show 66 AV. Each wave gets fresh gauges. Party resources, active buffs and remaining Souldragon enhancements carry over.
- **Decisions.** [choices.json](hsr_sim/data/choices.json) describes player targets, interruption points for Ultimates, the Nemesis target and reconstructed random outcomes. [battle.py](hsr_sim/battle.py) resolves SP costs, refunds, Energy, Gem Energy, charges, shield effects, summons and follow-ups. For Archer’s third skill, the engine checks Rin’s trigger before paying the E1 refund. The joint attack resolves afterward and restores four SP.
- **Damage.** [state.py](hsr_sim/state.py) and [damage.py](hsr_sim/damage.py) multiply the hit base by damage bonus, CRIT, DEF, RES, vulnerability and Toughness factors. A hit keeps full precision through the calculation. Displayed Total DMG rounds down after summing the hits, including overkill. The opening two hits each display 29,121 but together display 58,243.
- **Enemy effects.** [encounter.py](hsr_sim/encounter.py) handles the two Rebels, the Harbinger and four Juvenile Stings. The first three explosions remove 30 Toughness each from the boss. When the final Sting falls, the boss exits Gene Duplication, takes a forced Physical Break and then receives the last explosion for 66,575. The Break calculation is `6,578.3735 × 2 × (0.5 + 600 / 120) × 0.5 × 0.9 × 2.12`, which displays 69,033.
- **Verification.** [verify.py](hsr_sim/verify.py) aligns the simulated sequence against [recording.csv](hsr_sim/data/recording.csv), then checks [checkpoints.json](hsr_sim/data/checkpoints.json) for partial totals, individual hits, resources, shields, Toughness estimates from bar lengths and queue values. The combat engine has no dependency on these observation files. The tests run the battle with file access disabled after loading the builds and choices.

## Try a different run

```powershell
python -m hsr_sim --verify --quiet
python -m hsr_sim --seed 15 --report reports/trial
Copy-Item hsr_sim/data/team.json my-team.json
python -m hsr_sim --team my-team.json --report reports/custom
```

Edit a copy of the team file to try a different SPD or ATK roll, or set Archer’s Eidolon to 0. Use `--choices path/to/choices.json` to adjust targets or timing in a copy of the decisions file. You can also call `hsr_sim.battle.simulate()` directly from Python and inspect `battle.events`, `battle.won` and `battle.stop_reason`.

The default mode holds the inferred CRIT outcomes and bounce targets fixed for comparisons. `--seed` resamples those rolls using the computed CRIT rates and surviving targets. It keeps the player’s decisions and enemy pattern fixed. If the planned actions become unavailable, the run stops with a reason and preserves the completed events. For example, alternate kill credit can leave Archer short of Energy. The seed controls this simulator’s random sequence. It cannot recover the game’s original seed.

A successful run returns 0. A stopped battle returns 1, as does any comparison difference with `--verify`. Invalid inputs and file errors return 2. `--quiet` hides the event table and retains differences.

## Scope and evidence

The current model implements the actions used in this recording. It assumes the same team order, equipment effects, trace levels, enemy pattern and two-wave stage. It stops at an unplanned enemy turn, an unsupported action or an illegal rotation. It has no general enemy AI, no alternate team builder and no later-cycle Aha or boss rotation. Sparkle’s excess-SP reserve and later status expirations are outside the demonstrated sequence.

Several details were fitted to the video. They include the initial Rebel gauge positions, the Harbinger’s speed increase and exit delay, the two Sting gauge groups, incoming hit ratios, the explosions’ damage ratio, and some hit splits. The default Rin bounce order, individual CRIT assignments and shield tie-breaks are compatible reconstructions. The recording does not uniquely identify each roll. The full-precision Energy and shield values in the trace are model outputs. Only explicitly listed checkpoints were verified against the footage.

### Data sources

- The local MP4 supplies the reference observations. The public [Fribbels showcase](https://fribbels.github.io/hsr-optimizer/#showcase) specified in PLAN.md supplied the equipment and roll data. The included build snapshot contains combat data only.
- [Nanoka’s stage page](https://hsr.nanoka.cc/maze/1036) and its [stage dataset](https://static.nanoka.cc/hsr/4.7.55/en/maze/1036.json) identify stage 30126111, difficulty group 3, elite group 266 and level 92 enemies. Enemy inputs come from [Rocking Rebel](https://hsr.nanoka.cc/monster/5013010), [Harbinger of Death](https://hsr.nanoka.cc/monster/3024030) and [Juvenile Sting](https://hsr.nanoka.cc/monster/8022012).
- The following builds use Nanoka’s 4.7.55 data, including Sparkle’s enhanced kit. The snapshots keep the replay independent of later site updates.

| Character | Build | Light Cone | Relic sets |
| --- | --- | --- | --- |
| [Archer](https://hsr.nanoka.cc/character/1015) | E1S1 | [The Hell Where Ideals Burn](https://hsr.nanoka.cc/lightcone/23046) | [Scholar Lost in Erudition](https://static.nanoka.cc/hsr/4.7.55/en/relicset/122.json) and [Tengoku@Livestream](https://static.nanoka.cc/hsr/4.7.55/en/relicset/324.json) |
| [Rin Tohsaka](https://hsr.nanoka.cc/character/1508) | E0S1 | [Flickering Stars](https://hsr.nanoka.cc/lightcone/23061) | Scholar and Tengoku |
| [Sparkle](https://hsr.nanoka.cc/character/1306) | Enhanced E0S5 | [Dance! Dance! Dance!](https://hsr.nanoka.cc/lightcone/21018) | [Sacerdos’ Relived Ordeal](https://static.nanoka.cc/hsr/4.7.55/en/relicset/121.json) and [Lushaka, the Sunken Seas](https://static.nanoka.cc/hsr/4.7.55/en/relicset/317.json) |
| [Dan Heng • Permansor Terrae](https://hsr.nanoka.cc/character/1414) | E0S1 | [Journey, Forever Peaceful](https://hsr.nanoka.cc/lightcone/21053) | [Self-Enshrouded Recluse](https://static.nanoka.cc/hsr/4.7.55/en/relicset/128.json) and Lushaka |

For the general damage factors see the [community damage reference](https://honkai-star-rail.fandom.com/wiki/Damage). The level 80 and 92 Break coefficients come from [AvatarBreakDamage.json](https://github.com/gffice/StarRailData/blob/ca821fbec8c6d6ae37ed323ed76d1fc998bae84b/ExcelOutput/AvatarBreakDamage.json).
