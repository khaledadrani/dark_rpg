# arena_sessions

**What:** the prototype exactly as the player meets it: `dark-rpg --prototype` -> `run_arena` -> the game's own fight loop (`Game.run_combat`: menu, turn prompt, flee, invalid input, "fight again"), through `GameIO`. A scripted player answers every prompt at random: any menu option, Enter, nonsense and out-of-range numbers at the pickers; any combat key including flee (`f`), Enter and an invalid key; 1 to 4 fights per session. Half the sessions use the preset loadout, half pick their own.

**Why:** the other scenarios call the combat mode directly. Only this one runs the path you actually play, where the turn chart meets the real loop (a failed flee skips the resolve; a successful one ends the fight without the mode knowing).

**Pass (FAIL otherwise):** no crash; every fight ends as `win`, `dead` or `fled`; each session plays exactly the number of fights it asked for.
