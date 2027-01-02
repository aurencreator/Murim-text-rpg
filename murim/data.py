"""Static game data: realms, stats, constitutions, styles, tiers, buildings, name pools."""

# ---------------------------------------------------------------- realms
REALMS = ["Qi Condensation", "Foundation Building", "Core Formation", "Spirit Awakening",
          "Transcendent", "Profound", "Heavenly Sovereign", "Grand Sovereign"]
REALM_BOOST = 1.1                                            # every major breakthrough: all six stats x1.1 (compounds)
REALM_MULT = [REALM_BOOST ** i for i in range(len(REALMS))]
LAYERS = ["Early", "Middle", "Late", "Peak"]
LAYER_MULT = [1.0, 1.0, 1.0, 1.0]                            # layers no longer multiply; each unlocks a quarter of the realm's stat pool
START_POOL = 30                                              # total of the six trainable stats at creation (6 x 5)
STAT_POOL = [54, 78, 108, 144, 186, 234, 290, 350]           # total at the Peak of each realm
START_STAT_MIN, START_STAT_MAX = 3, 9                        # a newborn character's stats are rolled between these
START_TOTAL = (28, 33)                                       # inclusive range of the six stats' starting sum (the old fixed 5s summed to 30)
MINOR_EVENT_DAYS, MAJOR_EVENT_DAYS = 10, 50                  # karma events: a small luck/misfortune roll and a big one
STAT_SINGLE_SHARE = 1 / 3                                    # one stat may hold at most a third of the pool (2x the average)
# one gentle curve for everything that is "tier N": weapon/armor power, potion potency, qi pool and costs, technique power
TIER_SCALE = [1.0, 2.0, 3.5, 5.5, 8.0, 12.0, 18.0, 27.0]
SURGE_DAYS = 14                                              # after a breakthrough, training gains x1.5 for this long
# inner-qi years needed to break out of realm i into i+1
QI_THRESHOLD = [10, 40, 120, 400, 1200, 4000, 12000]
# total lifespan bonus (years) granted on reaching realm i
LIFESPAN_BONUS = [0, 30, 60, 100, 160, 250, 400, 800]
PILL_REQUIRED_BELOW = 3          # realms 0..2 need a breakthrough pill; later ones need a tribulation

# ---------------------------------------------------------------- stats
STATS = ["might", "fortitude", "poise", "haste", "spirit", "will"]
STAT_BLURB = {
    "might": "raw physical power, weapon scaling",
    "fortitude": "health (x12) and carrying capacity (x5 kg)",
    "poise": "flat physical damage reduction (+1 per 5 fortitude)",
    "haste": "initiative, speed, travel velocity",
    "spirit": "technique damage and spiritual defence",
    "will": "perception, crits, stealth, fleeing",
}

ELEMENTS = ["Fire", "Water", "Ice", "Lightning", "Void", "Wood", "Earth", "Blood", "Venom", "Metal", "Bone", "Dark"]
NATURAL_ELEMENTS = ["Fire", "Water", "Wood", "Earth", "Ice", "Lightning", "Void"]     # can be born with
ACQUIRED_ELEMENTS = ["Blood", "Venom"]                                                # only through a special process (or a body)
COMPOUNDS = {"Metal": ("Earth", "Fire"), "Bone": ("Earth", "Blood"), "Dark": ("Void", "Blood")}   # yours if you hold both parents, or if rolled/acquired
ELEM_BEATS = {"Fire": {"Wood", "Ice", "Metal"}, "Water": {"Fire"}, "Wood": {"Water", "Earth"}, "Earth": {"Fire", "Lightning"},
              "Ice": {"Lightning"}, "Lightning": {"Water", "Wood", "Metal"}, "Metal": {"Wood", "Ice"}}
WEAPONS = ["Fists", "Sword", "Blade", "Dagger", "Mace"]
WEAPON_REQ = {"Fists": {}, "Sword": {"might": 5}, "Blade": {"might": 6},
              "Dagger": {"haste": 6}, "Mace": {"might": 8}}
WEAPON_WEIGHT = {"Fists": 1.0, "Sword": 2.0, "Blade": 3.0, "Dagger": 1.0, "Mace": 5.0}
# Wield capacity: the weight of what you hold, against about 0.8 x your (effective) Might. Over it you are clumsy: a smooth loss of Haste and
# of damage that reaches its full size at WIELD_HARD_LIMIT times your capacity, beyond which you cannot wield it at all.
WIELD_CAP_PER_MIGHT = 0.8
WIELD_HARD_LIMIT = 1.5
WIELD_HASTE_LOSS = 0.30
WIELD_DAMAGE_LOSS = 0.25
OFFHAND_WEIGHT_MULT = 1.3        # an off-hand weapon counts this much heavier until dual-wield mastery brings it down to 1.0
# Dual wielding: a second one-handed weapon in the off-hand needs a nimbler body, and follows each plain blow with a smaller one.
OFFHAND_REQ = {"haste": 7, "poise": 6}
OFFHAND_SHARE_BASE, OFFHAND_SHARE_GAIN = 0.40, 0.30       # the off-hand blow's share of a full blow, rising with dual-wield mastery
OFFHAND_WORDS = ("off", "offhand", "off-hand", "left", "second")
# Which stats drive a weapon's blow (shares sum to 1; at equal stats every weapon hits the same, so this rewards matching build to weapon).
WEAPON_DMG_STATS = {"Fists": {"might": 0.6, "fortitude": 0.4}, "Sword": {"might": 0.6, "poise": 0.4}, "Blade": {"might": 0.75, "fortitude": 0.25},
                    "Dagger": {"haste": 0.6, "might": 0.4}, "Mace": {"might": 1.0}}
WEAPON_BASE = {"Fists": ["Iron Knuckles", "Wrapped Gauntlets", "Bone Claws"],
               "Sword": ["Longsword", "Jian", "Straight Sword"],
               "Blade": ["Saber", "Broadblade", "Crescent Blade"],
               "Dagger": ["Dagger", "Stiletto", "Fang Knife"],
               "Mace": ["Iron Mace", "Spiked Club", "War Flail"]}
# What each individual weapon is good at (start values, no balance pass yet). pierce = share of the target's poise a blow ignores;
# crit = added to your crit chance; fx = (status, chance) on a plain blow; ignore_guard = a defending target gets no halving;
# weight = multiplier on the category's weight. Traits scale with the weapon's condition (a worn blade cuts less).
WEAPON_TRAITS = {
    "Iron Knuckles": dict(fx=("stun", 0.10), weight=1.0, guard=0.10, short="may stun"),
    "Wrapped Gauntlets": dict(crit=0.04, weight=0.8, guard=0.20, short="quick, crits a little more, turns a blow a little"),
    "Bone Claws": dict(fx=("bleed", 0.20), weight=0.9, short="may bleed"),
    "Longsword": dict(fx=("bleed", 0.10), weight=1.1, guard=0.30, short="keen edge, may bleed, a fair guard"),
    "Jian": dict(crit=0.06, weight=0.85, guard=0.50, short="light and precise, crits more, a good guard"),
    "Straight Sword": dict(pierce=0.10, weight=1.0, guard=0.30, short="slips past some armour, a fair guard"),
    "Saber": dict(fx=("bleed", 0.15), weight=1.0, guard=0.30, short="steady slash, may bleed, a fair guard"),
    "Broadblade": dict(fx=("stun", 0.10), weight=1.4, hands=2, guard=0.80, short="heavy, may stun, the best weapon guard"),
    "Crescent Blade": dict(fx=("bleed", 0.30), weight=1.1, guard=0.20, short="curved, bleeds deeply, a poor guard"),
    "Dagger": dict(crit=0.04, weight=1.0, short="quick, crits a little more"),
    "Stiletto": dict(pierce=0.30, crit=0.05, weight=0.8, short="slim: pierces armour, crits more"),
    "Fang Knife": dict(fx=("poison", 0.25), weight=0.9, short="fanged, may poison"),
    "Parrying Dagger": dict(weight=0.9, guard=0.65, pow=0.8, short="hooked guard: parries well, weak attack"),
    "Iron Mace": dict(fx=("stun", 0.15), weight=1.0, hands=2, short="crushing, may stun"),
    "Spiked Club": dict(fx=("bleed", 0.20), weight=1.1, hands=2, short="spiked, may bleed"),
    "War Flail": dict(ignore_guard=True, weight=1.2, hands=2, short="swings round a guard"),
}
# A dagger in either hand is easy to hide and made for the back: it helps stealth (ambush and theft) and its opening strike hits harder.
DAGGER_STEALTH = 1.10           # your stealth score x this
DAGGER_AMBUSH = 1.50            # the ambush opening strike (share of their max HP) x this; it still never kills outright
# Chain strikes: a plain attack can chain into more blows, set by Haste and luck (Destiny) rather than Might, so a frail, fast build hits often.
# Chance = (your share of the two Haste scores - CHAIN_BASE_SHARE) x CHAIN_SLOPE + Destiny difference x CHAIN_LUCK, from 0 to CHAIN_CAP.
# Per weapon kind: max = most extra links, share = a link's damage as a share of a normal blow, decay = each further link is this likely as the last.
CHAIN_BASE_SHARE, CHAIN_SLOPE, CHAIN_CAP, CHAIN_LUCK = 0.35, 1.2, 0.75, 0.004
CHAIN_RULES = {"Dagger": dict(max=4, share=0.80, decay=0.75), "Fists": dict(max=3, share=0.70, decay=0.70),
               "Sword": dict(max=2, share=0.70, decay=0.60), "Blade": dict(max=2, share=0.60, decay=0.55),
               "Mace": dict(max=1, share=0.60, decay=0.50)}
