# Murim text RPG: design decisions

The game is a Python rules engine that only an AI chatbot plays. The chatbot is narrator and DM; the engine owns every number, die and piece of state. This file records what was decided and why, so a new session (or a new person) does not have to rediscover it.

## Principles
- **The engine decides, the narrator describes.** Facts, numbers, items and arts come from the engine. The chatbot adds words. It may write names and descriptions into sheets, but never stats.
- **Hidden things stay hidden:** lifespan, legacy karma, exposure, theft heat, NPC special bodies unless sensed. Dice are hidden unless `rolls on`.
- **Cheap per message:** three MCP tools, a one-screen command list, results of a few lines.
- **Lazy world:** the great powers exist at the start; everything else is generated when the player arrives, then stored.
- **Private dice:** anything added later uses private random streams, so seeded worlds do not change.
- **Chatbot only:** no API narrator, no browser front end.

## Characters
- Stats (Might, Fortitude, Poise, Haste, Spirit, Will) start random and bounded; each realm has a fixed stat pool, spread by training; a small bonus at each major realm.
- Hidden lifespan; aging; permadeath. Legacy karma (virtue, sin) shifts the next life's odds of a special body.
- **Special constitutions:** 20. About 2–5% for the player. NPCs: 20% prominent figures, 30% sect leaders, 0.1% everyone else, with the same bonuses. Righteous, demonic and neutral lines; rarity inside the specials (common, rare, legendary). Perks: elements, extra art slots, Destiny, Insight, resistances, pill absorption. Special bodies are hunted by greedy orthodox and unorthodox powers and by demonic ones, depending on reputation.
- **Species:** Human, Beastkin, Spirit-kin, Half-blood, Dragon-line. Visible. Stat tilt, lifespan multiplier, cultivation speed, element lean, light social effects. Non-humans start in a village of their own kind.

## Elements
Twelve. Qi (plain), Fire, Water, Wood, Earth, Ice, Lightning, Void (natural); Blood and Venom (acquired only); Metal, Bone, Dark (compounds of two parents, usable once you hold both).
- Natural elements can be rolled at birth (1–4 affinities, more is rarer). Blood and Venom cannot.
- Matching your own element: stronger; non-affine: weaker; opposed pairs (Fire/Ice, Lightning/Water, Wood/Blood, Earth/Void): much weaker and costlier.
- Each element has a damage factor, a signature status, and a role. See README v2.0.
- Acquired elements come from items and rites. They can fail, are refused when opposed to a held element (unless bridged), and a body holds only as many as its capacity: two most often, then 3 to 8 ever rarer; only the Myriad Dao Body holds them all (and bridges opposites).

## Combat
Tiered arts (tier sets damage and qi cost), eight afflictions, wind-ups, sweep arts, qi coat (three rounds), duck with counter-crit and failure stun, durability on everything usable, hidden crits. Bands and raids: a strong player does not fight a weak band one by one; synergy and group arts make bands stronger.

## Economy and items
Item cards (type, function, who can work it, freshness, price range), haggling, swindlers, forge (the chatbot fills cards, which then become permanent), stealing, bank and vault, durability and repair that lowers stats, herbs that rot, pills that disperse unless stored. Pills dose within a range (about 80% at the same tier) lifted by Spirit/Will and the body.

## The art library
- A fixed catalog of cards (name, tier, rarity, type, element, sites, acquire rule). Cards become world sheets once, with the same numbers in every world.
- Loot sites ask the engine for a few matching cards; the first is the default; the narrator may swap once with `pick`.
- `acquire` rules: manual, inheritance (tombs and vaults only), ritual (Blood and Venom), teacher.
- Rites make acquisition a story. Every ritual art (Blood, Venom) and every signature art of tier 3+ has its own rite: a unique name and 2–4 demands (kills, drained blood, poisonings, herbs, cores, a sacrificed weapon, silver, life, a place, higher-realm kills). The higher the tier the more it asks and the likelier it fails. Failure loses the ingredients and hurts. Heavy hidden sin and a bounty for blood and dark rites. Rites come from loot scraps or from dark masters (rumour, then teaching, by attitude). Tier 1–2 arts are plain manuals; they need no rite.
- Mastery sources differ by element (Blood from blood spent, Venom from poisonings dealt).

