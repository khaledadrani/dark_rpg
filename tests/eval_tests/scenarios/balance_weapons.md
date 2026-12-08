# balance_weapons

**What:** the 19 weapons (no off-hand, no infusion, fair stats from `fit_stats`) vs every arms enemy, standard policy, no potions; then every weapon vs the boss with 3 potions.

**Checks (all WARN):**
1. **No dominated weapon.** A weapon is dominated when another one leaves at least as much HP against every enemy and 5+ points more against one. A dominated weapon is a trap: nobody informed should pick it.
2. **Spread per enemy at most 60 win-% points** between the best and worst weapon. A wider gap means the enemy is trivial for some weapons and hopeless for others, instead of harder or easier.
3. **Boss winnable with every weapon:** at least 10% with 3 potions.
4. **Boss never a sure thing:** at most 90% with 3 potions.

**Why:** DESIGN.md goal 1, "fun = meaningful decisions": a weapon choice is only a decision if each weapon is the right answer somewhere.