# Slipping a blow: a fast, lucky fighter sometimes just is not where a physical blow lands (no counter, no stun; the duck stays the risky action).
SLIP_BASE_SHARE, SLIP_SLOPE, SLIP_CAP, SLIP_LUCK = 0.40, 0.50, 0.25, 0.004
# Your house: the home you wake in holds a free chest. Robbery is rolled lazily (when you next visit) on private dice; per day the chance is
# HOME_ROB_BASE + HOME_ROB_PER_COPPER x your wealth (goods in the chest plus your purse), capped at HOME_ROB_CAP. Start values, very small on purpose.
HOME_ROB_BASE, HOME_ROB_PER_COPPER, HOME_ROB_CAP = 0.000005, 1e-10, 0.002
HOME_ROB_TAKE = 0.5             # each stack in the chest is taken with this chance when you are robbed (at least one is)
HOME_REST_DEVIATION = 0.5       # a night in your own bed settles the mind a little more than anywhere else (inn and open ground: 0.3)
# Guard: what a weapon or shield does for `defend`, parries and the guarded strike (start values, no balance pass yet).
GUARD_MIN = 0.15                # below this a thing is no guard at all (no guarded strike)
GUARD_REDUCE = (0.50, 0.25)     # defend cuts a blow by 0.50 + 0.25 x guard (guard 0 = the old halving, guard 1 = a quarter)
GUARD_STRIKE_MULT = 0.70        # a guarded strike hits for this much of a normal blow...
GUARD_STRIKE_SHARE = 0.50       # ...and gives this share of defend's protection and half its parry chance
RIPOSTE_SHARE = 0.50            # a parry answers with this share of a normal blow
PARRY_CAP = 0.70
PARRYING_CHANCE = 0.35          # share of generated plain Daggers that are Parrying Daggers (private dice)
SHIELD_CHANCE = 0.18            # share of generated armour that is a shield (private dice)
SHIELD_CLASSES = {
    "buckler": dict(noun="Buckler", guard=0.35, poise=0.4, weight=0.5, haste_pen=0.0, short="small and quick, a modest guard"),
    "round":   dict(noun="Round Shield", guard=0.60, poise=0.7, weight=1.0, haste_pen=0.02, short="a solid guard"),
    "tower":   dict(noun="Tower Shield", guard=0.85, poise=1.0, weight=1.8, haste_pen=0.05, short="the best guard, heavy, slows you a little"),
}
ITEM_TIER_PREFIX = ["", "Plain", "Refined", "Spirit-Forged", "Heavenly", "Sovereign",
                    "Celestial", "Primordial", "Origin"]
RARITIES = ["common", "uncommon", "rare", "legendary"]
RARITY_MULT = {"common": 1.0, "uncommon": 1.3, "rare": 1.7, "legendary": 2.3}
RARITY_W = [60, 25, 12, 3]

ITEM_KINDS = ["weapon", "armor", "medicine", "breakthrough", "herb", "package", "material", "container", "manual"]
DUR_BASE = 60                                   # durability of a tier-1 common weapon/armor; scales with tier and rarity
REPAIR_LOSS = {"common": (0.05, 0.08), "uncommon": (0.08, 0.12), "rare": (0.12, 0.16), "legendary": (0.16, 0.20)}
HERB_SHELF = 20                                 # days a common herb stays usable (x rarity multiplier)
PILL_SHELF = 180                                # days before a pill's potency fully disperses outside a container
PART_NAME = {"hide": "Hide", "bone": "Bone", "fang": "Fang", "gall": "Gall", "core": "Core", "meat": "Meat"}
PART_VALUE = {"hide": 1.0, "bone": 0.8, "fang": 1.2, "gall": 1.5, "core": 6.0, "meat": 0.6}
PART_WEIGHT = {"hide": 2.0, "bone": 2.5, "fang": 0.3, "gall": 0.2, "core": 0.3, "meat": 1.5}
MEAT_SHELF = 6                                  # days before a haunch of beast meat spoils (x rarity multiplier)
GALL_SHELF = 90
ARMOR_NOUN = ["Jerkin", "Vest", "Coat", "Mail", "Robe"]
# wild creatures: realm range they appear in, fighting style, harvestable parts, habitats (wild site kinds)
BEASTS = {
    "wolf": dict(style="pounce", realm=(0, 2), parts=["hide", "fang", "bone"], wild=["dense forest", "mountain pass", "old battlefield"],
                 adj=["Grey", "Hungry", "Scarred", "Timber"]),
    "boar": dict(style="brute", realm=(0, 2), parts=["hide", "bone", "fang"], wild=["bamboo forest", "dense forest", "misty valley", "river gorge"],
                 adj=["Tusked", "Ironback", "Rampaging", "Mud-caked"]),
    "wildcat": dict(style="pounce", realm=(0, 1), parts=["hide", "fang"], wild=["bamboo forest", "dense forest", "mountain pass", "ruined temple"],
                    adj=["Spotted", "Lean", "Night", "Cliff"]),
    "serpent": dict(style="venom_fang", realm=(0, 3), parts=["hide", "gall", "fang"], wild=["bamboo forest", "hidden cave", "river gorge", "ruined temple"],
                    adj=["Green", "Coiling", "Pale", "Marsh"]),
    "bear": dict(style="brute", realm=(1, 3), parts=["hide", "bone", "gall"], wild=["bamboo forest", "mountain pass", "dense forest", "hidden cave"],
                 adj=["Black", "Great", "Cave", "Ridge"]),
    "tiger": dict(style="pounce", realm=(1, 4), parts=["hide", "fang", "bone", "gall"], wild=["bamboo forest", "dense forest", "mountain pass", "misty valley"],
                  adj=["Striped", "Old", "Man-eating", "Mountain"]),
    "spirit fox": dict(style="spirit_beast", realm=(2, 6), parts=["hide", "core"], wild=["misty valley", "ruined temple", "hidden cave"],
                       adj=["Silver", "Moonlit", "Nine-tailed", "Veiled"], elem="Fire"),
    "thunder hawk": dict(style="spirit_beast", realm=(2, 6), parts=["bone", "core"], wild=["mountain pass", "river gorge", "old battlefield"],
                         adj=["Storm", "Crackling", "Sky-rending", "Grey"], elem="Lightning"),
}
STYLE_LOOT = {   # human drops by fighting style: (item kind, weight)
    "orthodox_sword": [("weapon", 50), ("medicine", 30), ("armor", 20)], "iron_body": [("armor", 45), ("weapon", 35), ("medicine", 20)],
    "wind_walker": [("weapon", 40), ("medicine", 45), ("herb", 15)], "venom_hand": [("medicine", 60), ("weapon", 30), ("herb", 10)],
    "elemental_adept": [("medicine", 70), ("herb", 30)], "berserker": [("weapon", 60), ("armor", 30), ("medicine", 10)],
    "guard_drill": [("weapon", 50), ("armor", 40), ("medicine", 10)], "brawler": [("medicine", 50), ("herb", 30), ("armor", 20)],
}
MED_EFFECTS = ["heal_hp", "restore_qi", "boost_meter", "cure_deviation", "extend_lifespan", "stat_xp", "cure_status"]
MED_NAMES = {"conceal": "Breath-Sealing Pill", "heal_hp": "Mending Pill", "restore_qi": "Qi Replenishing Pill",
             "boost_meter": "Meridian Opening Pill", "cure_deviation": "Calming Heart Pill",
             "extend_lifespan": "Longevity Pill", "stat_xp": "Marrow Tempering Pill", "cure_status": "Antidote Pill"}
HERBS = ["Frostlotus", "Wild Ginseng", "Snow Orchid", "Dragon Bone Moss", "Red Sage",
         "Thunder Root", "Jade Mushroom", "Night Bamboo"]
