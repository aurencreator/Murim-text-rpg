# Murim — a text cultivation sandbox

A text-based murim game where **Python owns every number** and the chatbot you play with only writes the words.

```
pip install -r requirements.txt
python -m murim.mcp_server   # THE way to play: the chatbot becomes the narrator (saves to ~/.murim/save.json, override with MURIM_HOME)
python -m murim              # optional local test harness
python -m pytest -q          # tests
```

## Design in one paragraph
Stats start flat at 5 and are only earned (training, labor, study, meditation; meditating gives a little Spirit and Will each day, slower than `train`). Each realm has a **stat pool** (total of the six stats: 54 / 78 / 108 / 144 / 186 / 234 / 290 / 350 at the Peak of realms 0-7, starting from 30). Each of the four layers (Early/Middle/Late/Peak) unlocks a quarter of that realm's extra room, and a single stat can hold at most a third of the pool. When the pool is full, training does nothing until you advance a layer (meditate) or break through. Every major breakthrough also multiplies all six stats by **x1.1** (compounding), fully heals you and gives 14 days of x1.5 training gains. Gear, Qi pools, Qi costs and potion potency follow a gentle tier curve (1, 2, 3.5, 5.5, 8, 12, 18, 27), so a realm gap means a fight-strength ratio of about 2x per realm early on, not hundreds. Older saves are upgraded automatically on load.
and minor layers. A hidden lifespan is rolled at birth; realms extend it, Qi Deviation and injuries shorten it. Hitting 100% Qi Deviation
or running out of life is **permadeath**: the save is wiped, the dead are written to `hall_of_the_fallen.json`, and the CLI exits.
The world is a seeded *skeleton* (Imperial court, 8 great sects with HQ cities, 5 provincial capitals, relations) created at the start of every
playthrough; everything else (towns, wilds, shopkeepers, residents) is generated the first time you arrive and then stored. Returning after
years triggers a one-step **catch-up** (people age and die, shops restock, grudges slowly fade). Every 10 days a minor, every 50 days a major
karma event is rolled by Python (-10 tribulation … +10 miracle); the narrator may only choose among *whitelisted* effects.

## Dice
The engine rolls every die but **hides the details by default**; ask for the `rolls` tool (or switch them on with `show_rolls`) to see them (🎲 lines): damage as a min–max range set by weapon, Might/Spirit and mastery (mastery raises the minimum; at 100% min = max), crit chance from Will, flee odds from Will, stealth (Haste+Will vs awareness), initiative (Haste), Destiny's fate save, breakthrough odds, karma severity and road encounters. The chatbot narrates them but never rolls.

## Long chats
Every turn re-reads the whole chat, so cost grows fast. After 30 `do` calls in a server session (then every 5), the result carries a one-line note telling the chatbot to suggest a fresh chat; `recap` restores everything from the save. Change with env `MURIM_HANDOFF=N` (0 = off).

