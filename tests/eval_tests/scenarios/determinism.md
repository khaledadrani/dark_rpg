# determinism

**What:** four varied duels (shield + shock infusion, poison dagger, caster with talisman vs the boss, bow) are each played twice with the same seed; every message of the fight is hashed and compared.

**Why:** AGENTS.md: "same seed => same run". Replays (`--seed` in the run log), the matrix and every eval depend on it. A hidden source of randomness (a set iterated in hash order, a clock) breaks all of them silently.

**Pass:** every pair identical (**FAIL** otherwise).
