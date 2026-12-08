# stalemates

**What:** every loadout vs every enemy with the standard policy (`duel_policy`), no potions. Counts fights that reach the 80-turn cap without a winner, and matchups whose average length is over 25 turns.

**Why:** with guarding, regen and stamina recovery, two careful fighters can loop forever. A capped fight in the matrix is reported as a loss, which hides the loop.

**Pass:** no fight reaches the cap (**FAIL**). No matchup averages over 25 turns (**WARN**: a slog, not a bug; the threshold is a first guess for "too long to be fun").
