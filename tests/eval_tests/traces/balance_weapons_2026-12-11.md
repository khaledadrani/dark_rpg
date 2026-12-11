# balance_weapons: Every weapon has a reason to exist; enemies and the boss are fair

Run 2026-12-11T20:57:02 · samples per cell 150 · seed 0 · config sha256 fa32dce5faa6 · overall **WARN**

| check | verdict | detail |
|---|---|---|
| no weapon is dominated by another | **WARN** | 18 dominated: dagger (by bow), rapier (by dagger), longsword (by dagger), scimitar (by dagger), katana (by dagger), greatsword (by dagger), great_axe (by dagger), battle_axe (by dagger), spear (by dagger), pike (by dagger), halberd (by dagger), mace (by dagger), spiked_club (by dagger), crossbow (by bow), whip (by dagger), scythe (by dagger), twinblade (by dagger), sorcerer_staff (by dagger) |
| no enemy splits weapons into 'trivial' and 'hopeless' (spread <= 60 points) | **WARN** | beastman 6..93%; shadow_knight 0..87% |
| boss is winnable with every weapon (>= 10% with 3 potions) | **WARN** | worst battle_axe 0% |
| boss is never a sure thing (<= 90% with 3 potions) | **PASS** | best bow 56% |

Win % per weapon (no potions, standard policy):

| weapon | hollow | ember_hollow | venom_hollow | beastman | shadow_knight | soul_contractor |
|---|---|---|---|---|---|---|
| dagger | 100 | 100 | 100 | 82 | 84 | 13 |
| rapier | 100 | 100 | 100 | 50 | 68 | 1 |
| longsword | 100 | 100 | 100 | 29 | 35 | 0 |
| scimitar | 100 | 100 | 100 | 33 | 42 | 0 |
| katana | 100 | 100 | 100 | 44 | 55 | 1 |
| greatsword | 100 | 100 | 100 | 17 | 40 | 1 |
| great_axe | 100 | 100 | 99 | 29 | 53 | 3 |
| battle_axe | 100 | 100 | 97 | 11 | 21 | 0 |
| spear | 100 | 100 | 100 | 33 | 45 | 0 |
| pike | 100 | 100 | 100 | 43 | 54 | 2 |
| halberd | 100 | 100 | 100 | 33 | 55 | 0 |
| mace | 100 | 100 | 100 | 11 | 23 | 0 |
| spiked_club | 100 | 99 | 99 | 6 | 9 | 0 |
| bow | 100 | 100 | 100 | 93 | 87 | 22 |
| crossbow | 100 | 100 | 100 | 30 | 49 | 1 |
| whip | 100 | 100 | 100 | 49 | 35 | 0 |
| scythe | 100 | 100 | 100 | 51 | 66 | 0 |
| twinblade | 100 | 100 | 100 | 77 | 79 | 6 |
| sorcerer_staff | 100 | 82 | 100 | 11 | 0 | 0 |

Boss win % with 3 potions:

| weapon | win % |
|---|---|
| battle_axe | 0 |
| mace | 0 |
| spiked_club | 0 |
| sorcerer_staff | 0 |
| longsword | 1 |
| greatsword | 1 |
| scimitar | 2 |
| great_axe | 3 |
| spear | 3 |
| crossbow | 3 |
| whip | 3 |
| katana | 5 |
| pike | 6 |
| halberd | 7 |
| scythe | 9 |
| rapier | 14 |
| twinblade | 27 |
| dagger | 51 |
| bow | 56 |