## Beasts, crafting, durability
- **Beasts** (wolf, boar, wildcat, serpent, bear, tiger, spirit fox, thunder hawk) live in the wilds by terrain and also ambush you on roads. They never talk, never flee, and killing one is no crime. Each yields parts (hide, fang, bone, gall, and a rare core from spirit beasts) harvested automatically.
- **Craftsmen:** `show <id>` makes a blacksmith or alchemist quote what a part, herb or worn weapon/armor can become, with the stat range, price and days. `craft <id> [n]` does it. Quality is a range set by the craftsman's tier (town size + realm) versus the material's tier, and your Destiny (luck) shifts the roll. Smiths turn hide into armor and bone/fang into weapons; alchemists turn gall, cores and herbs into pills.
- **Durability:** weapons and armor wear with use (crits wear more, a qi coat spares the blade, defending spares armor) and are **destroyed at 0**. `repair <id>` at a smith restores durability but permanently cuts the item's power or poise by 5-8% (common) up to 16-20% (legendary) each time.
- **Rot:** herbs rot in about 20 days (rarer = longer) and gall in about 90; pills lose potency over about 180 days unless sealed with `store <pill>` in a jade vial (sold by herbalists and alchemists); `take <pill>` removes it again.
- **Armour has a job:** five kinds, each with a trade-off (traits weaken as the armour wears). Padded Vest: half the time you keep your footing after a failed duck, and it is light. Leather Jerkin: cuts bleed and poison chances by 30%, 25% more durable. Scale Coat: enemy crit chance -35%, Haste -4%. Iron Mail: highest poise and the heaviest, Haste -8%, stealth skill -25% (theft and ambush). Silk Guard Robe: +8% duck chance, arts cost 10% less qi, but low poise and 20% less durable. Armour crafted from hide takes its kind from the tier (Jerkin, Vest, Coat, Mail). Shop lines and cards show it (`poise+3.3, fewer enemy crits, ...`). Enemy armour is still just a number.
- **Each weapon type is driven by its own stats:** a blow's strength is `2 × (the weapon's stat mix) + weapon power`, not always Might. Mace: all Might. Blade: Might 75%, Fortitude 25%. Sword: Might 60%, Poise 40%. Fists: Might 60%, Fortitude 40%. Dagger: Haste 60%, Might 40%. At equal stats every weapon hits the same, so a fast build is rewarded for a dagger and a tough one for a blade or fists; the mixes follow what `practice` trains. The same rule applies to enemies and to weapon arts (which add art power on top). Item cards say it (`damage from Haste 60%, Might 40%`).
- **Weapons have a named kind:** a Jian, Stiletto or Fang Knife is no longer just a dagger or sword with a different name. Each of the 15 named weapons has one or two traits: *pierce* (a share of the target's poise ignored: Stiletto 30%, Straight Sword 10%), *crit* (Jian +6%, Stiletto +5%, Dagger +4%, Wrapped Gauntlets +4%), a *status on plain blows* (Fang Knife poison 25%, Crescent Blade bleed 30%, Bone Claws, Spiked Club bleed 20%, Saber 15%, Longsword 10%, Iron Mace stun 15%, Iron Knuckles and Broadblade stun 10%), and *ignores a guard* (War Flail: a defending target gets no halving). Each has its own weight too. Traits scale with condition. Weapon *arts* already took a status from the weapon's category; this is for ordinary blows.
- **Wield capacity and dual wielding:** every weapon has a weight; you can wield about 0.8 x Might comfortably, a bit over costs Haste and damage (clumsy), far over cannot be equipped. `equip <id> off` puts a one-handed weapon in the off-hand (needs a main weapon, Haste 7, Poise 6). Heavy weapons (Broadblade, Iron Mace, Spiked Club, War Flail) are two-handed: they take both hands and sheathe the off-hand. On a plain attack the off-hand weapon follows with a lighter blow (40% of a normal one, rising to 70% as Dual mastery grows); both weapons wear and train. The off-hand weighs 1.3x at first, falling to 1.0x with Dual mastery. `unequip offhand` clears it. Techniques and defending do not trigger the off-hand.
- **Guard, parry and shields:** weapons and shields have a guard value (Broadblade .80, Parrying Dagger .65, Jian .50, Saber/Longsword/Straight Sword .30, Crescent Blade and Gauntlets .20, Buckler .35, Round Shield .60, Tower Shield .85; daggers, maces and flails none). `defend` cuts a blow by 50% plus a quarter of your guard (no guard = the old halving). While defending you can **parry** a physical blow: the chance grows with guard, mastery of that weapon or shields, and Poise against their strength, capped at 70%; a parry cancels the blow, wears the guard and answers with a riposte at half strength. `g` is a guarded strike: 70% of a normal blow with half the protection and half the parry chance (needs a guard of at least .15). Shields add poise, a heavy one costs a little Haste, and a War Flail swings round any guard. Parrying Daggers (a third of plain dagger rolls) hit weaker but guard well.
- **Chain strikes (every weapon, by Haste and Destiny, not Might):** a plain attack can chain into extra strikes. The chance is your share of the two Haste scores plus a luck nudge from your Destiny against theirs: about 18% at equal Haste, 38% at double, capped at 75%. Each weapon kind chains its own way (extra links / damage per link / how likely each further link is): Dagger 4 / 80% / 75%, Fists 3 / 70% / 70%, Sword 2 / 70% / 60%, Blade 2 / 60% / 55%, Mace 1 / 60% / 50%. Each strike rolls its own crits and statuses, wears the weapon and trains its mastery. Techniques and `defend` do not chain, and enemies do not chain yet. A frail, fast build (or a rogue with little Might) still hits often.
- **Slip:** a fast, lucky fighter can simply not be where a physical blow lands: your Haste against theirs plus Destiny, about 5% at equal Haste and capped at 25%. A slipped blow does nothing (no counter, no stun); arts, off-balance counters and a stunned you are never slipped, and heavy armour's Haste penalty lowers it. The `dodge` duck stays the risky action for counters.
- **Your house:** the house you wake in is yours: `rest` or `sleep` there is free and restores you fully each day (better than an inn, and it settles Qi deviation a little faster), and it has a free chest for keeping things (`vault` in your starting village; no rent, but goods still spoil). It can be robbed, very rarely: the chance is rolled on private dice when you next look in, from days away and your wealth (chest goods plus purse), about 0.2% a year for a poor household, rising with wealth and capped at 0.2% a day. A robbery takes some of what is in the chest, never your pack.
- **Daggers are the quiet weapon:** a dagger in either hand raises your stealth score by 10% (ambush and theft) and makes the ambush opening strike hit 1.5x as hard (still never a kill outright).
- **Worn gear underperforms:** below 25% durability a weapon or armor works at 100% down to 60% at 0%.
- **Enemy gear is real:** every person carries an actual weapon (and sometimes armor) that sets how hard they hit and how tough they are; `assess` shows it. Killing them drops what they carried, battle-worn (about 40-90% durability): 60% weapon / 40% armor for ordinary foes, always both for elders and leaders, who also carry better rarities.

## Combat moves
`a` attack, `t` technique, `d` defend (halves damage; a shield, Parrying Dagger or broad blade guards better and can **parry**), `g` guarded strike (a 70% blow from behind your guard, half the protection), `f` flee (chance from Will and Haste, you against them, 10-90%; a heavy load slows you). Add words: **`infuse`** coats your weapon in qi (+Spirit to base damage, 3 rounds, qi paid once) and **`dodge`** ducks the enemy's attack (evasion = Haste×0.6 + Will×0.4, plus Destiny as luck, for both sides). Duck succeeds: their blow misses and your slash is a guaranteed crit (x1.6). Duck fails: they land a guaranteed crit and you are stunned (no slash). Example: `a infuse dodge` = "coat my sword, duck, slash upward". `assess <npc>` shows your duck odds.

## Layout
| file | role |
|---|---|
| `data.py` | realms, stats, constitutions, fighting styles, NPC types, tiered buildings, name pools |
| `rules.py` | pure formulas (damage floor, mastery curve, encumbrance, lifespan…) |
| `sheets.py` | sheet schemas + validation; the *only* fields an AI may write are free text (name/description) |
| `gen.py` | offline generators for npcs, items, locations, sects, shops |
| `library.py` + `catalog.json` | the fixed art library, loot offers, dark rites, element items (built by `tools/build_catalog.py`) |
| `core.py` / `combat.py` / `actions.py` / `social.py` | engine (time, events, death) · fights & crimes · cultivation & travel · talk, shops, quests |
| `narrator.py` | plain template text; in chatbot play the chatbot re-voices the facts |
| `mcp_server.py` | **the game's front end**: just 3 MCP tools (`new_game`, `do`, `recap`) so the chatbot's token cost stays tiny |
| `commands.py` | the one command parser (`do "train might 20"`) shared by the chatbot tool and the local harness |
| `cli.py` | tiny local harness for testing without a chatbot (not the intended way to play) |

## Use with a chatbot (MCP)
Add to your MCP client config (e.g. Claude Desktop):
```json
{ "mcpServers": { "murim": { "command": "python", "args": ["-m", "murim.mcp_server"], "cwd": "/path/to/murim_game" } } }
```
Then tell the chatbot: "Start a new murim game." Token cost: ~500 tokens of tool definitions per message (3 tools + a one-screen command list), and every result is a few lines (status ≈65 tokens, look ≈60, a 400-day wait ≈130). The server's instructions forbid the chatbot from inventing state; every outcome comes back from `do`. After a pause or lost context it calls `recap`.

## Honest status (v0.1)
Works and is tested: everything above incl. 12+ random-bot playthroughs, permadeath, crime/blacklist, lazy generation, MCP tools via the real server object.
**Not built yet / known gaps**
- Enemies do not wind up or telegraph arts (only the player does). Sect politics stay modest: yearly relation changes, war/rival skirmish missions and promotion trials, but no sect-vs-sect campaigns.
- NPCs outside the town you are in are not individually simulated; people you know (memories, affinity, notables) catch up when you return, and sect leaders get a yearly tick.
- Built for chatbot play only (no API narrator, no browser). It has been tested through the MCP server object, **not yet inside a real chatbot app**.
- Storage is a JSON file (atomic write, one `.bak` backup), not SQLite.
- Balance is a first pass: a fresh character dies ~10% of the time vs a weak bandit if they flee sensibly, far more if they flail. Tune in `gen.py`/`rules.py`.


## v0.5: people, bands, arts, legacy

**Population.** Residents draw their realm from per-tier odds (hamlet 97/3 up to sect seat 40/32/20/6.5/1.4 for realm 0..4); guards sit one notch higher. Hidden masters live under an ordinary cover role (1-4% per settlement, 6% in caves and ruined temples); an Insight/Spirit notice roll hints at them, `assess` cannot read them until you are within one realm, and they teach only once noticed. Beast realm follows wild danger; rare beast kings never respawn and always drop a manual. Visitors (caravans with a shop, swordsmen, sect envoys, wandering masters, bounty hunters) stay 3-10 days, at most 2 at once.

**Bands and raids.** Gangs and bandit camps are groups with synergy (same sect, same style, formation art, leader aura, support, home ground; capped x3). Synergy multiplies enemy damage and, halved, their effective HP. `raid [npc]` estimates your HP loss cutting the band down leader-first: <=8% crush, <=25% rout, <=60% grind (leaders and near-realm fighters duel you for real, the rest are swept aside), above that it refuses. A stealth ambush breaks the formation. "Clear the camp" quests exist.

**Affinity and constitutions.** 1 element 70%, 2 25%, 3 4%, 4 1%. Affine arts: damage x1.25, qi x0.85, learned faster; other elements x0.8, x1.15, slower. Ordinary constitutions grant their element as an affinity. Seven special constitutions (righteous and demonic) keep their own bonuses on top (cap x2.5).

**Legacy.** Two hidden counters (virtue, sin) are written to `legacy.json` when a character dies (new = 0.6 old + 0.4 life) and shift the next life's special-constitution odds: about 2% neutral, up to 5%. They never appear in any output. `new_game` ignores seeds unless `MURIM_DEBUG` and `MURIM_SEED` are set.

**Arts.** Techniques are sheets (strike, weapon, movement, body, support). Slots = 3 + realm. Sources: manuals (bosses, elders, beast kings, ruins, rare shops), teachers (`teach <npc> [n]`, gated by attitude and sect), fusion (`fuse a b`). Forbidden arts hit x1.35 and cost deviation per use. Effects: stun, bleed, poison, heal, qi.

**Exposure.** A special constitution has a hidden exposure meter (pulse readings, public fights, breakthroughs in town, joining a sect, spreading rumours). Demonic and unorthodox sects always hunt it; orthodox ones only if their leader is greedy, or for a demonic body; righteous orthodox sects shelter their members. Hunters arrive as groups scaled to exposure. Breath-sealing pills (alchemist, black market) hide you; from realm 5 the body hides itself.


## Story layer (v0.6)

The engine now hands the chatbot story beats, not just facts. Narration is the chatbot's job; every name, number and fact stays the engine's.

- **Opening scene:** `new_game` returns an `[OPENING SCENE]` block (body stats, constitution, pack, village, inn gossip) for the chatbot to dramatise.
- **Roads have length:** `travel` takes days by distance. Each day has a 50% chance of an event, at most 4 per trip, so a long road can be empty or busy. Quiet stretches report as "Days a-b: quiet road". Events: ambush (bandits or a beast), gossip, find, caravan, traveller, shrine, storm.
- **Journeys pause on fights:** after an ambush the trip waits; win or flee, then `continue`.
- **Inn talk:** arriving at a place with an inn or tavern may add an `[overheard]` line (12-day cooldown per place): news, colour, a nearby bandit camp, or a treasure lead.
- **Leads:** a lead names a real site (bamboo forest, cave, gorge...) with a guardian beast and a hoard. `leads` lists them; `rumor` and village talk can also give one. Killing the guardian pays the hoard.
- **Narration rules:** the MCP instructions tell the chatbot to render tagged lines and `Day N:` events in order, in 2-5 vivid sentences, keeping all facts exact.


## Playing without MCP (chatbots that can run shell commands)

If the chatbot has a code sandbox with GitHub access, it can clone the repo and play through one-shot commands:

    pip install rich
    python -m murim.play rules              # narrator instructions + commands (read once)
    python -m murim.play new "Han Seol"
    python -m murim.play do "look"          # one command per player action
    python -m murim.play recap

State persists in `~/.murim/save.json` (override with `MURIM_HOME`), so each call continues the same life as long as the sandbox keeps its files. No `mcp` package needed for this mode.


## Item lore (v0.7)

A character does not magically know what a pill or herb does.

- **Unidentified items** show only an appearance, e.g. "an unidentified jade-green pill (smoky)". Each kind of thing has one look per world.
- **`identify <id>`** (1 day): rolls the hidden Insight stat (+0.3 Spirit, +0.5 per kind already known) against the item's difficulty (6 + tier×2.2 + rarity 0/3/6/10). Outcomes: nothing; a **hint**; the **general use**; or, with a big margin, a **hidden use** if it has one. A failed study can't be retried on the same kind for 10 days.
- **Sure ways:** `appraise <id>` at an alchemist, herbalist or healer (paid), or using the item (you feel what it does, and a hidden effect, such as a toxin, shows itself). Buying does not identify anything.
- Knowledge is permanent and per kind. You start knowing mending pills.
- Unknown herbs/pills can't be taken to a craftsman (`show`/`craft`) until identified. Some herbs secretly make pills 15% stronger; some pills have a secret extra (calming, vigor, marrow) or a toxin.
- `rolls on` shows the identify roll.

## Shopkeepers (v0.8)

- Shop listings show what you can see: the look of unidentified pills and herbs (not their names), plus a short description for things you know, manuals and vials.
- `ask <shopkeeper> about <item_id> [bribe]` makes the seller pitch the item. He may:
  - **refuse** if he dislikes you (attitude Wary or worse; a bribe can change that) or if you can't afford the item;
  - **tell the truth**, sometimes adding the item's secret;
  - **lie**: he sells it as something else. Greedy, less righteous sellers lie more (about 5% base, up to 40%). A seller's story for a given item is fixed, so asking again never rerolls it.
- Everything comes tagged `[seller's word]`, so the chatbot can't tell a lie from the truth. Your Insight (+Spirit) is rolled against his guile and may add "something in his patter rings false" (a good eye catches lies; an honest man is doubted about 8% of the time).
- You remember what you were told ("X said it was ...") until you learn the truth. Then the seller is judged: a lie costs −15 affinity with him, honesty +2.

## Item cards, voice and field-test fixes (v0.9)

- `inspect <id>` (or an item on a shop shelf) now prints the item's **card**: kind, tier, rarity, what it does *to you at your realm* (e.g. "restores about 24 health"), needs, condition or freshness with days left, who can work it and what it becomes (with ranges for a tier-T smith and a tier-T+3 smith), worth and weight. Unidentified pills and herbs show only their look, a hint and anything a seller claimed.
- **Narrator voice:** the instructions now forbid talk of the engine, game, commands or item ids; failures must get in-world reasons; no arithmetic or estimated dates/money (call `status`/`inv`). `talk` describes NPCs in words ("upright, avaricious"), not trait numbers. An unknown action replies "No such action ... nothing happened" instead of "Unknown command".
- **Fixes from the field test:** herbalists can brew herbs (they could not before); a quote no longer blames the blacksmith for a herb; `ask Lee Horyeo rumor` handles full names; `inv` shows the purse.

## Haggling and swindlers (v1.0)

- Every item has a fair **price range**, wider for rarer things (common ±10%, uncommon ±15%, rare ±25%, legendary ±40%): a *retail* range for buying from a shop, and a *wholesale* range (40% of it) for selling to one. An identified item's card shows both; unidentified things can't be valued.
- An honest shopkeeper asks and bids inside the range, leaning by his greed and how he feels about you. A **swindler** (fixed per person; greedy, less righteous ones more often) asks 12-52% above the top of the range and bids 15-55% below the bottom. Only swindlers lie about what goods do.
- `haggle <id> <copper>` bargains over the item on his shelf (you buy one if he agrees) or one in your pack (you sell it). Each seller has a hidden limit (the lowest he'll sell for, the highest he'll pay); your Insight, Spirit and standing, plus a d6, are rolled against his resolve (6 + greed/10 + 2.5×realm, +3 for a cheat) and move that limit by 3% of the range per point. Honest limits sit near the edge of the range; a swindler's sit in the middle of it, so a sharp haggler pulls him inside the range but never to the bottom.
- Patience: 3 offers a day per item (an insulting offer costs 2 and a little goodwill). He says what he'd take instead. `buy` and `sell` use the current quote; the shop list shows the current ask.

## The forge: the chatbot as dungeon master (v1.0)

- The engine rolls everything with a number. The chatbot may write the *words*: names and descriptions of places, people and notable items.
- At new things (arriving somewhere, talking to someone, finding a rare/legendary item or any manual) the engine adds an optional line, at most 3 per reply and once per card: `[forge, optional, once each: loc_0004 (village: name, description) · npc_0012 (herbalist: name, blurb)]`. The chatbot answers with `forge <id> {"name": "...", "description": "..."}`.
- Checks: letters/spaces/hyphens/apostrophes only in names (2-40, unique); one short line of text with no digits, `+` or `%`; only the listed fields. Gear, manuals and vials can be renamed; pills and herbs keep one name per kind, so they can only be described. Renaming a person or place updates quest texts, rumours and memories.
- Once written a card is fixed for good. Skipped cards keep their generated names.

**Opening scene order (v1.0.1):** the character wakes, memories of this body flood their mind (a `[memories]` line: years in the village, the innkeeper's face, what a mending pill is for), then the engine lists the body, pack, village, nearby folk, overheard talk and the great powers.


## Stealing and crime (v1.1)
Commands: `steal <person>` (pickpocket), `steal <item_id>` (an item on a shop or caravan shelf), `burgle <building>` (a night job: shops, the inn, the shrine, the magistrate's office, sect halls). The engine alone decides the outcome; the chatbot only narrates.

- **The contest:** your Haste + Will×0.5 + Insight×0.2 against the sharpest eyes that could see you (the victim, caravan guards, sometimes a street guard, two bystanders), times the lock (rarer, heavier goods are harder), a small crowd factor, and the district's heat. At night only the sleeping owner (×0.4) and patrolling guards count. Result: clean (ratio ≥ 1.2), narrow (≥ 0.95, a watcher gets suspicious), caught (≥ 0.75), or caught badly (the watch is called).
- **Caught:** someone has hold of your wrist and nothing else can happen until you choose `return` (give it back and pay a fine), `bribe <copper>` (odds depend on their greed and righteousness; guards cost double and the coin is lost if it fails), `run` (Haste/Will contest; failing lands you in the watch's hands: goods taken, fine, a beating, a bounty) or `fight` (a crime, and a real combat).
- **Found later:** a clean theft is discovered 0–4 days on. The victim may point at you (more likely if someone saw you, or after a shelf theft); if you are in town you are stopped on the spot, otherwise a bounty waits. Bounties draw bounty hunters through the existing visitor system.
- **Heat:** each district remembers a thief (fades 0.5/day). Honest people think less of you there, `look` hints in words ("wary eyes follow you", "the watch has been told"), and at high heat the watch stops you. Cheats, demonic folk and beasts don't care. Heat is never shown as a number.
- **Karma and factions:** theft adds hidden sin (poor victims and shrines weigh more, outlaws and cheats far less; handing the goods back forgives half). Stealing from sect members costs sect and faction standing.
- **Fencing:** stolen goods are marked (`inspect` says so). Honest shopkeepers pay about 60% and refuse goods taken in their own district within 60 days (goodwill drops, heat rises). Cheats and demonic or low-righteousness traders pay about 75% and don't ask.
- **Being robbed:** in settlements a persistent greedy, unrighteous resident may try to lift your purse. If you notice, you catch the hand and may recover some coins; the thief is marked `[known thief]` and remembers.
- **Not built:** looting corpses needs no command (kills already drop their spoils), and sleeping victims are covered by burgling the inn.


## Random starting stats and announced luck (v1.2)
- **Starting body:** the six stats are rolled at the start of every life: a total of 28–33 points (before a special constitution's bonus) spread at random, each stat between 3 and 9. The same seed always gives the same body, and rolling it does not change the seed's world. Bodies range from frail (HP in the 30s) to sturdy (HP near 100); the layer-0 stat pool still leaves room to train.
- **Luck and misfortune timers:** a small roll every `MINOR_EVENT_DAYS` = 10 days and a big one every `MAJOR_EVENT_DAYS` = 50 days (both in `data.py`). Half of the small rolls are quiet days.
- **Nothing changes off-screen:** every karma effect that changes your pack, purse or body is printed with its source (e.g. "picked up an unidentified … growing by the roadside (it is in your pack)", "lost … somewhere along the road", "lost 15c through a hole in your purse"). Earlier, mild events could add or remove things silently, which made herbs appear unexplained. The narrator is told never to mention an item or event the engine did not print.


## Tiered arts, afflictions and training profiles (v1.3)
- **Damage follows the art's own tier.** Strike arts: `(Σ scale×stat × 2.5 + tech_power(tier) × power) × element`; weapon arts add half the tier's power on top of Might and the weapon. A tier-1 art no longer hits like a tier-5 one just because you grew. Qi cost follows the art's tier too.
- **One realm above you is allowed, at half power.** You can learn an art whose tier is one realm past yours; it deals ×0.5 and costs ×1.5 qi until you reach that realm. Two realms above is refused.
- **Technique sheet** (`techniques <id>` shows it): `scales` (which stats feed the damage: Fire spirit+might, Ice spirit+will, Lightning spirit+haste, Water spirit+poise, Void spirit+will, neutral spirit+might, weapon arts Might), `cooldown` (rare +1, legendary +2, tier 5 and up +1, in rounds), `effects` (up to two `{status, chance}` at 40–65%). Elemental strikes carry their element's status; weapon arts by weapon (dagger poison/bleed, sword bleed, blade bleed/stun, mace and fists stun); forbidden arts add sap or poison; rare and legendary arts may carry a second effect. Old saves are upgraded on load without dice.
- **Eight afflictions:** burn, poison, bleed (damage each round), freeze (slows Haste, so initiative and ducking suffer), stun (lose the next action), shock (qi coat cancelled, arts cost ×1.5), soak (Lightning and Ice hit harder), sap (drains qi, your damage ×0.9 or less). Each carries a tier; the same status at different tiers stacks (at most three tiers, the weakest dropped), the same tier refreshes, and control (stun, freeze) never stacks: the highest tier holds. Damage and duration grow with tier.
- **Resisting:** chance = base × power/(power + resist×0.35), where power is the art's tier curve and resist is the target's Spirit (burn, shock), Fortitude (poison, bleed, soak) or Will (freeze, stun, sap). Every instance rolls on its own.
- **Both directions:** enemies inflict them on you: their element on a technique, their style's habit on a plain blow (venom hand and venom fang poison, pounce and berserker bleed, brute and iron body stun). The fight status line shows both sides' afflictions.
- **In the open world** only damage over time lingers after a fight. A day ticks two rounds. It can wear you down but never below 1 HP. A toxic pill now poisons you instead of costing HP at once. Cures: a healer's `heal`, an Antidote Pill (new, clears afflictions up to its own tier), a support art in a fight, or `channel [art id]` between fights (a support art heals or steadies qi, clears afflictions up to its tier, twice a day).
- **Training profiles:** `practice` builds mastery as before and also gives 40% of a normal training day's xp, split by what you drill: Fists (Might, Fortitude, Poise, Haste), Sword (Poise, Might, Haste, Fortitude), Blade (Might, Fortitude, Poise, Will), Dagger (Haste, Poise, Will), Mace (Might, Fortitude, Poise), qingong (Haste, Poise, Will, Fortitude), body arts (Fortitude, Might, Will, Poise), strike arts (Spirit, Will, Might, Poise), support arts (Spirit, Will, Fortitude), a bare element (Spirit, Will). `practice qingong|body|strike|support` picks the first art of that kind you know. Stats at their stage limit are skipped (and the reply says so); mastery still rises.
- **Utility arts:** slotted movement arts quicken travel and add to stealth and theft; slotted body arts cut the deviation of hard training by up to 25%.
- **Not built:** wind-ups, sweep (multi-target) arts and stat requirements per art.

## Requirements, wind-ups, sweeps, bank, vault, sects, away news (v1.4)
- **Art requirements (soft):** every art asks for a main stat (Haste for movement arts, Fortitude for body, Spirit for support, else its top scaling stat). Below it you still use the art, at `stat/need` power (never under 25%). `arts` shows the requirement.
- **Wind-ups:** strong strike and weapon arts can need 1-2 rounds of gathering qi. Qi is paid once; the art then lands by itself with +70% per round waited. Fleeing or using an item scatters it; a stun, a crit on you or a blow of 25% of max HP breaks it; the enemy may still dodge the release. Enemies do not wind up.
- **Sweep arts:** some strike/weapon arts hit a whole band at full force; against a lone target they do 65% damage. They cost 1.4x qi and one more round of cooldown, and their afflictions are applied to every member hit and carried to whoever steps forward next.
- **Bank** (`bank deposit|withdraw|balance`): per-branch accounts, 2% deposit fee, safe from cutpurses and seizure; withdrawals are refused while you are hunted (bounty in a city, or heavy heat).
- **Vault** (`vault store|fetch|list`): a bank strongroom charges rent (goods still rot); a sect vault at your own headquarters is free for members. Unpaid goods are sold at half their value; equipped or packaged items are refused.
- **Sect depth** (`sect status|missions|exchange [n]|trial`): ranks outer, inner, core and elder with contribution points; the hall posts missions (coin x0.6 plus points), trades points for goods at a rank discount, pays a monthly stipend from inner rank, and promotes through a non-lethal trial duel (30-day cooldown). War or rivalry between sects brings skirmish missions against raiders, who are not a crime to kill. Relation changes reach your sect as news.
- **Away news:** when you return after 20+ days, people you know (memories, affinity, notables) may have aged, died of old age or advanced in cultivation. It is seeded per person and day, so the same absence always plays out the same way, and it prints up to three `[while you were away]` lines.
- **Saves:** written atomically, with the previous save kept as `save.bak`; a damaged save loads the backup.
- Not changed: balance (no tuning pass), and nothing here has been played in a real chatbot yet.

## Demo scenario and art-aware estimates (v1.4.1)
- `python -m murim.play demo ["Name"] [hard]` starts a ready-made test character: Nine Suns Yang Body (fire special constitution), Fire affinity, Spirit Awakening realm, Spirit and Haste heavy, a tier-4 fire strike art (1-round wind-up, burn), a movement art and a support art. Three disciples of a demonic sect (the Moonshadow Order in the default world) are hunting this body and stand nearby, hostile, one realm below you (`hard`: the same realm as you, which a glass-cannon build usually loses). Fixed seed, so the world is the same every time.
- `assess`, the threat read-out and the raid estimate now count your best slotted attack art (with its wind-up and cooldown; a foe whose blows are a quarter of your max HP or more keeps breaking the charge), not only your sword, so a Spirit build is no longer called "hopeless" against foes its art kills in one cast. The estimate uses a private dice, so it never changes the game's own rolls.
- A refused art ("still cooling down") now says to use another action; a refusal passes no time.

## Opposed elements and special bodies for NPCs (v1.5)
- **Opposed elements:** an art whose element is opposed to one of your own (Fire/Ice, Lightning/Water) does x0.6 damage and costs x1.3 qi, instead of the plain non-affine x0.8 and x1.15. An element you have an affinity for always wins over this. `arts` marks such arts "OPPOSED to your body".
- **NPC special bodies:** the same seven special constitutions the player can be born with. Chance per person: 20% for prominent figures (notable people, elders, hidden masters), 30% for sect leaders, 0.1% for everyone else, peasants included (beasts never). Righteous bodies favour orthodox lands and demonic ones demonic sects. The roll uses a private dice stream, so existing seeded worlds are unchanged except for who has a body.
- **What it gives them:** the body's stat bonuses, its element (an elemental body sets their element), its lifespan shift, and the same art bonus the player would get (x1.5 on its own element, times its tech bonus, capped). No extra boost beyond the body.
- **Sensing:** `assess` rolls Insight once per person (harder for higher realms). A good reading adds a hint such as "a steady, sun-like warmth" or "a hollow hunger"; it never names the body. A failed reading is remembered too.
- Ordinary NPCs keep a single element at x1.0 (giving every enemy an affinity would raise all enemy damage by a quarter).


## v2.0: twelve elements, species, pill doses, the art library
- **Elements (12).** Qi (no element, ×0.85 damage, no side effects), Fire (×1.25, burn, little healing), Water (×0.8, soak, best healing), Wood (×0.8, bind, ward and regeneration), Earth (×0.95, crush), Ice (×1.15, single target, freeze, extra crit), Lightning (×1.1, shock), Void (sap), Blood and Venom (acquired only, see below), and compounds Metal (Earth+Fire, pierces Poise), Bone (Earth+Blood, fracture) and Dark (Void+Blood, dread, a huge opening blow). A compound is yours when you hold both parents. Opposed pairs: Fire/Ice, Lightning/Water, Wood/Blood, Earth/Void.
- **Blood:** pay HP for damage (never lethal), frenzy as HP falls, extra against lower realms, lifesteal, a little deviation and hidden sin on every cast.
- **Pill doses:** a dose lands in a range by rarity (common 60–100% … legendary 75–85%, about 80% at the same tier), lifted by Spirit/Will and by your body (cap ×1.5). The card shows the range; "(a weak dose)" / "(a strong dose)" mark the extremes. Lifespan, cure and conceal pills are not dosed.
- **Special bodies: 20 now** (14 more, including 6 neutral ones for unorthodox, wandering and alchemical lines), with rarity inside the specials (legendary ones are rarer), and perks beyond stats: extra art slots, Destiny, Insight, resistances, pill absorption.
- **Species** (random at creation, visible): Human 90%, Beastkin 5%, Spirit-kin 3%, Half-blood 1.9%, Dragon-line 0.1%. Each shifts stats, lifespan, cultivation speed and element lean, and warms or cools some lands (an attitude shift, never a lockout). **Non-humans wake in a village of their own people** (about 80% of the villagers share their species), and about 5% of ordinary villages are kin villages.
- **The art library:** `murim/catalog.json` holds 366 fixed art cards (named arts, fixed numbers) built by `tools/build_catalog.py`. Treasure caches, shops (about half the manuals), bosses, beast kings, temples and caves draw from it. The narrator never invents an art; a found manual comes with a `[loot choice]` line and `pick <id>` swaps it once. `library [element|kind]` lists a few cards for the narrator's reference.
- **Rites: every Blood and Venom art, and every signature art of tier 3 or higher, has its own rite** (79 in all, each with its own name). Blood and Venom arts can be learned only this way; the others can also drop as manuals. A rite asks for 2–4 demands from a set suited to the element: people or beasts killed, blood drained from fresh corpses (`drain`), poisonings survived, herbs of a minimum grade, element cores, a weapon broken as sacrifice, silver burned, a share of your life poured out, a place (hidden cave, ruined temple, ancient spring), or foes of a higher realm killed. **The higher the tier, the more it asks, the longer it takes and the likelier it fails** (about 15% at tier 3, up to 45% at tier 8, softened by Insight and Destiny). A failed rite loses everything gathered and hurts you. A success gives a pearl, gall or scroll; using it teaches the art (Blood and Venom ones also bind that element). Blood rites add heavy hidden sin and a bounty. `ritual` lists the rites you know and your progress; `ritual <art id>` attempts one. You learn rites from scraps in tombs, vaults and masters' hoards, or from dark masters.
- **Acquired elements:** spirit flames, ancient spring water, heartwoods, beast cores, a Yin-Yang Lotus. Each can fail (hurts and adds deviation) and is refused if opposed to an element you hold (unless bridged).
- **Element capacity:** each body can hold a fixed number of elements, rolled at birth: 2 about 68% of the time, then 3 (18%), 4 (8%), 5 (3.5%), 6 (1.5%), 7 (0.7%), 8 (0.3%). Only the Myriad Dao Body (a legendary special body) holds all nine, and it also holds opposed elements without a bridge, at the cost of slower cultivation. The status line shows your capacity; older saves keep what they already hold, at least two.
- **NPCs follow the same limits.** Every person with a qi element has a capacity rolled the same way, may not hold opposed elements (unless a Myriad body), and unlocks compounds from their parents. They simply hold more than one far less often: about 7% of ordinary people, about 40% of notable people, elders, hidden masters and leaders. A multi-element fighter uses any of their elements from blow to blow; `assess` says what their qi runs.
- **Special bodies resist for enemies too** (a poison body shrugs off poison in a fight).
- **Dark rites can be taught.** About a third of demonic and unorthodox elders and hidden masters know the rite of one art. `rites <name>`: a stranger gets nothing, an acquaintance (attitude 25+) gets a rumour of its first demand, a friend (50+) teaches it for a price and a little sin.
- **Mastery:** Blood arts grow from blood spent, Venom arts from poisonings dealt.
- **Layout additions:** `library.py` (catalog, loot, rites, element items), `catalog.json`, `tools/build_catalog.py`.
- **Honest limits:** no balance pass; species social effects are light; none of it has been tried in a real chatbot yet.

## v2.1: pets
- **Taming:** in a fight, once a wild beast is at half health, `tame` (or `tame <food id>` to offer something proper) uses your round: Will and Spirit against its Will, with luck and the food helping. Not above your realm, not beast kings. Slots: 1 (realms 0-1), 2 (2-3), 3 (4+).
- **Grades:** bloodline purity (beast realm, layer, spirit blood) gives Mongrel, Common, Fine, Pure, Ancient or Primordial; higher grades hit harder, last longer and need food of a higher item tier.
- **Sacred and demonic:** sacred pets eat herbs and pills; demonic ones eat beast meat, bone, fang or gall. Beast kills now sometimes also give meat, which spoils in about six days.
- **Upkeep:** a meal lasts 7 days; hungry pets are 20% weaker, starving ones 45% weaker, and at 28 days they leave. `pets [#]`, `feed <#> <item>`, `release <#>`.
- **In fights:** every companion strikes each round; an enemy turns on one about a quarter of the time; at zero health a pet is downed and heals over days, and dies only to a critical from an enemy two realms stronger. Pets level with victories and bond with feeding.
- **Cravings (hidden):** some demonic pets, left hungry in a settlement, take a villager off-screen. You carry the sin, the heat and the villagers' goodwill. Nothing is shown in detail and the narrator is told never to reveal the craving beforehand.
- **Guard and evolution:** `stay <#>` leaves a pet on guard at your house (up to 2 beyond your travelling slots; `call <#>` fetches it back): each fed, standing guard cuts the home robbery chance. At levels 10 and 20 a pet evolves (+25% power each).
- **Beast handler and cubs:** places of tier 3+ may have one (`cubs`, `adopt <#>`). Cubs cost from 150 copper (grade 1) up by 2.6x per grade, need 30 fed days to grow up and cannot fight until then.
- **Roles:** `role <#> fighter|scout|mount`. Scouts (wolf, wildcat, serpent, spirit fox, thunder hawk) can turn away a road ambush; mounts (wolf, boar, bear, tiger, grade 2+) cut travel time. Both stay out of fights.
- **Pet arts:** grade-3+ fighters use their species' art every third round (stronger blow plus bleed, stun, poison, burn or shock).
- **Wild taming:** `tame <beast> [food id]` works on an unhurt beast too, at half the odds; a failure starts the fight.
- **Layout addition:** `pets.py`. Eggs (a few cubs come as eggs, cheaper, that hatch in about 10 days), `sellpet` (a fraction of the price by grade, level and bond), `instruct <pet> <art id>` (a bonded pet learns one art you know, at bond 20+), and a Taming mastery that grows with each tame and pet victory: it adds taming odds and pet power, and unlocks up to two more companion slots. Honest limit: no balance pass.

## v2.2: boxed windows
- Menus are now boxed windows in the style `╔═╗ ╠═ HEADING ═╣ ╚═╝`, with no right border so long text can never break the frame: **status** (realm and progress, HP, Qi and deviation bars, attributes, mastery bars, equipment, purse and load, plus sect, bounty, afflictions and pets when present), **inventory**, **shop**, **quest log**, **arts**, **pets**, **beast handler** and **map**.
- `rules.window(head, sections, width)` builds them; `rules.bar` draws the bars; `rules.wrap` wraps long details. The narrator is told to show a window exactly as returned, in a code block.
- The earlier borderless tables (`rules.table`) are kept for anything not yet converted (the job board and the bank).

## v2.3: pursuit, enemy chains, dual wielding and formation arts
- **Enemies chain and dual wield:** an enemy's plain attack can chain into extra strikes by its Haste and Destiny against yours (capped by its realm, each link weaker); about 45% of assassins, bandits, mercenaries and wandering swordsmen carry a second light weapon at 60% power. A ward soaks chain links.
- **Pursuit:** fleeing from a hunter, an assassin or anyone with a grudge starts a 4-day pursuit. Each day they may catch you (their Haste against yours, a Destiny nudge, less once you have moved on, much less while concealed). A guarded town ends it; so does their death. Beasts and ordinary bandits do not follow.
- **Formation arts (20 new library cards, ids art_366 to art_385):** a support art with a field kind that costs your turn and lasts 3 rounds. **Ward** turns aside a share of enemy damage (chains included), **focus** raises your strikes and your companions', **trap** hurts and afflicts every enemy that strikes you (the status follows the art's element, stun otherwise). They are not healing, so `channel` refuses them; a card shows as "Fire trap formation" and so on. Tier and rarity scale the field, and an art above your realm runs at half power.
- The job board, bank balance, sect status and missions are now boxed windows too.

## v3.0: the browser app (AI only where the story is)
- **What it is:** a page that plays the game with its own buttons and boxed windows. Menus, shops, fights and every number come from the engine, so they cost no AI. AI is used only at *story beats*: arriving somewhere, a conversation, a fight starting or ending, a big event, the opening and death. A beat is a short **scene packet** (the engine result, place and day, and the last two lines already told), a few hundred tokens however long the game has run.
- **Written once, kept for good:** what the AI writes is saved in the game (the story log, shown again on reload and fed back as "told just before"), and the cards the engine offers for naming (`forge`) are filled automatically and fixed for good, so the same thing is never paid for twice.
- **Three narration modes (Settings):** *No AI* (plain game text, free, offline); *Copy to a chatbot* (a button copies the scene, paste it into any chatbot, optionally paste its reply back to keep it); *My own API key* (automatic narration and forging, key kept in your browser and sent only to api.anthropic.com; a token counter shows what it costs).
- **Run it locally:** `python -m murim.app` opens it in your browser (one command, the save lives in `~/.murim-app`).
- **Run it with no install:** `python tools/build_web.py` writes `docs/` (the page plus the engine zipped). Publish `docs/` with GitHub Pages (Settings, Pages, Deploy from a branch, main, /docs) and the engine runs in the visitor's browser through Pyodide, saving to the browser's storage. Export and import a save from Settings.
- **Layout:** `murim/appcore.py` (beats, packets, kept narration, one `call(method, payload)` entry point), `murim/app.py` (local server), `murim/web/index.html` (the page), `tools/build_web.py`. The engine itself is untouched; the chatbot and MCP routes work as before.
- **Layout (v3.1):** on a wide screen the character sheet and quest log sit in a left panel, the pack in a right panel, the day counter is at the top and the map opens as a pop-up (button, `M`, or typing `map`). On a phone or narrow window the panels become slide-in drawers (Character, Pack) behind buttons under the header. The panels refresh after every action and never use the AI.
- **Honest limits:** free-typed actions need the commands (buttons help); there is no AI to understand loose sentences unless a later version adds a tiny parsing call; the chatbot-as-DM invents more freely than the engine's own name lists do; the Pyodide route needs internet once to load the engine from a CDN and was tested here against the same Pyodide build, not on the live CDN.

## v3.2: the combat window, road-ambush consequences, text art
- **Combat window (browser app):** when a fight starts the story area becomes a combat window (side panels stay visible; on a phone it fills the screen). It shows both fighters as text art with HP bars (the enemy as a bar with a word: unhurt, scratched, wounded, badly hurt, barely standing, plus the threat rating), afflictions with their turns left, your qi coat, a gathered charge and any ward or formation field, the band (leader starred, who you face), your companions, the opening banner, big buttons for Attack, Coat and strike, Duck, Defend, Strike from guard, Flee, Tame and Use item, every art you know with its qi cost, cooldown and wind-up (greyed with the reason when you cannot use it), and the last few rounds of the fight. Number keys work (1 to 5, 0 flee, 6 to 9 the first four usable arts, `i` use item). Rounds never go into the story log; the start and the end do, and the end shows a result card. The window redraws itself after a reload mid-fight.
- **Read-only:** `murim/combatview.py` builds the picture from the fight state; asking for it never changes the game (a test checks the whole state and the dice are untouched).
- **Ambushes have consequences both ways.** Your ambush (`ambush <name>`) is unchanged: a stealth check, then an opening strike (40% of their max HP, 60% with a dagger, never lethal) and a band thrown into disorder. Being ambushed (on the road, in the wilds, by a hired killer or bandits after you) now runs a spot check, your Will x1.5 + Haste x0.5 against their Haste + Will, each rolled 0.8 to 1.2: spot them and it is an even fight; miss and they strike first for 35% of your max HP (times a strength factor, never lethal), your armour wears, and their style's habit may afflict you. A scouting pet still averts road ambushes entirely. All the dice are private. The opening shows as a banner in the window.
- **Text art:** `murim/figures.py` draws you by what is in your hand (fists, sword, blade, dagger, mace), people by what they do (bandit, assassin, swordsman, disciple, elder, guard, commoner) and the eight beasts. Enemies are drawn facing you by mirroring.
- **Not yet:** a pre-fight screen with your stealth odds and the choice to strike from the shadows or face them; a band-by-band target chooser; auto-resolving weak fights.

**v3.2.1 fixes.** Dying now really ends the life: the backup save is wiped with the main save (the app used to reload the backup, so you came back at full HP at the start of the fight). The page shows a Fallen card (name, body, realm, age, cause, kills, the other lives in the Hall of the Fallen), then the narrator's epilogue if narration is on, then a new-life form. Beasts are redrawn facing you, and are no longer mirrored.

**Shaded figures.** The combat window figures are now pixel sprites drawn in block shades (▒ ▓ █, with ░ only for highlights), one pixel being two characters: you by weapon, people by role (flipped to face you), beasts facing you. They are composed from head, body and weapon parts in `murim/figures.py`.

## v3.3: the economy

Everything is priced in copper (100 copper = 1 silver, 100 silver = 1 gold) and the constants live at the end of `murim/data.py`.

- **Goods.** A plain tier-1 sword is 3 silver and plain armour 2 silver 50. Each tier costs 3.5 times the one below. Gear and manuals climb by rarity x1 / 3 / 9 / 30; herbs, pills and materials climb more gently, x1 / 2 / 4 / 8.
- **What rarity does.** Gear power is x1 / 1.4 / 2 / 3 by rarity. Uncommon gear has one small perk (keen, piercing or sturdy weapons; reinforced, lined or supple armour). Rare gear has a combat effect: a weapon that bleeds, burns, poisons, stuns, freezes or shocks, or armour that resists bleed and poison, guards against crits or saves qi. Legendary gear has that effect at 1.6x plus more (a weapon also crits and pierces more; armour carries two effects). The perk shows in the item's name, its stat line and its card. Shields get guard and durability perks.
- **Shelves.** A hamlet sells common and uncommon goods only, a village adds a few rare ones, and legendary goods only turn up from a town upward (the black market sells anything).
- **Income.** A day's labour is 50 copper in a hamlet. You start with 1 silver and a plain sword, so the first days are work: armour is about three days of it. Wins, corpse loot, stashes, bounties and stipends grow 3x per realm, as the gear you need does.
- **Bounties.** A kill pays most (15 silver at realm 0, a bandit camp 24 per three of the band), gathering pays little (70 copper a herb, 2s50 a pill, 2s50 a beast part), and a parcel pays 80 copper plus 8 per unit of distance, so a short walk to the next place is the cheapest work there is.
- **Living.** Inns, drinks, healers, libraries, appraisals and bribes cost 2.5x what they did; fines and bounties on your head 3x.
- Old saves keep their old prices; a new life uses the new ones.
- **Elemental legendary weapons.** Every legendary weapon carries one of the twelve elements and its status (fire burns, ice freezes, venom poisons and so on). The element only wakes for a body that holds it (or both parents of a compound, or a body that holds every element): an awake blade hits x1.2, better or worse by the foe's own element, and lays its status on plain blows 28% of the time. In anyone else's hands it is a fine blade with its crit and pierce perks, and if your body holds the element's opposite it resists you (x0.85 power). The item card says which of the three it is for you.
- **Tier-1 elemental arts are common.** Measured over 60 fresh worlds, none was within reach of the start before; now one is taught or on a shelf within 60 units of the start in about 87% of them. A teacher who holds an element always offers a basic tier-1 strike of it (fee 13 silver 50, one and a half plain uncommon swords; higher tiers and rarities climb like the goods do, see `TEACH_BASE`), and a village general trader keeps a few manuals: most are named library arts, a shelf never holds an art above its own tier, and elemental ones are 2.5x likelier than plain ones (a tier-1 manual costs about 6 silver). Constants: `SHELF_CATALOG_P`, `SHELF_ELEMENTAL_LEAN`, `TEACHER_BASIC_ART_P`.
- **The longevity pill is a treasure.** It is no longer one of the random pills on an ordinary shelf. It is never common (rare at least), costs 6 gold x2 for a rare or x8 for a legendary at tier 1 (24 or 48 gold) and 3.5x more per tier, and turns up in only about 1 in 10 treasure pavilions and 1 in 15 auction houses and black markets (mostly tier 1-2, so tens of gold, sometimes more), or rarely (4%) in a guarded cache. A dose adds two years times its potency (it was half a year). Constants: `LONGEVITY_BASE`, `LONGEVITY_SHELF_P`, `LONGEVITY_CACHE_P`, `LONGEVITY_DAYS`.