ARMOR_NAMES = ["Padded Vest", "Leather Jerkin", "Scale Coat", "Iron Mail", "Silk Guard Robe"]
# What each kind of armour is for. poise/weight are multipliers on the tier curve; the rest are traits (all start values, no balance pass yet):
# stun_guard = chance to keep your footing after a failed duck; resist = cut to bleed and poison chances; crit_guard = cut to enemy crit chance;
# duck = added to your duck chance; qi_save = cut to art qi costs; haste_pen = Haste lost while worn; stealth_pen = cut to your stealth skill;
# dur = durability multiplier. Traits scale with the armour's condition, so worn-out armour guards less.
ARMOR_CLASSES = {
    "padded":  dict(noun="Padded Vest", poise=0.9, weight=0.7, stun_guard=0.5, short="fewer stuns, light"),
    "leather": dict(noun="Leather Jerkin", poise=1.0, weight=0.9, resist=0.3, dur=1.25, short="resists bleed and poison, durable"),
    "scale":   dict(noun="Scale Coat", poise=1.1, weight=1.2, crit_guard=0.35, haste_pen=0.04, short="fewer enemy crits, slows you a little"),
    "iron":    dict(noun="Iron Mail", poise=1.3, weight=1.6, haste_pen=0.08, stealth_pen=0.25, short="heaviest: slows you, clumsy for stealth"),
    "silk":    dict(noun="Silk Guard Robe", poise=0.7, weight=0.5, duck=0.08, qi_save=0.10, dur=0.8, short="easier ducking, cheaper qi, wears fast"),
}
ARMOR_NAME_CLASS = {c["noun"]: k for k, c in ARMOR_CLASSES.items()}
ARMOR_NOUN_CLASS = {"Jerkin": "leather", "Vest": "padded", "Coat": "scale", "Mail": "iron", "Robe": "silk"}     # crafted hide armour is named by tier

# ---------------------------------------------------------------- constitutions
# mods: base stat deltas at creation; elem: damage multiplier; prof: mastery gain multipliers
CONSTITUTIONS = {
    "mortal": dict(name="Mortal Body", w=30, desc="An ordinary body. Nothing blessed, nothing cursed.",
                   mods={}, elem=None, prof={}, life=0, cult=1.0),
    "sword": dict(name="Heavenly Sword Body", w=8, desc="Your bones sing around a blade.",
                  mods={"might": 1}, elem=None, prof={"Sword": 2.0}, life=0, cult=1.0),
    "fire": dict(name="Born Fire Spirit", w=8, desc="Warmth burns behind your sternum.",
                 mods={"spirit": 1}, elem="Fire", prof={"Fire": 2.0}, life=-5, cult=1.0),
    "frost": dict(name="Frost Jade Meridians", w=8, desc="Your breath mists even in summer.",
                  mods={"will": 1}, elem="Ice", prof={"Ice": 2.0}, life=0, cult=1.2),
    "thunder": dict(name="Thunder Marrow", w=8, desc="Your pulse crackles before a storm.",
                    mods={"haste": 1}, elem="Lightning", prof={"Lightning": 2.0}, life=-3, cult=1.0),
    "water": dict(name="Ten Thousand Streams Heart", w=8, desc="Qi pools in you like a deep lake.",
                  mods={"spirit": 1}, elem="Water", prof={"Water": 2.0}, life=3, cult=1.3),
    "vajra": dict(name="Vajra Bone", w=8, desc="Dense, unbreakable bones. Slow to awaken qi.",
                  mods={"fortitude": 2, "poise": 1}, elem=None, prof={"Fists": 1.5, "Mace": 1.5}, life=10, cult=0.8),
    "void": dict(name="Void-Touched", w=3, desc="Shadows lean toward you. The heavens watch uneasily.",
                 mods={"will": 1}, elem="Void", prof={"Void": 2.5}, life=-10, cult=1.1),
}
# Special constitutions: extremely rare, chosen by legacy karma, keep their own bonuses ON TOP of affinity.
#   tech = technique damage multiplier, dev = Qi Deviation gain multiplier, align = righteous | demonic
CONSTITUTIONS.update({
    "heaven_dao": dict(name="Heavenly Dao Physique", w=0, special=True, align="righteous", desc="The heavens lean in to watch you breathe.",
                       mods={"might": 1, "spirit": 1, "will": 1}, elem=None, prof={}, life=10, cult=1.3, tech=1.10, dev=0.7),
    "sword_saint": dict(name="Sword Saint Bone", w=0, special=True, align="righteous", desc="Every blade you touch remembers a master.",
                        mods={"might": 2, "will": 1}, elem=None, prof={"Sword": 3.0}, life=5, cult=1.0, tech=1.05, dev=0.9),
    "nine_suns": dict(name="Nine Suns Yang Body", w=0, special=True, align="righteous", desc="A small sun sits behind your heart.",
                      mods={"spirit": 2, "fortitude": 1}, elem="Fire", prof={"Fire": 2.5}, life=-3, cult=1.2, tech=1.05, dev=0.8),
    "jade_buddha": dict(name="Jade Buddha Marrow", w=0, special=True, align="righteous", desc="Calm runs through your bones like water through stone.",
                        mods={"fortitude": 2, "will": 1, "poise": 1}, elem=None, prof={"Fists": 2.0}, life=15, cult=0.9, tech=1.0, dev=0.5),
    "blood_lotus": dict(name="Blood Lotus Body", w=0, special=True, align="demonic", desc="Your blood sings when others bleed.",
                        mods={"might": 2, "haste": 1}, elem="Blood", prof={"Blade": 2.5, "Blood": 2.0}, life=-15, cult=1.5, tech=1.20, dev=1.5),
    "soul_eater": dict(name="Soul-Eater Marrow", w=0, special=True, align="demonic", desc="Something inside you is always hungry.",
                       mods={"spirit": 2, "will": 1}, elem="Void", prof={"Void": 3.0}, life=-10, cult=1.6, tech=1.25, dev=1.6),
    "netherworld": dict(name="Nine Netherworld Yin Body", w=0, special=True, align="demonic", desc="Frost gathers around you in the dark.",
                        mods={"spirit": 2, "haste": 1}, elem="Ice", prof={"Ice": 2.5}, life=-8, cult=1.4, tech=1.15, dev=1.3),
})
CONSTITUTIONS.update({
    # righteous
    "azure_dragon": dict(name="Azure Dragon Marrow", w=0, special=True, align="righteous", rar=2, desc="Cool water runs where marrow should be.",
                         mods={"spirit": 1, "fortitude": 1, "will": 1}, elem="Water", prof={"Water": 2.0}, life=8, cult=1.1, tech=1.05, dev=0.8, pill=1.25),
    "mountain_sovereign": dict(name="Mountain Sovereign Frame", w=0, special=True, align="righteous", rar=1, desc="You are built like a ridge: slow, vast, and not moved.",
                               mods={"fortitude": 3, "poise": 1, "haste": -1}, elem="Earth", prof={"Earth": 2.0}, life=12, cult=0.8, tech=1.0, dev=0.6),
    "ancient_wood": dict(name="Ancient Wood Spirit Body", w=0, special=True, align="righteous", rar=2, desc="Green things lean toward you in winter.",
                         mods={"fortitude": 2, "spirit": 1}, elem="Wood", prof={"Wood": 2.0}, life=10, cult=1.1, tech=1.05, dev=0.8, pill=1.15),
    "phoenix": dict(name="Phoenix Rebirth Body", w=0, special=True, align="righteous", rar=3, desc="Embers drift off your skin and refuse to die.",
                    mods={"spirit": 2, "fortitude": 1, "will": 1}, elem="Fire", prof={"Fire": 2.5}, life=6, cult=1.2, tech=1.15, dev=0.6, pill=1.2, resist=["burn"]),
    # demonic
    "crimson_thunder": dict(name="Crimson Thunder Demon Body", w=0, special=True, align="demonic", rar=2, desc="Red lightning crawls under your skin when you are angry.",
                            mods={"might": 2, "haste": 1}, elem="Lightning", prof={"Lightning": 2.0}, life=-10, cult=1.3, tech=1.2, dev=1.4),
    "hungry_ghost": dict(name="Hungry Ghost Veins", w=0, special=True, align="demonic", rar=1, desc="Something in your blood is always hungry, and nothing foreign stays in it long.",
                         mods={"will": 1, "fortitude": 1}, elem=None, prof={}, life=-6, cult=1.2, tech=1.1, dev=1.2, resist=["poison", "sap"]),
    "heart_devil": dict(name="Heart-Devil Physique", w=0, special=True, align="demonic", rar=3, desc="A second, patient voice lives behind your will.",
                        mods={"will": 3}, elem="Dark", prof={"Dark": 2.5}, life=-12, cult=1.4, tech=1.25, dev=1.8),
    # neither
    "wind_walker": dict(name="Wind-Walker Bone", w=0, special=True, align="neutral", rar=1, desc="Your bones are light and the road is short.",
                        mods={"haste": 3}, elem=None, prof={}, life=0, cult=1.1, tech=1.0, dev=0.9),
    "thousand_hand": dict(name="Thousand-Hand Meridians", w=0, special=True, align="neutral", rar=2, desc="Your qi finds more paths than other people's.",
                          mods={"poise": 1, "will": 1}, elem=None, prof={}, life=0, cult=1.1, tech=1.05, dev=0.9, slots=2),
    "fate_touched": dict(name="Fate-Touched Body", w=0, special=True, align="neutral", rar=2, desc="Coins land your way and knives, mostly, do not.",
                         mods={"will": 1}, elem=None, prof={}, life=2, cult=1.1, tech=1.0, dev=1.0, destiny=6),
    "alchemist_vessel": dict(name="Alchemist's Vessel", w=0, special=True, align="neutral", rar=1, desc="Your body drinks medicine the way dry earth drinks rain.",
                             mods={"spirit": 1, "fortitude": 1}, elem=None, prof={}, life=4, cult=1.0, tech=1.0, dev=0.9, pill=1.3),
    "ten_thousand_poison": dict(name="Ten-Thousand Poison Body", w=0, special=True, align="neutral", rar=2, desc="Venom is a kind of weather inside you.",
                                mods={"fortitude": 2, "haste": 1}, elem="Venom", prof={"Venom": 2.0}, life=-4, cult=1.1, tech=1.15, dev=1.0, resist=["poison"]),
    "insight_eye": dict(name="Heaven-Defying Insight Eye", w=0, special=True, align="neutral", rar=2, desc="You see the grain in things before they know they have one.",
                        mods={"spirit": 1, "will": 1}, elem=None, prof={}, life=0, cult=1.1, tech=1.0, dev=1.0, insight=8),
    "myriad_dao": dict(name="Myriad Dao Body", w=0, special=True, align="neutral", rar=3, desc="Every element finds a home in you, and none of them is fully at home.",
                       mods={"spirit": 1, "will": 1}, elem=None, prof={}, life=0, cult=0.8, tech=1.0, dev=1.0, cap_all=True),
})
SPECIAL_CONS = [k for k, c in CONSTITUTIONS.items() if c.get("special")]
CON_RARITY_W = {1: 6, 2: 3, 3: 1}                        # within an alignment: common specials 60%, rare 30%, legendary 10%
RARITY_DOSE = {"common": (0.60, 1.00), "uncommon": (0.65, 0.95), "rare": (0.70, 0.90), "legendary": (0.75, 0.85)}   # a same-tier pill lands at about 80% of nominal
DOSE_BOOST, DOSE_CAP, DOSE_WEAK, DOSE_STRONG = 0.3, 1.5, 0.7, 1.05
DOSE_EFFECTS = ("heal_hp", "restore_qi", "boost_meter", "cure_deviation", "stat_xp")
ELEM_MULT_CON = 1.5            # only special constitutions keep this on their own element
AFFINITY_W = {"Fire": 20, "Water": 20, "Wood": 20, "Earth": 18, "Ice": 14, "Lightning": 12, "Void": 4}      # natural birth affinities
ART_ELEM_W = {**AFFINITY_W, "Blood": 4, "Venom": 5, "Metal": 3, "Bone": 2, "Dark": 2}                       # elements an art found in the world may have
AFFINITY_COUNT = [(1, 70), (2, 25), (3, 4), (4, 1)]
AFF_DMG, NONAFF_DMG, AFF_COST, NONAFF_COST = 1.25, 0.8, 0.85, 1.15
CON_CAP_ORDINARY, CON_CAP_SPECIAL = (0.5, 2.0), (0.5, 2.5)
OPPOSED = {"Fire": "Ice", "Ice": "Fire", "Lightning": "Water", "Water": "Lightning", "Wood": "Blood", "Blood": "Wood", "Earth": "Void", "Void": "Earth"}     # an art against your own element
OPP_DMG, OPP_COST = 0.6, 1.3                    # instead of the plain non-affine 0.8 / 1.15
NPC_SPECIAL_PROMINENT, NPC_SPECIAL_LEADER, NPC_SPECIAL_OTHER = 0.20, 0.30, 0.001    # chance an NPC is born with a special body
SENSE_HINTS = {"Fire": "a steady, sun-like warmth", "Ice": "a grave-deep chill", "Void": "a hollow hunger that tugs at your own qi",
               "righteous": "an uncanny stillness, as if the heavens leaned closer", "demonic": "a faint, sweet scent of blood on their qi"}