## Open ideas, not built
- Formation arts, buffs and traps as art kinds.
- **Combat window (idea, build only on request):** reduce combat tokens by (A) a hosted combat page opened from a compact link, (B) an in-chat artifact created once and updated per fight, or (C) a compact combat mode with one short line per round. Recommended order: C, then test B on the player's plan, then A. Results come back as a short code that the engine sanity-checks.
- **Survival (planned):** hunger and thirst counters (thirst twice as fast, shown as one word on the status line and only when it matters), staged penalties (hungry -10% stats, starving -25% and HP loss, death after about 7 days), fading with realm (half speed at realm 2, about 10 days without food and 5 without water from realm 3), exhaustion as its own small meter (rested, tired, worn, exhausted) built by travel, hard training and fights, rations, inn meals and foraging, grain-avoidance pills, species and body modifiers, a "fast for N days" rite demand. NPCs do not track needs.
- **Populated villages and families (planned):** a crowd layer (headcount; unnamed people become persistent NPCs only when targeted; tier 1 about 20-40, tier 2 60-120, tier 3 about 300+), households (head, spouse, children, elders; shared surname; kin ties, vengeance and revenge quests, ageing children), the player's own family at the start (0-4 relatives, about 30% orphans), and light NPC-to-NPC relationships (friend, rival, debtor, lover) feeding rumours. Named cast per village grows from about 13 to 25-30.
- **Past lives (planned):** a chronicle of the last ~10 lives (name, species, body, highest realm, virtue and sin, sect, famous kills, death, art, heirs, vault). Echoes in new worlds: legends and rumours, the player's tomb with a guarded relic, heirs and disciples as NPCs, blood feuds, some great-sect names persisting with strength changes, an optional lineage start. Limited to 1-3 traces per world, decaying, tier-limited relics, engine-owned. Open: reborn soul vs separate person, how long traces last, persistent sect names, discovery vs recap.
- **Living world (planned):** a named heir for every sect leader (succession, usurpation), seasonal ticks for sects and about 30 notables (duels between leaders at war, assassinations, defections, skirmishes, succession disputes, territory changes), sects that fall and scatter (lost arts appear in tombs), catch-up on arrival (fast-forward ageing, deaths, children growing, inherited jobs), calamities (famine, plague, beast tides). The player's own possessions never change off-screen; the world changes and the player learns through news. A living world also makes a persistent world between lives realistic. Open: whether leader duels happen without the player, how destructive wars are, persistent vs new world between lives.
- **Training places (planned):** places help training, not one building in particular. Today only the library's `study` and the breakthrough chamber give anything, and the shrine's `pray` only lowers deviation. Idea: every place gets a training bonus fixed when it is generated and stored on its card (qi density and a focus), so the narrator never invents it. Buildings: shrine (meditation), martial hall (`practice`), arena (sparring stats), library (Insight and comprehension), healer (recovery), sect training grounds (strongest, members only). Wild places: waterfall gorge, hot spring, ice cave, storm peak, bamboo grove, old battlefield, each helping one kind of training and matching elements. Rules: about +10% to +40% by tier, no stacking, stat caps still apply, costs or fees, ambush risk at wild spots, hidden until noticed (Insight, rumours or trying it), one short tag on `look`, rare great sites guarded by sects. Open question: whether every shrine gives a little or only a few give a lot.
- **Bigger caravans (planned):** today a visiting caravan is one merchant, one or two guards and one stall (`population._make_visitor`), with no drivers or porters. Idea: size by tier (tier 1-2 small peddler party; tier 3+ a real caravan with 2-4 traders, a caravan master, porters and 2-5 guards). Each trader has their own stall by specialty (herbs, weapons and armor, pills, food and cloth, rare goods). Porters are people to talk to for gossip. Guards keep standing by the goods (theft already uses this). Some caravans belong to a sect or faction, a few are suspicious (smugglers, goods from a raided town). Bigger caravans stay longer. Overlaps with populated villages: build together or caravans first. Open question: small change (2-4 traders by tier, own stock each) or the fuller version.
- **Teaching (planned):** teacher grade (a teacher's realm caps tier and sets learning speed and starting mastery), a comprehension roll (full, partial or failed learning), other ways to pay (task, rank, favour, matching virtue or sin), one mentor at a time (lessons, remembers you, inheritance), and disciples who can carry an art into the next life.
- **Rewards (planned):** a reward menu per quest (silver, library item, favour, teacher introduction, site lead, rite scrap; the narrator picks, the engine validates), reward scaling by risk and giver tier, bonus conditions, titles and regional reputation, favours owed.
- Per-species shops and stronger species prejudice.
- A balance pass (nothing has been tuned beyond a first pass).
- A real chatbot playtest: the biggest gap.
- A licence for the repo: the owner has not chosen one.

## NPCs and elements
NPCs follow the player's rules: an element capacity (2 to 8, or all for a Myriad body), no opposed pairs without a Myriad body, compounds from parents. They only hold several elements less often. Special bodies resist afflictions for enemies as for the player.
