# HSR-Battle-Simulator

The goal of this project is to build a relatively accurate battle simulator in Honkai: Star Rail. Workspace: C:\Users\jason\Desktop\HSR-Battle-Simulator 

## Begin with Archer

**My Team: Archer; Rin Tohsaka; Sparkle; Dan Heng Permansor Terrae.**

Let's start with Archer. As a character on the Path of the Hunt, all of his damage-dealing abilities are single-target attacks, making him relatively easy to simulate. To make it even simpler, I specifically chose the "Forgotten Hall" mode because it has fewer special mechanics. I have prepared a recording of an actual battle, which is stored in the project root directory.

### How to obtain detailed stats and mechanics?

Please browse the webpage: https://hsr.nanoka.cc/. This is a Wiki-like webpage that accurately describes all characters' base stats and skills. It also describes the effects of Relics, Light Cones, and Eidolons. For enemies, it also describes enemy skills, their interaction mechanics with our side, and the enemies' exact HP, DEF, resistances, and other values.

Important notice: I have tried to make the battle easier, yet there can be some confusions when it comes to obscure interactions. If you encounter those scenarios, try to rewrite your code in a different understanding, and redo the simulation. You are not supposed to raise a clarification question during your work. If the damage number still deviates greatly, report it. 

Notes:

(1) The left column of the website has navigation bars for Characters, Light Cones, and Relics. Eidolon information is under the character entries.

(2) The video records a battle in Forgotten Hall Stage 11, Node 1. For enemy information for this stage, see https://hsr.nanoka.cc/maze/1036. Turn to Stage 11 -> Node 1.

(3) When first entering the website, it may default to the Chinese version. You can click the settings icon in the bottom right corner to switch languages for easier reading.

### How to obtain accurate stats of my characters?

#### Substat System

To fetch accurate data, we must first understand how the relic substats system work. The following table lists the exact value for every relic substat, which avoids the problem of decimal truncation in the game display.

| Substat | Low Roll (Step 0) | Mid Roll (Step 1) | High Roll (Step 2) |
| --- | --- | --- | --- |
| SPD | 2.0 | 2.3 | 2.6 |
| CRIT Rate | 2.592% | 2.916% | 3.24% |
| CRIT DMG | 5.184% | 5.832% | 6.48% |
| HP% / ATK% / EHR / Effect RES | 3.456% | 3.888% | 4.32% |
| DEF% | 4.32% | 4.86% | 5.40% |
| Break Effect | 5.184% | 5.832% | 6.48% |
| Flat HP | 33.87 | 38.10 | 42.34 |
| Flat ATK / Flat DEF | 16.94 | 19.05 | 21.17 |

#### Fetch My Characters' Stats

Go to this website: https://fribbels.github.io/hsr-optimizer#showcase?id=161238544. (Note: 161238544 is my UID in the game.) Normally, you can see all the four required characters' information.

The page shows clear details of my character stats. For example, "E1" means my Archer has unlocked its first Eidolon. You can also see what light cone and what relics suit they are equipped. Most importantly, the substats:

Click on the "Substat Rolls" button beneath the display board. For each relic, the low/mid/high rolls are displayed in different colors of small squares right after the substat icon:

- Low roll: An almost white square.
- Mid roll: Light blue square.
- High roll: Blue square.

Finally, refer to the above table, and now you have the exact data!

### Reproduce the full character turn order.

After collecting all the information you need, you may begin to build the simulation program. Actively refer to the video for assessment on accuracy. 

However, the video is large and it lasts for almost 3 minutes, and we shall assume that deviations can frequently occur in your simulation process. A stop is preferred if too many deviations cannot be handled, or my 5-hour usage limit runs out.