# ---------------------------------------------------------------- fighting styles
# bias: stat bonus; flee: hp fraction at which it runs; tech: chance to use technique when it has qi
STYLES = {
    "brawler": dict(name="Back-Alley Brawler", weapon="Fists", elem=None, bias={"might": 1, "fortitude": 1}, flee=0.5, tech=0.0, defend=0.05),
    "orthodox_sword": dict(dodge=0.1, coat=0.25, name="Orthodox Swordsman", weapon="Sword", elem=None, bias={"might": 1, "will": 1}, flee=0.2, tech=0.25, defend=0.1),
    "iron_body": dict(name="Iron Body", weapon="Mace", elem=None, bias={"fortitude": 3, "poise": 3, "haste": -2}, flee=0.1, tech=0.1, defend=0.2),
    "wind_walker": dict(dodge=0.35, name="Wind Walker", weapon="Dagger", elem="Lightning", bias={"haste": 4, "poise": -1}, flee=0.35, tech=0.3, defend=0.0),
    "venom_hand": dict(dodge=0.2, name="Venom Hand", weapon="Dagger", elem=None, bias={"haste": 2, "will": 2}, flee=0.3, tech=0.0, defend=0.0, dirty=True),
    "elemental_adept": dict(dodge=0.05, coat=0.4, name="Elemental Adept", weapon="Fists", elem="*", bias={"spirit": 4, "might": -1}, flee=0.25, tech=0.7, defend=0.05),
    "berserker": dict(name="Berserker", weapon="Blade", elem=None, bias={"might": 4, "poise": -2}, flee=0.0, tech=0.1, defend=0.0),
    "pounce": dict(name="Pouncing Predator", weapon="Fists", elem=None, bias={"haste": 3, "might": 1, "poise": -1}, flee=0.0, tech=0.0, defend=0.0, dodge=0.12),
    "brute": dict(name="Savage Brute", weapon="Fists", elem=None, bias={"might": 1, "fortitude": 2, "haste": -1}, flee=0.0, tech=0.0, defend=0.0),
    "venom_fang": dict(name="Venomous Fang", weapon="Fists", elem=None, bias={"haste": 2, "will": 1}, flee=0.0, tech=0.0, defend=0.0, dirty=True, dodge=0.1),
    "spirit_beast": dict(name="Spirit Beast", weapon="Fists", elem="*", bias={"spirit": 3, "haste": 2}, flee=0.15, tech=0.5, defend=0.0, dodge=0.15, coat=0.2),
    "guard_drill": dict(name="Guard Drill", weapon="Blade", elem=None, bias={"fortitude": 1, "poise": 1}, flee=0.0, tech=0.0, defend=0.15),
}

# ---------------------------------------------------------------- NPC taxonomy
NPC_TYPES = {
    "commoner": ["farmer", "merchant", "innkeeper", "porter", "hunter", "scholar"],
    "artisan": ["blacksmith", "herbalist", "alchemist", "healer"],
    "martial": ["disciple", "elder", "wandering swordsman", "mercenary", "instructor"],
    "authority": ["magistrate", "guard captain", "guard"],
    "underworld": ["bandit", "assassin", "smuggler"],
    "recluse": ["hidden master"],
    "beast": list(BEASTS),
}
ROLE_TYPE = {r: t for t, rs in NPC_TYPES.items() for r in rs}
ROLE_STYLES = {
    "farmer": ["brawler"], "merchant": ["brawler"], "innkeeper": ["brawler"], "porter": ["iron_body", "brawler"],
    "hunter": ["wind_walker", "brawler"], "scholar": ["elemental_adept"], "blacksmith": ["iron_body"],
    "herbalist": ["brawler"], "alchemist": ["elemental_adept"], "healer": ["elemental_adept"],
    "disciple": ["orthodox_sword", "iron_body", "elemental_adept", "wind_walker"],
    "elder": ["orthodox_sword", "elemental_adept", "iron_body"],
    "wandering swordsman": ["orthodox_sword", "wind_walker"], "mercenary": ["berserker", "guard_drill", "iron_body"],
    "instructor": ["orthodox_sword", "iron_body", "wind_walker"], "magistrate": ["orthodox_sword", "guard_drill"],
    "guard captain": ["guard_drill"], "guard": ["guard_drill"], "bandit": ["berserker", "brawler", "venom_hand"],
    "assassin": ["venom_hand", "wind_walker"], "smuggler": ["venom_hand", "brawler"],
    "hidden master": ["orthodox_sword", "elemental_adept", "iron_body"],
}
ROLE_STYLES.update({b: [v["style"]] for b, v in BEASTS.items()})
# role -> (righteousness, greed, courage, pride, loyalty) centre values
ROLE_LEANINGS = {
    "bandit": (15, 70, 55, 40, 30), "assassin": (20, 65, 70, 50, 40), "smuggler": (30, 85, 40, 30, 25),
    "merchant": (55, 70, 25, 30, 40), "elder": (65, 35, 60, 70, 75), "disciple": (60, 40, 55, 55, 65),
    "magistrate": (65, 45, 45, 65, 60), "guard": (55, 30, 60, 40, 70), "guard captain": (60, 35, 65, 55, 75),
    "hidden master": (55, 10, 80, 60, 20),
}
LEANING_KEYS = ["righteousness", "greed", "courage", "pride", "loyalty"]
ALLEGIANCES = ["Orthodox", "Unorthodox", "Demonic", "Imperial", "Independent"]
SECT_ALLEGIANCES = ["Orthodox", "Unorthodox", "Demonic"]
ATTITUDE_STATES = [(-60, "Hostile"), (-20, "Wary"), (20, "Neutral"), (50, "Friendly"), (80, "Trusted"), (101, "Sworn")]

