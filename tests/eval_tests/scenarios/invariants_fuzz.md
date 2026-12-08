# invariants_fuzz

**What:** every loadout (each weapon; one-handers with each shield and the talisman; melee weapons with each infusion) fights every arms enemy, driven by a **random player** that presses any menu key, including one that does not exist. After **every turn** the runner checks, for both fighters:

- HP in 0..max, stamina in 0..max, MP in 0..max, ward in 0..cap;
- every status bar below its threshold (a full bar must have triggered and reset);
- no control countdown below 0;
- the condition chart matches the fighter's data (statecharts, DEFENSE_DESIGN.md 4h);
- with both standing, the turn chart is back at `FIGHT.TELEGRAPH`.

**Why:** a scripted unit test only walks the paths someone thought of. A random player walks the others: odd key orders, spells without MP, guard while exhausted, items with an empty pouch.

**Pass:** zero crashes and zero violations (**FAIL** otherwise; the trace shows the first ones with the turn).
