# balance_weapons: Every weapon has a reason to exist; enemies and the boss are fair

Run 2026-12-08T18:31:02 · samples per cell 150 · seed 0 · config sha256 a88a8c5bd819 · overall **WARN**

| check | verdict | detail |
|---|---|---|
| no weapon is dominated by another | **WARN** | 10 dominated: dagger (by greatsword), rapier (by dagger), longsword (by dagger), scimitar (by greatsword), katana (by greatsword), spear (by pike), spiked_club (by greatsword), whip (by scimitar), twinblade (by greatsword), sorcerer_staff (by greatsword) |
| no enemy splits weapons into 'trivial' and 'hopeless' (spread <= 60 points) | **WARN** | shadow_knight 0..68% |
| boss is winnable with every weapon (>= 10% with 3 potions) | **WARN** | worst longsword 8% |
| boss is never a sure thing (<= 90% with 3 potions) | **PASS** | best pike 77% |

Win % per weapon (no potions, standard policy):

| weapon | hollow | ember_hollow | venom_hollow | beastman | shadow_knight | soul_contractor |
|---|---|---|---|---|---|---|
| dagger | 100 | 100 | 100 | 62 | 3 | 7 |
| rapier | 100 | 100 | 100 | 51 | 0 | 1 |
| longsword | 100 | 100 | 100 | 47 | 3 | 0 |
| scimitar | 100 | 100 | 100 | 56 | 19 | 5 |
| katana | 100 | 100 | 100 | 71 | 19 | 2 |
| greatsword | 100 | 99 | 99 | 77 | 62 | 27 |
| great_axe | 100 | 99 | 99 | 71 | 68 | 31 |
| battle_axe | 100 | 100 | 100 | 68 | 45 | 11 |
| spear | 100 | 100 | 100 | 77 | 1 | 5 |
| pike | 100 | 100 | 100 | 93 | 19 | 34 |
| halberd | 100 | 100 | 100 | 81 | 53 | 17 |
| mace | 100 | 99 | 99 | 45 | 59 | 3 |
| spiked_club | 100 | 99 | 99 | 47 | 23 | 0 |
| bow | 100 | 100 | 100 | 79 | 28 | 25 |
| crossbow | 100 | 100 | 100 | 79 | 17 | 25 |
| whip | 100 | 99 | 100 | 43 | 7 | 1 |
| scythe | 100 | 100 | 100 | 70 | 52 | 13 |
| twinblade | 100 | 100 | 100 | 79 | 34 | 6 |
| sorcerer_staff | 100 | 100 | 100 | 60 | 10 | 17 |

Boss win % with 3 potions:

| weapon | win % |
|---|---|
| longsword | 8 |
| whip | 11 |
| rapier | 29 |
| spiked_club | 29 |
| scimitar | 33 |
| mace | 38 |
| spear | 45 |
| katana | 46 |
| battle_axe | 53 |
| greatsword | 56 |
| twinblade | 58 |
| scythe | 59 |
| dagger | 61 |
| halberd | 69 |
| sorcerer_staff | 71 |
| great_axe | 73 |
| crossbow | 73 |
| bow | 75 |
| pike | 77 |