# ---------------------------------------------------------------- locations
TIERS = {
    1: dict(name="Hamlet", mult=1.0, npc_realm=0, guards=0, pop=(3, 6)),
    2: dict(name="Village", mult=1.1, npc_realm=0, guards=1, pop=(5, 9)),
    3: dict(name="Town", mult=1.25, npc_realm=1, guards=2, pop=(8, 13)),
    4: dict(name="City", mult=1.5, npc_realm=2, guards=3, pop=(11, 17)),
    5: dict(name="Provincial Capital", mult=1.9, npc_realm=3, guards=4, pop=(14, 20)),
    6: dict(name="Sect Seat / Imperial City", mult=2.5, npc_realm=4, guards=5, pop=(16, 24)),
}
# Realm odds (percent, realm 0,1,2...) for an ordinary resident, by location tier.
POP_REALM = {1: [97, 3], 2: [93, 6.5, 0.5], 3: [80, 17, 3], 4: [68, 24, 7, 1],
             5: [58, 28, 11, 2.7, 0.3], 6: [40, 32, 20, 6.5, 1.4]}
HIDDEN_MASTER_P = {1: 0.04, 2: 0.03, 3: 0.02, 4: 0.015, 5: 0.01, 6: 0.0}
WILD_MASTER_P = {"hidden cave": 0.06, "ruined temple": 0.06}      # other wild kinds: 1%
COVER_ROLES = ["farmer", "scholar", "merchant", "porter", "hunter"]
BEAST_ODDS = [(4, [95, 5]), (6, [60, 35, 5]), (99, [0, 50, 35, 12, 3])]   # by wild danger -> realm odds
VISITOR_P = {1: 0.02, 2: 0.04, 3: 0.08, 4: 0.15, 5: 0.25, 6: 0.30}      # per day, by location tier
VISITOR_KINDS = ["caravan", "swordsman", "envoy", "master", "hunter"]
FORMATIONS = [("Three Blades Formation", 3, 0.30), ("Wolf Pack Encirclement", 3, 0.35), ("Iron Wall Array", 4, 0.50),
              ("Five Elements Array", 5, 0.70), ("Heavenly Net Formation", 5, 0.95)]    # (name, min members, base bonus)
SUPPORT_STYLES = {"elemental_adept", "venom_hand"}
GROUP_ADJ = ["Black", "Red", "Iron", "Night", "Broken", "Grey", "Crimson", "Hollow"]
GROUP_NOUN = ["Wolf", "Crow", "Fang", "Serpent", "Tiger", "Dagger", "Skull", "Scorpion"]
RAID_CUTS = (0.08, 0.25, 0.60)      # expected share of your HP lost: crush, rout, grind; above that, no raid
WORLD_SIZE = 240
KM_PER_DAY = 30.0
# building: tier introduced, staff role, kind
BUILDINGS = {
    "inn": (1, "innkeeper", "service"), "shrine": (1, None, "service"), "general_trader": (1, "merchant", "shop"),
    "blacksmith": (2, "blacksmith", "shop"), "herbalist": (2, "herbalist", "shop"), "tavern": (2, "innkeeper", "service"),
    "job_board": (2, None, "service"),
    "healer": (3, "healer", "service"), "martial_hall": (3, "instructor", "service"), "mercenary_guild": (3, "mercenary", "service"),
    "alchemist": (4, "alchemist", "shop"), "bank": (4, "merchant", "service"), "auction_house": (4, "merchant", "shop"),
    "magistrate_office": (4, "magistrate", "service"), "library": (4, "scholar", "service"),
    "sect_branch": (5, "elder", "service"), "arena": (5, "instructor", "service"),
    "black_market": (5, "smuggler", "shop"), "treasure_pavilion": (5, "merchant", "shop"),
    "sect_headquarters": (6, "elder", "service"), "grand_library": (6, "elder", "service"),
    "breakthrough_chamber": (6, "elder", "service"), "vault": (6, "elder", "service"),
    "beast_handler": (3, "merchant", "service"),          # added lazily on first visit (private dice), so generated worlds do not shift
}
LAZY_BUILDINGS = {"beast_handler"}
SECT_SEAT_ONLY = {"sect_headquarters", "grand_library", "breakthrough_chamber", "vault"}
SHOP_ITEM_KINDS = {
    "general_trader": ["herb", "medicine", "armor"], "blacksmith": ["weapon", "armor"],
    "herbalist": ["herb", "medicine", "breakthrough", "container"], "alchemist": ["medicine", "breakthrough", "container"],
    "auction_house": ["weapon", "armor", "medicine"], "black_market": ["weapon", "medicine", "breakthrough"],
    "treasure_pavilion": ["weapon", "armor", "medicine", "manual"],
}
SHOP_ITEM_KINDS["black_market"] = SHOP_ITEM_KINDS["black_market"] + ["manual"]
SHOP_ITEM_KINDS["general_trader"] = SHOP_ITEM_KINDS["general_trader"] + ["manual"]      # a village trader keeps a few basic manuals
SHELF_CATALOG_P = 0.85                                      # a shelf manual is a named art of the library this often (else a generated one)
SHELF_ELEMENTAL_LEAN = 2.5                                  # and an elemental art is this much likelier than a plain one
TEACHER_BASIC_ART_P = 1.0                                   # a teacher who holds an element always offers one tier-1 art of it as well
SHOP_ITEM_KINDS["auction_house"] = SHOP_ITEM_KINDS["auction_house"] + ["manual"]

# ---------------------------------------------------------------- techniques
TECH_TYPES = ["strike", "weapon", "movement", "body", "support"]
ACTIVE_TYPES = ("strike", "weapon", "support")
TECH_NAMES = {
    "strike": {"Fire": ["Flame Palm", "Scarlet Burst", "Phoenix Strike"], "Water": ["Flowing Palm", "Tide Crash", "Rain Needle"],
               "Ice": ["Frost Palm", "Glacier Fist", "Winter Needle"], "Lightning": ["Thunder Palm", "Lightning Strike", "Storm Knuckle"],
               "Void": ["Hollow Palm", "Shadow Seal", "Silent Break"], None: ["Iron Palm", "Diamond Fist", "Spirit Wave"],
               "Wood": ["Thorn Palm", "Ancient Root Grasp", "Willow Whip Art"], "Earth": ["Mountain Palm", "Quake Fist", "Stone Tide"],
               "Blood": ["Blood Palm", "Crimson Tide", "Heart-Rending Claw"], "Venom": ["Viper Palm", "Ten Thousand Needles", "Green Mist Art"],
               "Metal": ["Gold-Cut Palm", "Iron Rain", "Ten Thousand Blades"], "Bone": ["Marrow Palm", "Skeletal Embrace", "Grave Fist"],
               "Dark": ["Shade Palm", "Midnight Veil", "Eclipse Fang"]},
    "weapon": {"Sword": ["Swallow Sword Art", "Cloud-Piercing Slash", "Rising Dragon Cut"], "Blade": ["Tiger Blade Art", "Crescent Slash", "Mountain Splitter"],
               "Dagger": ["Shadow Fang Art", "Viper Stab", "Moth Needle"], "Mace": ["Mountain Crush", "Thunder Cudgel", "Bell Breaker"],
               "Fists": ["Cannon Fist", "Eight Pole Fist", "Iron Elbow Art"]},
    "movement": ["Cloud Step", "Swallow Stride", "Shadow Footwork", "Mist Walk"],
    "body": ["Iron Cloth", "Diamond Body", "Turtle Breath", "Stone Skin Art"],
    "support": ["Spring Breath Method", "Lotus Mending Art", "Calming Heart Verse"],
    "support_Water": ["Still Spring Verse", "Lotus Pond Mending", "Moon-on-Water Art"], "support_Wood": ["Evergreen Heart Art", "Rooted Sanctuary", "Bamboo Shelter Verse"],
    "support_Fire": ["Phoenix Ember Rebirth", "Cinder Renewal Art"], "support_Void": ["Hollow Breath Method", "Empty Vessel Verse"],
}
TECH_RARITY_F = {"common": 1.0, "uncommon": 1.2, "rare": 1.45, "legendary": 1.8}
FORBIDDEN_MULT = 1.35

