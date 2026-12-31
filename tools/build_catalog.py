"""Builds murim/catalog.json: the fixed library of arts. Run once (`python tools/build_catalog.py`); the result is committed.
Hand-written signature arts come first; the rest are generated from fixed name stems with a fixed seed, so a name never changes.
Each card: id, name, tier 1-8, rarity, ttype, element, weapon, forbidden, align, sites (where it can turn up), acquire, desc."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from murim.data import WEAPONS  # noqa: E402

ELEMS = [None, "Fire", "Water", "Wood", "Earth", "Ice", "Lightning", "Void", "Blood", "Venom", "Metal", "Bone", "Dark"]
DEMONIC_ELEMS = {"Blood", "Venom", "Dark", "Bone"}
ALL_SITES = ["market", "temple", "cave", "sect", "beast", "master", "tomb", "vault"]


def card(name, ttype, element, tier, rarity, desc, weapon=None, forbidden=False, align=None, sites=None, acquire="manual", recipe=None, formation=None):
    align = align or ("demonic" if forbidden else "unorthodox" if element in DEMONIC_ELEMS else "orthodox")
    if sites is None:
        sites = ["market", "temple", "sect", "master"] if tier <= 3 else ["sect", "master", "cave", "temple"] if tier <= 5 else ["tomb", "vault", "master"]
    return {"name": name, "ttype": ttype, "element": element, "weapon": weapon, "tier": tier, "rarity": rarity, "forbidden": forbidden,
            "align": align, "sites": list(sites), "acquire": {"how": acquire, **({"recipe": recipe} if recipe else {})}, "desc": desc,
            **({"formation": formation} if formation else {})}


H = [
    # ---- Fire: the loudest element
    card("Nine Suns Burning Palm", "strike", "Fire", 3, "rare", "A palm that gathers a small sun in the hand; the first art every Yang Body dreams of."),
    card("Heavenly Scarlet Burst", "strike", "Fire", 4, "rare", "A held breath of fire released in one detonation. It needs a moment to gather."),
    card("Crimson Lotus Cremation", "strike", "Fire", 5, "legendary", "Petals of flame bloom around the target and close. Sects burned its name from their records.", sites=["tomb", "vault"]),
    card("Phoenix Rebirth Flame", "support", "Fire", 6, "legendary", "A phoenix fire that mends flesh and burns away ill. The only healing art Fire ever learned.", sites=["tomb", "vault"], acquire="inheritance"),
    card("Cinder Step Palm", "strike", "Fire", 1, "common", "A village palm art; warm hands and a short temper."),
    # ---- Water
    card("Still Lake Mending Art", "support", "Water", 2, "uncommon", "Calm breathing that draws the body's own water to a wound."),
    card("Nine Rivers Palm", "strike", "Water", 3, "uncommon", "Water that finds every gap; low in force, hard to turn aside."),
    card("Moonwell Restoration", "support", "Water", 5, "rare", "The deepest healing art of the water schools; the moon is its well."),
    card("Tide Drowning Force", "strike", "Water", 6, "rare", "A crushing swell of qi that soaks a foe and leaves them heavy."),
    # ---- Wood
    card("Ancient Bark Shield", "support", "Wood", 2, "uncommon", "Wraps the body in a skin of living wood that soaks blows."),
    card("Green Thorn Palm", "strike", "Wood", 3, "uncommon", "Roots of qi that bind a foe's feet."),
    card("Ten Thousand Leaves Regrowth", "support", "Wood", 5, "rare", "Wounds close like spring; a slow, steady cure."),
    card("World Tree Bulwark", "support", "Wood", 7, "legendary", "A ward of a tree older than the sects. Almost nothing breaks it quickly.", sites=["tomb", "vault"], acquire="inheritance"),
    # ---- Earth
    card("Mountain Pressing Fist", "strike", "Earth", 3, "uncommon", "A fist that lands as if a mountain fell; it staggers more than it wounds."),
    card("Stone Heart Palm", "strike", "Earth", 4, "rare", "Qi packed dense as granite, shaping a palm that cracks guards."),
    card("Earth Dragon Turning", "strike", "Earth", 6, "rare", "The ground itself heaves under the foe's feet."),
    # ---- Ice
    card("Frost Needle Strike", "strike", "Ice", 2, "uncommon", "A single needle of frozen qi, aimed to bite the foe's pace."),
    card("Nine Winters Palm", "strike", "Ice", 4, "rare", "Cold that sinks past armour. One foe, no mercy."),
    card("Absolute Zero Seal", "strike", "Ice", 7, "legendary", "Time itself seems to slow around the target.", sites=["tomb", "vault"]),
    # ---- Lightning
    card("Thunder Step Palm", "strike", "Lightning", 3, "uncommon", "A palm that lands before the thunder does."),
    card("Heavenly Tribulation Fist", "strike", "Lightning", 5, "legendary", "A fragment of tribulation lightning shaped into a blow; those struck are left shaking.", sites=["tomb", "vault"]),
    card("Purple Lightning Cut", "weapon", "Lightning", 4, "rare", "A sword cut wrapped in violet lightning; the flesh shakes after.", weapon="Sword", acquire="manual"),
    # ---- Void
    card("Hollow Breath Palm", "strike", "Void", 3, "rare", "A strike that leaves qi unmoored; the target's well runs thin."),
    card("Void Walker's Steadying", "support", "Void", 4, "rare", "A trained emptiness that steadies the dantian and refills qi."),
    card("Heavenly Nothing", "strike", "Void", 7, "legendary", "A palm toward nowhere, from which nothing comes back.", sites=["tomb", "vault"]),
    # ---- Metal (Earth + Fire)
    card("Iron Rain Needle", "strike", "Metal", 3, "uncommon", "Needles of tempered qi that pass through poise."),
    card("Ten Thousand Blades Return", "strike", "Metal", 5, "rare", "Spears of qi-forged steel that cut as they pierce."),
    card("Golden Edge Sovereign", "strike", "Metal", 7, "legendary", "A blade of pure metal qi; the old sword clans swore it was a myth.", sites=["tomb", "vault"]),
    # ---- Bone (Earth + Blood)
    card("White Bone Splinter", "strike", "Bone", 3, "uncommon", "Splinters of bone-qi that fracture the foe's frame.", align="unorthodox"),
    card("Skeleton Court Decree", "strike", "Bone", 5, "rare", "Commands the very bone of an enemy to turn against them.", align="demonic"),
    # ---- Dark (Void + Blood)
    card("Shadow Opening Strike", "strike", "Dark", 3, "rare", "Strike from the dark and the first blow lands unmeasured."),
    card("Heart-Devil Gaze", "strike", "Dark", 5, "rare", "A look that plants a fear the target cannot fully name.", forbidden=True),
    card("Night Without Dawn", "strike", "Dark", 7, "legendary", "The sun refuses to rise on the struck.", forbidden=True, sites=["tomb", "vault"]),
    # ---- Blood (acquired through ritual)
    card("Blood Boil Palm", "strike", "Blood", 3, "uncommon", "Spill your own blood to hit harder; the closer to death, the wilder the force.", acquire="ritual", recipe="blood_compression", sites=["master"]),
    card("Crimson Frenzy Fist", "strike", "Blood", 4, "rare", "A berserker's art. Pain is the fuel.", acquire="ritual", recipe="blood_compression", sites=["master"]),
    card("Heart-Blood Compression", "strike", "Blood", 5, "rare", "The blood of a hundred, pressed into a single pearl and a single blow.", forbidden=True, acquire="ritual", recipe="blood_compression", sites=["master"]),
    card("Blood Sea Annihilation", "strike", "Blood", 7, "legendary", "A tide of blood that boils the lower realms in their own veins.", forbidden=True, acquire="ritual", recipe="blood_compression", sites=["master"]),
    # ---- Venom (acquired through tempering)
    card("Poison Needle Flick", "strike", "Venom", 2, "uncommon", "A hair-thin dart of venom-qi.", acquire="ritual", recipe="venom_tempering", sites=["master"]),
    card("Ten Thousand Poison Palm", "strike", "Venom", 4, "rare", "A palm slick with a dozen toxins at once.", acquire="ritual", recipe="venom_tempering", sites=["master"]),
    card("Centipede Court Mantra", "strike", "Venom", 6, "rare", "A chant that wakes the venom sleeping in the blood.", forbidden=True, acquire="ritual", recipe="venom_tempering", sites=["master"]),
    # ---- Qi (no element)
    card("Basic Palm Strike", "strike", None, 1, "common", "A plain palm of raw qi; every sect has one."),
    card("Plain Qi Burst", "strike", None, 2, "common", "An unfancy blast of qi that is hard to improve on."),
    card("Heaven Leveling Palm", "strike", None, 4, "rare", "Pure qi, no element, nothing to resist."),
    # ---- weapon arts
    card("Wind Splitting Sword", "weapon", None, 2, "uncommon", "A clean cut that bleeds.", weapon="Sword"),
    card("Heavenly Sword Hall First Form", "weapon", None, 3, "rare", "The first form of an orthodox sword hall; precise and honest.", weapon="Sword", sites=["sect"]),
    card("Nine Swallows Return", "weapon", None, 5, "rare", "Nine cuts from nine angles, the last always reaching.", weapon="Sword"),
    card("Tiger Breaking Blade", "weapon", None, 3, "uncommon", "A heavy descending chop for hard hitters.", weapon="Blade"),
    card("Black Tortoise Cleaver", "weapon", None, 5, "rare", "A cleaver art that stuns what it does not cut.", weapon="Blade", align="unorthodox"),
    card("Viper Tooth Dagger", "weapon", None, 2, "uncommon", "Dagger work that favours poison.", weapon="Dagger", align="unorthodox"),
    card("Shadow Step Dagger", "weapon", None, 4, "rare", "A dagger art taught to assassins; it opens veins.", weapon="Dagger", align="unorthodox"),
    card("Mountain Collapsing Mace", "weapon", None, 3, "uncommon", "The mace art of the old border guard; it stuns.", weapon="Mace"),
    card("Iron Fist of the Nine Provinces", "weapon", None, 4, "rare", "A fist art taught in provincial guard halls.", weapon="Fists"),
    # ---- movement
    card("Cloud Step", "movement", None, 1, "common", "Light feet; the first lesson of any qinggong."),
    card("Swallow Stride", "movement", None, 3, "uncommon", "Skimming the ground the way a swallow skims water."),
    card("Mist Walk Footwork", "movement", None, 4, "rare", "Move through a crowd and leave only a rumour."),
    card("Heavenly Ladder Ascension", "movement", None, 6, "rare", "Climb the air itself a step at a time.", sites=["tomb", "vault"]),
    # ---- body
    card("Iron Cloth", "body", None, 1, "common", "A hardened skin of trained qi."),
    card("Diamond Body", "body", None, 4, "rare", "A body that turns edges aside."),
    card("Turtle Breath", "body", None, 3, "uncommon", "A breathing art that steadies a hard-trained body against deviation."),
    card("Immovable Mountain Frame", "body", None, 6, "rare", "A frame that does not move when pushed.", sites=["tomb", "vault"]),
    # ---- support, no element
    card("Mending Breath", "support", None, 1, "common", "A basic healing breath taught in any village."),
    card("Qi Gathering Method", "support", None, 3, "uncommon", "A method that returns qi to a drained dantian."),
]

# ---- generated cards: fixed name stems per element. A name is built as "<adjective> <noun>".
ADJ = ["Crimson", "Azure", "Silent", "Golden", "Hidden", "Wandering", "Broken", "Rising", "Falling", "Coiled", "Ninefold", "Thousand-Hand",
       "Hollow", "Ancient", "Sovereign", "Frozen", "Burning", "Heavenly", "Nameless", "Twilight", "Iron", "Jade", "Sleeping", "Roaring"]
NOUN = {
    None: ["Palm", "Fist", "Finger", "Burst", "Pulse", "Wave"],
    "Fire": ["Flame Palm", "Cinder Fist", "Ember Burst", "Sun Fist", "Furnace Strike", "Pyre Palm"],
    "Water": ["River Palm", "Tide Strike", "Rain Fist", "Spring Wave", "Mist Palm", "Current Strike"],
    "Wood": ["Root Palm", "Thorn Strike", "Vine Fist", "Bamboo Palm", "Willow Strike", "Bough Fist"],
    "Earth": ["Stone Fist", "Mountain Palm", "Quake Strike", "Clay Palm", "Boulder Fist", "Ridge Strike"],
    "Ice": ["Frost Palm", "Winter Fist", "Snow Strike", "Rime Needle", "Glacier Palm", "Icicle Strike"],
    "Lightning": ["Thunder Palm", "Storm Fist", "Bolt Strike", "Spark Palm", "Tempest Strike", "Flash Fist"],
    "Void": ["Hollow Palm", "Null Fist", "Emptiness Strike", "Silence Palm", "Abyss Strike", "Nothing Fist"],
    "Blood": ["Blood Palm", "Crimson Fist", "Vein Strike", "Pulse Rending", "Sanguine Palm", "Gore Strike"],
    "Venom": ["Viper Palm", "Toxin Needle", "Scorpion Strike", "Spider Fist", "Venom Mist", "Gall Palm"],
    "Metal": ["Steel Palm", "Needle Rain", "Iron Edge", "Bronze Fist", "Blade Wind", "Gold Strike"],
    "Bone": ["Bone Palm", "Marrow Strike", "Rib Fist", "Skull Strike", "Splinter Palm", "Grave Fist"],
    "Dark": ["Shadow Palm", "Night Fist", "Dusk Strike", "Umbral Palm", "Eclipse Strike", "Gloom Fist"],
}
SUPPORT_NOUN = {None: ["Mending Breath", "Healing Method"], "Water": ["Spring Restoration", "Lake Mending", "Dew Recovery"],
                "Wood": ["Regrowth Art", "Greenheart Ward", "Bark Mending"], "Void": ["Emptiness Breath", "Still Mind Method"],
                "Fire": ["Ember Rebirth", "Ashes Return"]}
MOVE_NOUN = ["Shadow Step", "Crane Stride", "Wind Footwork", "Cloud Leap", "Lotus Step", "Whisper Walk", "Reed Glide", "Hawk Flight"]
BODY_NOUN = ["Iron Frame", "Stone Skin", "Bronze Bell Body", "Jade Bone Art", "Tortoise Mantle", "Mountain Core", "Boar Hide Method", "Bear Spine Art"]
WEAPON_NOUN = {"Sword": ["Sword Cut", "Blade Dance", "Sword Rain", "Sword Intent"], "Blade": ["Blade Chop", "Cleaving Art", "Saber Storm", "Broad Cut"],
               "Dagger": ["Dagger Dance", "Needle Cut", "Fang Thrust", "Shadow Stab"], "Mace": ["Mace Breaker", "Hammer Fall", "Club Quake", "Iron Knock"],
               "Fists": ["Fist Barrage", "Iron Knuckle", "Tiger Fist", "Fist Intent"]}
RARITY_BY_TIER = {1: ("common", "common", "uncommon"), 2: ("common", "uncommon", "uncommon"), 3: ("uncommon", "uncommon", "rare"), 4: ("uncommon", "rare", "rare"),
                  5: ("rare", "rare", "legendary"), 6: ("rare", "rare", "legendary"), 7: ("rare", "legendary", "legendary"), 8: ("legendary", "legendary", "legendary")}
FLAVOUR = ["Taught in the back halls of a small school.", "Copied out by a wandering scholar and sold to anyone who asked.",
           "A veteran's art, worn smooth by use.", "Said to have been left by a master who never took a disciple.",
           "A rough art with a very good second half.", "Passed down in one family for four generations.",
           "Recorded on a scroll found in a flooded cave.", "A once-famous art that fell out of fashion."]


def generated():
    r = random.Random(20260101)
    used = {c["name"] for c in H}
    out = []

    def name_for(nouns):
        for _ in range(500):
            n = f"{r.choice(ADJ)} {r.choice(nouns)}"
            if n not in used:
                used.add(n)
                return n
        raise RuntimeError("out of names")

    def rar(tier):
        return r.choice(RARITY_BY_TIER[tier])

    def desc(element, ttype, tier):
        return (f"{r.choice(FLAVOUR)} A tier-{tier} {'qi' if not element else element.lower()} {ttype} art.")

    for e in ELEMS:
        for tier in range(1 if e in (None, "Fire", "Water", "Wood", "Earth", "Ice", "Lightning") else 2, 9):
            if e == "Void" and tier < 2:
                continue
            for _ in range(2):
                forb = e in ("Blood", "Dark") and tier >= 4 and r.random() < 0.35
                acquire, recipe = ("ritual", "blood_compression") if e == "Blood" else ("ritual", "venom_tempering") if e == "Venom" else ("manual", None)
                sites = ["master"] if acquire == "ritual" else None
                if acquire == "manual" and tier >= 6:
                    acquire = "inheritance" if r.random() < 0.4 else "manual"
                out.append(card(name_for(NOUN[e]), "strike", e, tier, rar(tier), desc(e, "strike", tier), forbidden=forb, acquire=acquire, recipe=recipe, sites=sites))
    for w in WEAPONS:
        for tier in range(1, 9):
            out.append(card(name_for(WEAPON_NOUN[w]), "weapon", None, tier, rar(tier), desc(None, f"{w.lower()}", tier), weapon=w))
    for e, nouns in SUPPORT_NOUN.items():
        for tier in range(1 if e != "Fire" else 5, 9):
            out.append(card(name_for(nouns), "support", e, tier, rar(tier), desc(e, "support", tier)))
    for tier in range(1, 9):
        for _ in range(2):
            out.append(card(name_for(MOVE_NOUN), "movement", None, tier, rar(tier), desc(None, "movement", tier)))
            out.append(card(name_for(BODY_NOUN), "body", None, tier, rar(tier), desc(None, "body", tier)))
    return out


# ---- rites: every ritual art and every signature art of tier 3+ has its own rite; the higher the tier, the more it asks and the likelier it fails.
PLACES = {"Fire": ["hidden cave"], "Water": ["ancient spring"], "Wood": ["ancient spring", "hidden cave"], "Earth": ["hidden cave"], "Ice": ["hidden cave"],
          "Lightning": ["ruined temple", "hidden cave"], "Void": ["ruined temple"], "Metal": ["hidden cave"], "Bone": ["ruined temple"], "Dark": ["hidden cave", "ruined temple"],
          "Blood": ["ruined temple"], "Venom": ["hidden cave"]}
POOL = {   # requirement kinds an element's rites may ask for, in rough order of how much they suit the element (the first is always asked)
    "Blood": ["human_kills", "essence", "higher_kills", "hp_cost"], "Venom": ["poisoned", "herb", "beast_kills", "hp_cost"],
    "Fire": ["core", "hp_cost", "place", "herb", "silver"], "Water": ["place", "herb", "silver", "core"], "Wood": ["herb", "core", "place", "silver"],
    "Earth": ["weapon", "place", "hp_cost", "core", "silver"], "Ice": ["place", "hp_cost", "core", "herb"],
    "Lightning": ["core", "hp_cost", "higher_kills", "place"], "Void": ["silver", "place", "hp_cost", "higher_kills"],
    "Metal": ["weapon", "silver", "core", "beast_kills"], "Bone": ["beast_kills", "human_kills", "hp_cost", "place"],
    "Dark": ["human_kills", "higher_kills", "place", "hp_cost"], None: ["silver", "herb", "beast_kills", "weapon", "place"],
}
HEAVY = {"Blood": 1.0, "Dark": 0.8, "Bone": 0.4, "Venom": 0.3}      # hidden sin per tier point, by element


def scale(base, tier, k):
    return max(1, int(round(base * k ** (tier - 3))))


def amount(kind, t, el, r):
    if kind == "human_kills":
        return max(100, scale(100, t, 1.35)) if el == "Blood" else scale(40, t, 1.35)
    if kind == "essence":
        return scale(60, t, 1.35)
    return {"beast_kills": scale(15, t, 1.4), "poisoned": scale(8, t, 1.3), "herb": scale(4, t, 1.35), "core": 1 + (t - 3) // 2 if t > 2 else 1,
            "silver": int(40 * 2.4 ** (t - 1)), "weapon": max(1, t - 1), "hp_cost": round(min(0.8, 0.25 + 0.05 * (t - 3)), 2),
            "higher_kills": scale(5, t, 1.3)}.get(kind, 1)


def make_rite(c):
    t, el = c["tier"], c["element"]
    r = random.Random("rite:" + c["name"])
    pool = POOL.get(el if c["ttype"] in ("strike", "support") else None, POOL[None])
    n = min(len(pool), 2 + (t >= 5) + (t >= 7))
    kinds = [pool[0]] + r.sample(pool[1:], n - 1)
    needs = {}
    for k in kinds:
        if k == "place":
            needs[k] = r.choice(PLACES.get(el, ["hidden cave", "ruined temple", "ancient spring"]))
        elif k == "weapon":
            needs[k] = max(1, t - 1)                       # sacrifice a weapon of at least this tier
        elif k == "core":
            needs[k] = {"element": el if el in ("Fire", "Water", "Wood", "Earth", "Ice", "Lightning", "Void") else None, "n": amount("core", t, el, r)}
        elif k == "herb":
            needs[k] = {"n": amount("herb", t, el, r), "rarity": 0 if t < 4 else 2 if t < 7 else 3}
        elif k == "higher_kills":
            needs[k] = {"n": amount(k, t, el, r), "realm": max(0, (t - 1) // 2)}
        else:
            needs[k] = amount(k, t, el, r)
    return {"name": f"Rite of the {c['name']}", "needs": needs, "fail": round(min(0.55, 0.03 + 0.06 * (t - 1)), 2), "days": 1 + t,
            "sin": round(HEAVY.get(el, 0.0) * t, 1), "bounty": el in ("Blood", "Dark") and "human_kills" in needs}


def form(name, kind, element, tier, rarity, desc, **kw):
    return card(name, "support", element, tier, rarity, desc, formation=kind, **kw)


FORM = [
    # ---- ward fields: blows against you are dulled
    form("Village Ward Charm", "ward", None, 1, "common", "Paper talismans and a ring of salt; the plain protection every hamlet elder knows.", sites=["market", "temple", "sect", "master"]),
    form("Willow Veil Array", "ward", "Wood", 2, "uncommon", "Hanging boughs that bend each blow aside.", sites=["market", "temple", "sect", "master"]),
    form("Mountain Seal Array", "ward", "Earth", 2, "uncommon", "Seals set in the ground until the field stands like a hill around you.", sites=["market", "temple", "sect", "master"]),
    form("Iron Gate Formation", "ward", "Metal", 3, "rare", "A gate of qi-forged iron that closes around the one who raised it.", sites=["sect", "master", "cave", "temple"]),
    form("Still Water Mirror Array", "ward", "Water", 4, "rare", "A pool of calm that throws the force of a blow back into the air.", sites=["sect", "master", "cave", "temple"]),
    form("Frost Wall Formation", "ward", "Ice", 5, "rare", "A rime wall that thickens under every strike.", sites=["sect", "master", "cave", "temple"]),
    form("Heavenly Void Canopy", "ward", "Void", 7, "legendary", "A sky of emptiness over the caster. Nothing aimed at them arrives whole.", sites=["tomb", "vault", "master"]),
    # ---- focus fields: your strikes and your companions' hit harder
    form("Single Heart Array", "focus", None, 2, "uncommon", "A breathing circle that gathers every scattered intent into one.", sites=["market", "temple", "sect", "master"]),
    form("Rising Sun Focus Array", "focus", "Fire", 3, "rare", "Warm, bright qi that sharpens every blow within the circle.", sites=["sect", "master", "cave", "temple"]),
    form("Storm Gathering Formation", "focus", "Lightning", 4, "rare", "Static builds in the air until each strike carries a little thunder.", sites=["sect", "master", "cave", "temple"]),
    form("Bloodtide Frenzy Array", "focus", "Blood", 4, "rare", "A ring drawn in blood that feeds the fighter's fury. Orthodox sects forbid it.", sites=["cave", "master", "tomb"]),
    form("Starfall Convergence", "focus", "Void", 6, "legendary", "The stars are asked to lean on one fist. Rarely, they agree.", sites=["tomb", "vault", "master"]),
    # ---- trap fields: whoever strikes you pays
    form("Hidden Thorn Snares", "trap", None, 1, "common", "Wire, bent saplings and patience; a hunter's trick turned on men.", sites=["market", "temple", "sect", "master"]),
    form("Ember Mine Array", "trap", "Fire", 3, "rare", "Coals buried in a circle that burst under the first heavy footstep.", sites=["sect", "master", "cave", "temple"]),
    form("Venom Thread Net", "trap", "Venom", 3, "uncommon", "Fine threads steeped in poison that sting those who cross them.", sites=["market", "sect", "master", "cave"]),
    form("Earth Dragon Snare", "trap", "Earth", 4, "uncommon", "The ground itself turns, and a heel catches in stone.", sites=["sect", "master", "cave", "temple"]),
    form("Frozen Pit Formation", "trap", "Ice", 4, "rare", "A pit of black ice that opens beneath an overextended step.", sites=["sect", "master", "cave", "temple"]),
    form("Lightning Cage Formation", "trap", "Lightning", 5, "rare", "Rods of qi that close into a cage the moment a blade enters it.", sites=["sect", "master", "cave", "temple"]),
    form("Bone Garden Array", "trap", "Bone", 5, "rare", "Ribs and teeth planted like flowers; they grab what they can.", sites=["cave", "master", "tomb"]),
    form("Nine Hells Trap Formation", "trap", "Dark", 6, "legendary", "A field of shadow that takes something from every attacker.", sites=["tomb", "vault", "master"]),
]


def build():
    cards = H + generated() + FORM
    for i, c in enumerate(cards):
        c["id"] = f"art_{i:03d}"
    nsig = len(H)
    for i, c in enumerate(cards):
        if c["acquire"]["how"] == "ritual" or (i < nsig and c["tier"] >= 3):
            c["rite"] = make_rite(c)
        c["acquire"].pop("recipe", None)
    names = [c["name"] for c in cards]
    assert len(names) == len(set(names)), "duplicate names"
    return cards


if __name__ == "__main__":
    cards = build()
    out = Path(__file__).resolve().parent.parent / "murim" / "catalog.json"
    out.write_text(json.dumps(cards, indent=1, ensure_ascii=False) + "\n")
    print(len(cards), "arts written to", out)