# ---------------------------------------------------------------- statuses (tiered: the same status of different tiers stack)
# kind: dot = damage each round, control = lose the action / slowed, debuff = a lasting handicap.  res = the defender's resisting stat.
STATUS_LIB = {
    "burn":   dict(kind="dot", res="spirit", coef=0.30, rounds=3, base=0.45),
    "poison": dict(kind="dot", res="fortitude", coef=0.20, rounds=4, base=0.45),
    "bleed":  dict(kind="dot", res="fortitude", coef=0.25, rounds=3, base=0.45),
    "freeze": dict(kind="control", res="will", rounds=2, base=0.40),
    "stun":   dict(kind="control", res="will", rounds=1, base=0.35),
    "shock":  dict(kind="debuff", res="spirit", rounds=2, base=0.45),
    "soak":   dict(kind="debuff", res="fortitude", rounds=3, base=0.50),
    "sap":    dict(kind="debuff", res="will", rounds=3, base=0.40),
    "bind":   dict(kind="debuff", res="fortitude", rounds=3, base=0.50),
    "crush":  dict(kind="debuff", res="fortitude", rounds=3, base=0.45),
    "rend":   dict(kind="dot", res="fortitude", coef=0.18, rounds=3, base=0.45),
    "fracture": dict(kind="debuff", res="fortitude", rounds=3, base=0.45),
    "dread":  dict(kind="debuff", res="will", rounds=3, base=0.45),
}
STATUS_DESC = {"burn": "burning damage each round", "poison": "poison damage each round", "bleed": "bleeding damage each round",
               "freeze": "slows Haste (initiative and ducking)", "stun": "loses the next action",
               "shock": "qi coat cancelled, arts cost 1.5x qi", "soak": "Lightning and Ice hit harder",
               "sap": "qi drained, damage dealt reduced", "bind": "slowed by roots: Haste and ducking suffer",
               "crush": "Poise broken: every blow lands harder", "rend": "bleeding that also strips armour",
               "fracture": "Might broken: damage dealt reduced", "dread": "Will shaken: fewer crits, worse ducking"}
ELEM_STATUS = {"Fire": "burn", "Ice": "freeze", "Lightning": "shock", "Water": "soak", "Void": "sap", "Wood": "bind", "Earth": "crush",
               "Blood": "bleed", "Venom": "poison", "Metal": "rend", "Bone": "fracture", "Dark": "dread"}
STATUS_ELEM_ATTACK = ("burn", "poison", "bleed", "freeze", "stun", "shock", "soak", "sap", "bind", "crush", "rend", "fracture", "dread")
WEAPON_STATUS = {"Fists": ["stun"], "Sword": ["bleed"], "Blade": ["bleed", "stun"], "Dagger": ["poison", "bleed"], "Mace": ["stun"]}
STYLE_STATUS = {"venom_hand": "poison", "venom_fang": "poison", "pounce": "bleed", "berserker": "bleed", "brute": "stun", "iron_body": "stun"}
ELEM_SCALES = {"Fire": {"spirit": 0.6, "might": 0.4}, "Ice": {"spirit": 0.6, "will": 0.4}, "Lightning": {"spirit": 0.5, "haste": 0.5},
               "Water": {"spirit": 0.7, "poise": 0.3}, "Void": {"spirit": 0.6, "will": 0.4}, None: {"spirit": 0.5, "might": 0.5},
               "Wood": {"spirit": 0.5, "fortitude": 0.5}, "Earth": {"fortitude": 0.5, "might": 0.3, "poise": 0.2},
               "Blood": {"might": 0.5, "will": 0.3, "fortitude": 0.2}, "Venom": {"spirit": 0.5, "haste": 0.5},
               "Metal": {"might": 0.5, "poise": 0.3, "haste": 0.2}, "Bone": {"fortitude": 0.5, "might": 0.5},
               "Dark": {"will": 0.5, "haste": 0.3, "spirit": 0.2}}
ELEM_DMG = {None: 0.85, "Fire": 1.25, "Water": 0.8, "Wood": 0.8, "Earth": 0.95, "Ice": 1.15, "Lightning": 1.1, "Void": 1.0,
            "Blood": 1.0, "Venom": 0.7, "Metal": 1.15, "Bone": 1.0, "Dark": 1.1}     # how destructive each element is, before wheel and affinity
PHYSICAL_ELEMS = {"Earth", "Metal", "Bone"}      # these hit like weapons: the target's Poise mitigates them, not its Spirit
METAL_PIERCE = 0.75                             # Metal ignores a quarter of the target's Poise
SWEEP_ELEMS = {"Fire", "Lightning", "Wood", "Earth", "Blood"}     # Ice, Water, Qi and the rest never sweep
BLOOD_PRICE, BLOOD_PRICE_MULT, BLOOD_LIFESTEAL = 0.10, 1.3, 0.15  # a Blood art costs this share of max HP (never lethal) for this damage bonus
BLOOD_FRENZY, BLOOD_BOIL = 0.5, 0.1               # up to +50% as you bleed out; +10% per realm below you (max +40%)
DARK_OPENING = 1.5                                # a Dark art on the opening round of a fight
ICE_CRIT = 0.05
WARD_SHARE, REGEN_SHARE = 0.08, 0.05              # Wood: damage soaked / healing per round, as a share of max HP, times tier scaling
SUPPORT_ELEM = {"Water": ("heal", 1.5), "Wood": ("regen", 1.0), "Fire": ("heal", 0.6), "Void": ("qi", 1.0), None: (None, 1.0)}
STATUS_ENEMY_CHANCE = 0.4
MAX_STATUS_TIERS = 3
OVER_REALM_POWER = 0.5          # an art one realm above yours runs at half power
OVER_REALM_QI = 1.5
SWEEP_SINGLE = 0.65             # a sweep art against one enemy hits for this fraction; against a band every member takes full force
SWEEP_QI = 1.4                  # ...and costs more qi
WINDUP_MULT = 0.7               # extra damage per round of wind-up when the art finally lands
WINDUP_INTERRUPT = 0.25         # a blow taking this share of your max HP (or any crit, stun or freeze) breaks the charge
FIT_FLOOR = 0.25                # the worst a missing stat requirement can make an art (a share of its power)
NEEDS_STAT = {"movement": "haste", "body": "fortitude", "support": "spirit"}

# ---------------------------------------------------------------- training: which stats each kind of practice builds (weights sum to 100)
PRACTICE_XP = 0.4               # of a normal training day's xp
MEDITATE_XP = {"spirit": 0.35, "will": 0.15}   # stat xp per meditation day (a `train` day is 1.0 on one stat); scales with intensity like train
PRACTICE_STATS = {
    "Fists": {"might": 35, "fortitude": 35, "poise": 20, "haste": 10},
    "Sword": {"poise": 35, "might": 30, "haste": 20, "fortitude": 15},
    "Blade": {"might": 40, "fortitude": 30, "poise": 15, "will": 15},
    "Dagger": {"haste": 45, "poise": 30, "will": 25},
    "Mace": {"might": 50, "fortitude": 40, "poise": 10},
    "movement": {"haste": 50, "poise": 30, "will": 10, "fortitude": 10},
    "body": {"fortitude": 50, "might": 20, "will": 20, "poise": 10},
    "strike": {"spirit": 45, "will": 25, "might": 15, "poise": 15},
    "support": {"spirit": 50, "will": 30, "fortitude": 20},
    "element": {"spirit": 60, "will": 40},
}
PRACTICE_ALIASES = {"qingong": "movement", "movement": "movement", "body": "body", "strike": "strike", "support": "support"}
TEACH_ROLES = ("instructor", "elder", "disciple", "wandering swordsman", "mercenary", "hidden master")
WILD_KINDS = ["mountain pass", "dense forest", "hidden cave", "ruined temple", "misty valley",
              "old battlefield", "river gorge", "bandit camp", "bamboo forest"]
DIRECTIONS = {"n": (0, -1), "ne": (1, -1), "e": (1, 0), "se": (1, 1), "s": (0, 1), "sw": (-1, 1), "w": (-1, 0), "nw": (-1, -1)}
TIER_SYMBOL = {0: "x", 1: "·", 2: "o", 3: "O", 4: "◉", 5: "★", 6: "▲"}

# ---------------------------------------------------------------- names
SURNAMES = ["Kim", "Lee", "Park", "Choi", "Jang", "Han", "Seo", "Baek", "Hwang", "Moon", "Yoon", "Gu",
            "Ryu", "Namgung", "Jin", "Heo", "Tang", "Cheon", "Shin", "Mok"]
GIVEN = ["Woon", "Hyuk", "Jin", "Seong", "Min", "Yeong", "Geom", "Cheol", "Baek", "Ho", "Seol", "Ran",
         "Mi", "Hwa", "Ryeo", "Sun", "Do", "Gang", "Ha", "Yul"]
PLACE_A = ["Azure", "Crimson", "Jade", "Iron", "White", "Black", "Golden", "Silent", "Misty", "Thunder",
           "Frost", "Willow", "Pine", "Stone", "Crane", "Tiger", "Dragon", "Lotus", "Bamboo", "Moon"]
PLACE_B = {1: ["Hollow", "Bend", "Ford", "Rise", "Nook", "Glen"], 2: ["Village", "Crossing", "Meadow", "Springs", "Terrace"],
           3: ["Market", "Gate", "Bridge", "Landing", "Crossroads"], 4: ["City", "Harbor", "Fortress", "Walls"],
           5: ["Prefecture", "Citadel", "Capital"], 6: ["Mountain Seat", "Peak", "Imperial City"]}
SECT_A = ["Azure Cloud", "Crimson Lotus", "Black Tortoise", "White Tiger", "Heavenly Sword", "Iron Fist",
          "Thousand Peak", "Nine Blossom", "Moonshadow", "Thunder Gate", "Frost Jade", "Blood Moon",
          "Hidden Dragon", "Silent Crane", "Falling Star", "Ten Thousand Pines"]
SECT_B = {"Orthodox": ["Sect", "Pavilion", "Hall", "Academy"], "Unorthodox": ["Clan", "Alliance", "Lodge"],
          "Demonic": ["Cult", "Order", "Palace"]}


# ---- species: people only (beasts keep their own). Visible, unlike constitution. Human is the baseline and adds nothing.
SPECIES_W = {"human": 90.0, "beastkin": 5.0, "spirit_kin": 3.0, "half_blood": 1.9, "dragon_line": 0.1}
SPECIES = {
    "human": {"name": "Human", "mods": {}, "life": 1.0, "cult": 1.0, "lean": [], "social": {}, "kin": 0,
              "desc": "an ordinary human"},
    "beastkin": {"name": "Beastkin", "mods": {"haste": 1, "fortitude": 1, "poise": -1}, "life": 1.15, "cult": 0.95, "lean": ["Wood", "Earth", "Lightning"],
                 "social": {"Orthodox": -6, "Imperial": -4, "Unorthodox": 2}, "kin": 10,
                 "desc": "a beastkin, with the senses and stamina of a fox, tiger, serpent or crane in the blood"},
    "spirit_kin": {"name": "Spirit-kin", "mods": {"spirit": 2, "fortitude": -1}, "life": 1.4, "cult": 1.05, "lean": ["Void", "Ice", "Water"],
                   "social": {"Orthodox": -10, "Imperial": -5, "Demonic": 4}, "kin": 10,
                   "desc": "spirit-kin, born half in the world of yin, pale and slow to age"},
    "half_blood": {"name": "Half-blood", "mods": {"will": 1}, "life": 1.05, "cult": 1.0, "lean": [],
                   "social": {"Orthodox": -3, "Imperial": -2}, "kin": 8,
                   "desc": "a half-blood, of two peoples and fully at home with neither"},
    "dragon_line": {"name": "Dragon-line", "mods": {"might": 1, "fortitude": 1, "spirit": 1, "will": 1}, "life": 1.5, "cult": 1.15, "lean": ["Lightning", "Water", "Fire"],
                    "social": {"Orthodox": 5, "Unorthodox": 5, "Demonic": 5, "Imperial": 5, "Independent": 5}, "kin": 15,
                    "desc": "of the dragon line, an old bloodline that most believe is only legend"},
}
SPECIES_MULT_CAP = 2.5          # species x body x affinity never lifts a total above the existing special-body cap
KIN_VILLAGE_P = 0.05            # chance an ordinary tier-1/2 settlement is a village of a non-human people
KIN_RESIDENT_P = 0.80           # share of a species village's people who are of that species


# ---- the art library, rituals and acquired elements (v2)
ELEM_HOLDABLE = [e for e in ELEMENTS if e not in COMPOUNDS]    # compounds are never held; they unlock from their parents
NPC_ELEM_COUNT = [(1, 93), (2, 6), (3, 1)]                      # ordinary people rarely hold more than one element
NPC_ELEM_COUNT_PROM = [(1, 60), (2, 28), (3, 8), (4, 3), (5, 1)]   # notable people, elders, hidden masters and leaders more often (still capped by capacity)
NPC_RITE_P = 0.35                                                # share of demonic/unorthodox elders and hidden masters who know a dark rite
RITE_TEACH_ATT, RITE_RUMOUR_ATT = 50, 25                         # attitude needed to be taught a rite / to hear a rumour of one
ELEM_CAP_W = [(2, 68.0), (3, 18.0), (4, 8.0), (5, 3.5), (6, 1.5), (7, 0.7), (8, 0.3)]   # how many elements a body can hold; only the Myriad Dao Body holds them all
ELEMENT_ITEMS = {   # name, tier, where the stories say it lies
    "Fire": ("Spirit Flame Ember", 3), "Water": ("Ancient Spring Water", 3), "Wood": ("Heartwood Seed", 3), "Earth": ("Mountain Core Stone", 3),
    "Ice": ("Frost Lotus Heart", 4), "Lightning": ("Thunder-struck Jade", 4), "Void": ("Void Shard", 5),
}
BRIDGE_ITEM = ("Yin-Yang Lotus", 6)       # lets a body hold two opposed elements
GRANT_BASE, GRANT_PER_HELD = 0.85, 0.12
RECIPE_FIND_P = 0.25                      # chance a tomb, vault or master's hoard also holds a scrap of a ritual
OFFER_SIZE = 3


# ---------------------------------------------------------------- pets (tamed beasts)
# grade by bloodline purity: name, power multiplier, the lowest item tier that counts as a proper meal
PET_GRADES = [("Mongrel", 0.7, 1), ("Common", 0.9, 2), ("Fine", 1.15, 3), ("Pure", 1.5, 4), ("Ancient", 2.0, 5), ("Primordial", 2.8, 6)]
PET_BANDS = (20, 40, 60, 80, 95)                # purity below each of these is the grade at that index
PET_SPIRIT_SPECIES = ("spirit fox", "thunder hawk")   # spirit beasts carry thicker blood
PET_DEMONIC_P = {"wolf": 0.35, "boar": 0.20, "wildcat": 0.25, "serpent": 0.50, "bear": 0.15, "tiger": 0.40, "spirit fox": 0.10, "thunder hawk": 0.05}
PET_CRAVE_P = 0.60                              # of the demonic ones, how many will one day want more than meat
PET_FEED_EVERY = 7                              # days a meal lasts
PET_STARVE_AT = 14                              # days unfed: weak and sullen
PET_LEAVE_AT = 28                               # days unfed: it goes back to the wild
PET_CRAVE_AFTER = PET_FEED_EVERY + 3
PET_CRAVE_DAILY = 0.30
PET_TARGET_P = 0.25                             # chance an enemy's blow goes for a companion
PET_LEVEL_CAP = 20
PET_LEVEL_STEP = 0.06
PET_TAME_HP = 0.5                               # a beast must be beaten down to this share of its health before it will listen
PET_TAME_FOOD_BONUS = 0.15
PET_HEAL_DAILY = 0.20
PET_ALIGN = {"sacred": "sacred", "demonic": "demonic"}
PET_EVO_LEVELS = (10, 20)                       # milestones where a pet evolves
PET_EVO_STEP = 0.25                             # each evolution adds this share to its power
PET_HOME_EXTRA = 2                              # pets kept at home on guard, beyond the ones that travel with you
PET_GUARD_K = 1.5                               # how strongly a guard pet cuts the robbery chance (see rules.home_guard_mult)
PET_HANDLER_P = {3: 0.50, 4: 0.60, 5: 0.70, 6: 0.80}      # chance a place of this tier has a beast handler
PET_CUB_PRICE = 450                             # copper for a grade-1 cub; each grade costs PET_PRICE_STEP times the one below
PET_PRICE_STEP = 2.6
PET_CUB_STOCK = 3
PET_CUB_WINDOW = 10                             # days before a handler's stock turns over
PET_CUB_DAYS = 30                               # fed days a cub needs to grow up
PET_PURITY_BAND = [(1, 19), (20, 39), (40, 59), (60, 79), (80, 94), (95, 100)]
PET_SCOUTS = ("wolf", "wildcat", "serpent", "spirit fox", "thunder hawk")
PET_MOUNTS = ("wolf", "boar", "bear", "tiger")
PET_ROLES = ("fighter", "scout", "mount")
PET_ART_GRADE = 3                               # grade at which a pet learns its species' art
PET_ART_EVERY = 3                               # rounds between uses
PET_ART_MULT = 1.3
PET_ARTS = {"wolf": ("Rending Fangs", "bleed"), "boar": ("Tusk Charge", "stun"), "wildcat": ("Shadow Claws", "bleed"),
            "serpent": ("Venom Strike", "poison"), "bear": ("Crushing Maul", "stun"), "tiger": ("Tiger's Leap", "bleed"),
            "spirit fox": ("Foxfire", "burn"), "thunder hawk": ("Thunder Dive", "shock")}
PET_WILD_PENALTY = 0.5                          # taming a beast that is not beaten down is harder by this much
PET_EGG_P = 0.35                                # share of a handler's stock that is eggs
PET_EGG_PRICE = 0.4                             # an egg costs this share of a cub of its grade
PET_EGG_DAYS = 10                               # days for an egg to hatch into a cub
PET_TEACH_BOND = 20                             # bond needed before a pet will learn one of your arts
TAMER_TAME_BONUS = 0.25                         # added to the taming chance at full Taming mastery
TAMER_POWER = 0.15                              # pet power bonus at full Taming mastery
BEASTKIN_TAME_BONUS = 0.10
ENEMY_DUAL_ROLES = ("assassin", "bandit", "mercenary", "wandering swordsman")
ENEMY_DUAL_P = 0.45                             # share of such fighters (with a dagger, sword or blade) who carry a second weapon
ENEMY_DUAL_CATS = ("Dagger", "Sword", "Blade")
ENEMY_OFFHAND_POWER = 0.6                       # the second weapon's power against the first
PURSUIT_DAYS = 4                                # days a determined pursuer keeps after you
PURSUIT_BASE, PURSUIT_SLOPE, PURSUIT_MAX, PURSUIT_LUCK = 0.10, 0.50, 0.85, 0.004     # daily chance to catch up
PURSUIT_MOVED = 0.5                             # chance multiplier once you have left the place you fled from
PURSUIT_HIDDEN = 0.4                            # chance multiplier while you are concealed
PURSUER_ROLES = ("assassin",)

# ---- formation arts: a support art that spends your turn to lay a field over the fight
FIELD_KINDS = ("ward", "focus", "trap")
FIELD_ROUNDS = 3                                # rounds a field lasts, counting the round it is laid
FIELD_WARD_CUT, FIELD_MAX_CUT = 0.30, 0.60      # share of enemy damage turned aside (x art power), and its ceiling
FIELD_FOCUS, FIELD_MAX_FOCUS = 0.25, 0.80       # bonus to your damage and your companions' (x art power), and its ceiling
FIELD_TRAP_SHARE = 0.10                         # trap damage to each attacker, as a share of your max HP (x art power)
FIELD_TRAP_CHANCE = 0.6                         # chance the trap's status takes hold
FIELD_TEXT = {"ward": "a ward field: blows against you are dulled",
              "focus": "a focus field: your strikes and your companions' hit harder",
              "trap": "a trap field: whoever strikes you pays for it"}

# ---- being ambushed: the mirror of your own ambush
AMBUSHED_STRIKE = 0.35          # their opening strike, as a share of YOUR max HP (x a strength factor), unless you spot them in time; never lethal
AMBUSHED_AWARE = (1.5, 0.5)     # your awareness: Will x this + Haste x that, against their Haste + Will, each rolled 0.8-1.2
AMBUSHED_WEAR = 2               # the blow also wears your armour


# ---- the economy (v3.3). 100 copper = 1 silver, 100 silver = 1 gold. A plain tier-1 sword is 3 silver: about six days of day labour.
PRICE_BASE = {"weapon": 300, "armor": 250, "medicine": 125, "breakthrough": 750, "herb": 40, "package": 0, "material": 100, "container": 200, "manual": 550}
PRICE_TIER_STEP = 3.5                                       # each tier of goods costs this many times the one below
RARITY_PRICE = {"common": 1, "uncommon": 3, "rare": 9, "legendary": 30}           # gear and manuals
RARITY_PRICE_GOODS = {"common": 1, "uncommon": 2, "rare": 4, "legendary": 8}      # herbs, pills, materials: the rarer one is better, not a different thing
RARITY_POWER = {"common": 1.0, "uncommon": 1.4, "rare": 2.0, "legendary": 3.0}   # damage of a weapon, poise of armour (rare effects come on top)
REALM_INCOME = 3.0                                          # what a win, a job or a bounty pays grows this much per realm, as the gear you need does
START_PURSE = 100                                           # copper; you begin with a plain sword, not enough for armour, so the first days are work
WAGE_BASE = 50                                              # a day's labour in a hamlet
LIVING_SCALE = 2.5                                          # inns, drinks, healers, libraries, appraisals, bribes, against what they were
LOOT_BASE, PRIZE_BASE, STASH_BASE = 120, 240, 180           # on a fallen outlaw, a won bout, a forgotten stash (copper, realm 0)
FINE_SCALE = 3.0                                            # bounties on your head and the fines that clear them
QUEST_PAY = dict(hunt=1500, camp=2400, pelts=250, fetch=250, fetch_herb=70, deliver=80)   # copper at realm 0: a kill pays most; camp pays per 3 of the band; pelts and fetch per piece
SHOP_RARITY_W = {1: [75, 25, 0, 0], 2: [65, 28, 7, 0], 3: [58, 27, 13, 2], 4: [52, 27, 17, 4], 5: [45, 28, 21, 6], 6: [40, 28, 24, 8]}   # rarity odds on a shelf by town size
DELIVER_PER_UNIT = 8                                        # a parcel pays this much more per unit of distance
SHORT_ERRAND = 20                                           # a parcel to a place this close is the cheapest work there is

# ---- what rarity adds to gear besides numbers (v3.3). Uncommon: one small perk. Rare: a combat effect. Legendary: a rare effect at full strength plus more.
WEAPON_AFFIX = {
    "uncommon": [dict(name="Keen", crit=0.03, short="crits a little more"), dict(name="Piercing", pierce=0.05, short="slips past some armour"),
                 dict(name="Sturdy", dur=1.3, short="lasts longer")],
    "rare": [dict(name="Serrated", fx=("bleed", 0.18), short="often bleeds"), dict(name="Searing", fx=("burn", 0.15), short="may burn"),
             dict(name="Venomed", fx=("poison", 0.15), short="may poison"), dict(name="Stunning", fx=("stun", 0.10), short="may stun"),
             dict(name="Chilling", fx=("freeze", 0.10), short="may freeze"), dict(name="Crackling", fx=("shock", 0.12), short="may shock")],
}
ARMOR_AFFIX = {
    "uncommon": [dict(name="Reinforced", dur=1.3, short="lasts longer"), dict(name="Lined", stun_guard=0.2, short="fewer stuns"),
                 dict(name="Supple", duck=0.04, short="easier ducking")],
    "rare": [dict(name="Warded", resist=0.3, short="resists bleed and poison"), dict(name="Bulwark", crit_guard=0.3, short="fewer enemy crits"),
             dict(name="Focus-woven", qi_save=0.08, short="cheaper qi")],
}
SHIELD_AFFIX = {
    "uncommon": [dict(name="Reinforced", dur=1.3, short="lasts longer"), dict(name="Steady", guard=0.05, short="a slightly better guard")],
    "rare": [dict(name="Steadfast", guard=0.12, short="a better guard"), dict(name="Ironbound", guard=0.06, dur=1.5, short="a better guard, lasts much longer")],
}
LEGENDARY_BOOST = 1.6                                       # a legendary's rare effect is this much stronger
LEGENDARY_WEAPON_EXTRA = dict(crit=0.05, pierce=0.08)       # and it adds these

# ---- legendary weapons carry an element, but only a body that holds it can wake it (v3.3)
ELEM_ADJ = {"Fire": "Blazing", "Water": "Tidal", "Ice": "Frostbound", "Lightning": "Stormforged", "Void": "Hollow", "Wood": "Verdant", "Earth": "Mountain-heavy",
            "Blood": "Crimson", "Venom": "Viperous", "Metal": "Razor-bright", "Bone": "Ossuary", "Dark": "Umbral"}
ELEM_WEAPON_FX = 0.28                                       # chance an awake elemental blade lays its element's status on a plain blow
ELEM_WEAPON_BONUS = 1.2                                     # an awake blade's blows: x1.2, times the element matchup against the foe's own element
ELEM_WEAPON_REJECT = 0.85                                   # the blade of an element opposed to yours is dead weight in your hand
TEACH_BASE = int(1.5 * PRICE_BASE["weapon"] * RARITY_PRICE["uncommon"])    # a teacher's fee for a tier-1 common art: one and a half plain uncommon swords (13 silver 50)

# ---- the longevity pill is a treasure, not a shelf item (v3.3): never in ordinary medicine stock, found only in the richest shops and in guarded caches
LONGEVITY_BASE = 60000                                      # copper for a tier-1 one of goods rarity x1; it is rare at least, so a tier-1 is 24 gold, a legendary 48, and each tier costs 3.5x more
LONGEVITY_DAYS = 730                                        # lifespan a dose adds, times its potency (it used to be 180)
LONGEVITY_SHELF_P = {"treasure_pavilion": 0.10, "auction_house": 0.07, "black_market": 0.07}     # chance a given shop of this kind has one
LONGEVITY_CACHE_P = 0.04                                    # chance a guarded cache holds one

