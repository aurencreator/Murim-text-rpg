"""Pure formulas. No state, no I/O, no printing."""
import math
from .data import *


def realm_mult(realm: int, layer: int) -> float:
    return REALM_MULT[realm] * LAYER_MULT[layer]


def pool_cap(realm: int, layer: int) -> float:
    """Total the six stats may reach: each of the 4 layers unlocks a quarter of the realm's extra room."""
    lo = START_POOL if realm == 0 else STAT_POOL[realm - 1]
    return lo + (STAT_POOL[realm] - lo) * (layer + 1) / 4


def stat_cap(realm: int, layer: int) -> int:
    return int(pool_cap(realm, layer) * STAT_SINGLE_SHARE)


def stat_room(stats: dict, realm: int, layer: int, stat: str) -> float:
    """How many more points this stat can take right now (0 = at a limit)."""
    return max(0.0, min(pool_cap(realm, layer) - sum(stats[k] for k in STATS), stat_cap(realm, layer) - stats[stat]))


def xp_scale(realm: int) -> float:
    """Higher realms need more raw effort per point, so each realm's pool takes a few years to fill."""
    return 1.5 ** realm


def qi_cost(realm: int) -> int:
    return int(3 * TIER_SCALE[realm])


def tech_power(realm: int) -> float:
    return 3.0 * TIER_SCALE[realm]


def roll_start_stats(r) -> dict:
    """Random starting stats: a total in START_TOTAL spread over the six stats, each between START_STAT_MIN and START_STAT_MAX."""
    stats = {k: START_STAT_MIN for k in STATS}
    for _ in range(r.randint(*START_TOTAL) - START_STAT_MIN * len(STATS)):
        stats[r.choice([k for k in STATS if stats[k] < START_STAT_MAX])] += 1
    return stats


def stat_need(base: int) -> float:
    """Training xp needed to raise a base stat from `base` to `base+1`."""
    return 10 + 4 * max(0, base - 5) ** 1.25


def mastery_frac(points: float) -> float:
    """Logarithmic mastery 0..1; ~14 years of daily practice to reach ~0.8."""
    return min(1.0, math.log1p(max(0.0, points) / 60) / math.log1p(20000 / 60))


def vary(base: float, mastery: float, rng) -> float:
    """Damage roll: spread shrinks with mastery; at mastery 1.0 you always hit the maximum."""
    spread = 0.6 * (1 - mastery)
    return rng.uniform(base * (1 - spread), base)


def damage_range(base: float, mastery: float):
    """(min, max) of a damage roll: the floor rises with mastery; at 100% mastery min == max."""
    return base * (1 - 0.6 * (1 - mastery)), base


def aging_factor(age_days: float, lifespan_days: float, realm: int) -> float:
    """Gentle physical decline in the last 12% of life; high realms are immune."""
    if realm >= 3 or lifespan_days <= 0:
        return 1.0
    left = max(0.0, (lifespan_days - age_days) / lifespan_days)
    return 1.0 if left >= 0.12 else 0.75 + 0.25 * (left / 0.12)


def derived(sb: dict, *, haste_penalty=0.0, aging=1.0, armor=0.0, injured=False) -> dict:
    """Effective combat numbers from a stat block {stats, realm, layer, inner_qi}."""
    m = realm_mult(sb["realm"], sb["layer"])
    d = {k: sb["stats"][k] * m for k in STATS}
    d["might"] *= aging
    d["fortitude"] *= aging
    d["haste"] *= aging * (1 - haste_penalty)
    d["max_hp"] = max(1, int(d["fortitude"] * 12 * (0.7 if injured else 1.0)))
    d["max_qi"] = int(sb["inner_qi"] * 8 * TIER_SCALE[sb["realm"]])
    d["total"] = sum(d[k] for k in STATS)
    d["poise_total"] = d["poise"] + int(d["fortitude"] // 5) + armor
    d["carry"] = d["fortitude"] * 5.0
    d["mult"] = m
    return d


def weapon_power(tier: int, rarity: str) -> float:
    return 3.0 * TIER_SCALE[tier - 1] * RARITY_POWER[rarity]


def armor_power(tier: int, rarity: str) -> float:
    return 1.5 * TIER_SCALE[tier - 1] * RARITY_POWER[rarity]


def weapon_base_of(name: str):
    """Which named weapon (Stiletto, Jian...) a name describes, for old saves; None if it names none."""
    for b in sorted(WEAPON_TRAITS, key=len, reverse=True):
        if b in name:
            return b
    return None


def armor_class_of(name: str):
    """Which kind of armour a name describes (for old saves and crafted gear), or None."""
    for k, c in ARMOR_CLASSES.items():
        if c["noun"] in name:
            return k
    words = name.replace("-", " ").split()
    for w, k in ARMOR_NOUN_CLASS.items():
        if w in words:
            return k
    return None


def item_value(kind: str, tier: int, rarity: str) -> int:
    table = RARITY_PRICE if kind in ("weapon", "armor", "manual", "container") else RARITY_PRICE_GOODS
    return int(PRICE_BASE[kind] * PRICE_TIER_STEP ** (tier - 1) * table[rarity])


def income_scale(realm: int) -> float:
    """What a job, a win or a bounty pays at this realm, against realm 0."""
    return REALM_INCOME ** realm


def home_rob_chance(wealth: float, days: float) -> float:
    """Chance your house was robbed while you were away: tiny for a poor household, rising with wealth, over the days you were gone."""
    per_day = max(0.0, min(HOME_ROB_CAP, HOME_ROB_BASE + HOME_ROB_PER_COPPER * wealth))
    return 1 - (1 - per_day) ** max(0, days)


def chain_chance(haste_me: float, haste_them: float, destiny_me: float = 10, destiny_them: float = 10) -> float:
    """Chance a blow chains into another: your Haste against theirs, nudged by luck (equal Haste is about 18%, double about 38%)."""
    share = haste_me / max(1e-9, haste_me + haste_them)
    return max(0.0, min(CHAIN_CAP, (share - CHAIN_BASE_SHARE) * CHAIN_SLOPE + (destiny_me - destiny_them) * CHAIN_LUCK))


def slip_chance(haste_me: float, haste_them: float, destiny_me: float = 10, destiny_them: float = 10) -> float:
    """Chance you are simply not where a physical blow lands: Haste against their Haste, nudged by luck (equal Haste about 5%, cap 25%)."""
    share = haste_me / max(1e-9, haste_me + haste_them)
    return max(0.0, min(SLIP_CAP, (share - SLIP_BASE_SHARE) * SLIP_SLOPE + (destiny_me - destiny_them) * SLIP_LUCK))


def guard_of(it: dict) -> float:
    """How good a weapon or shield is as a guard (0 = none)."""
    if it["kind"] == "armor":
        return SHIELD_CLASSES.get(it.get("armor_class"), {}).get("guard", 0.0) + (it.get("affix") or {}).get("guard", 0.0)
    wt = WEAPON_TRAITS.get(it.get("base"))
    return wt.get("guard", 0.0) if wt else 0.0


def parry_chance(guard: float, mastery: float, poise: float, attack: float) -> float:
    """Chance a defending guard turns a physical blow aside: better guard, mastery and Poise (against the blow's strength) help."""
    return max(0.0, min(PARRY_CAP, guard * (0.3 + 0.4 * mastery) * (0.6 + 0.8 * poise / max(1e-9, poise + attack))))


def hands_of(it: dict) -> int:
    """1 for a weapon one hand can hold, 2 for the heavy ones (maces, broadblades...)."""
    wt = WEAPON_TRAITS.get(it.get("base"))
    if wt is not None:
        return wt.get("hands", 1)
    return 2 if it.get("category") == "Mace" else 1


def wield_over(load: float, might: float):
    """(load / capacity, clumsiness 0..1). Clumsiness is 0 up to your capacity and 1 at WIELD_HARD_LIMIT times it."""
    ratio = load / max(0.1, WIELD_CAP_PER_MIGHT * might)
    return ratio, max(0.0, min(1.0, (ratio - 1.0) / (WIELD_HARD_LIMIT - 1.0)))


def melee_stat(d: dict, cat) -> float:
    """The stat behind a weapon's blow: a mix by weapon type (a mace is all Might, a dagger leans on Haste). Band synergy ('melee_mult')
    scales the shares other than Might, since Might itself is scaled directly."""
    mult = d.get("melee_mult", 1.0)
    return sum(wt * d[k] * (1.0 if k == "might" else mult) for k, wt in WEAPON_DMG_STATS.get(cat, {"might": 1.0}).items())


def melee_note(cat) -> str:
    shares = WEAPON_DMG_STATS.get(cat, {"might": 1.0})
    if len(shares) == 1:
        return f"damage from {next(iter(shares)).title()}"
    return "damage from " + ", ".join(f"{k.title()} {wt * 100:.0f}%" for k, wt in sorted(shares.items(), key=lambda x: -x[1]))


def physical_hit(att: dict, att_power: float, att_mastery: float, rng, cat=None) -> float:
    stat = melee_stat(att, cat) if cat else att["might"]
    return vary(stat * 2 + att_power, att_mastery, rng)


def technique_hit(att: dict, realm_idx: int, mastery: float, elem_mult: float, rng) -> float:
    power = tech_power(realm_idx)
    return vary((att["spirit"] * 2.5 + power) * elem_mult, mastery, rng)


def elem_matchup(att_elem, def_elem) -> float:
    if not att_elem or not def_elem:
        return 1.0
    if def_elem in ELEM_BEATS.get(att_elem, ()):
        return 1.3
    if att_elem in ELEM_BEATS.get(def_elem, ()):
        return 0.75
    return 1.1 if att_elem == "Void" and def_elem != "Void" else 1.0


def is_affine(aff, elem) -> bool:
    """Your own element, or a compound whose two parent elements you both hold (Metal = Earth + Fire)."""
    if elem in aff:
        return True
    par = COMPOUNDS.get(elem)
    return bool(par) and all(x in aff for x in par)


def affinity_mult(aff, elem) -> float:
    """Technique damage: boosted for an affine element, reduced for any other element. Non-elemental arts are unaffected."""
    if not elem or elem not in ELEMENTS:
        return 1.0
    if is_affine(aff, elem):
        return AFF_DMG
    return OPP_DMG if OPPOSED.get(elem) in aff else NONAFF_DMG


def affinity_cost(aff, elem) -> float:
    if not elem or elem not in ELEMENTS:
        return 1.0
    if is_affine(aff, elem):
        return AFF_COST
    return OPP_COST if OPPOSED.get(elem) in aff else NONAFF_COST


def _con_weight(k, wr, wd):
    """Odds of one special body: its alignment's weight (neutral bodies get a flat 1) times its rarity tier (60/30/10)."""
    c = CONSTITUTIONS[k]
    a = {"righteous": wr, "demonic": wd}.get(c["align"], 1.0)
    return a * CON_RARITY_W[c.get("rar", 2)]


def roll_npc_constitution(rng, allegiance, chance):
    """A special body for a person in the world, or None. Righteous bodies favour orthodox lands, demonic ones demonic sects."""
    if rng.random() >= chance:
        return None
    wr, wd = {"Orthodox": (3.0, 0.3), "Demonic": (0.3, 3.0)}.get(allegiance, (1.0, 1.5))
    return rng.choices(SPECIAL_CONS, [_con_weight(k, wr, wd) for k in SPECIAL_CONS])[0]


def roll_species(rng):
    """People's species. Always call with a private stream so the world's own dice are untouched."""
    return rng.choices(list(SPECIES_W), list(SPECIES_W.values()))[0]


def species_of(who):
    """Species key of a player dict or an NPC dict (older saves and humans carry none)."""
    return who.get("species") or "human"


def roll_elem_cap(rng, con=None):
    """How many elements this body can ever hold. Two is the norm; the Myriad Dao Body holds every one."""
    if con and con.get("cap_all"):
        return len(ELEM_HOLDABLE)
    return rng.choices([c for c, _ in ELEM_CAP_W], [w for _, w in ELEM_CAP_W])[0]


def npc_elements(rng, elem, cap, prominent, allegiance, species="human", myriad=False):
    """The elements an NPC holds: the same limits as a player (capacity, no opposed pairs unless Myriad), just fewer of them."""
    table = NPC_ELEM_COUNT_PROM if (prominent or myriad) else NPC_ELEM_COUNT
    n = min(cap, rng.choices([c for c, _ in table], [w for _, w in table])[0])
    if elem not in ELEM_HOLDABLE:
        return []                                            # people with no qi element (farmers and the like) hold none
    held = [elem]
    lean = SPECIES[species]["lean"]
    pool = {e: w * (3 if e in lean else 1) for e, w in AFFINITY_W.items()}
    if allegiance in ("Unorthodox", "Demonic"):
        pool.update({"Blood": 2, "Venom": 2})
    while len(held) < n:
        cand = {e: w for e, w in pool.items() if e not in held and (myriad or not any(OPPOSED.get(h) == e for h in held))}
        if not cand:
            break
        held.append(rng.choices(list(cand), list(cand.values()))[0])
    return held


def usable_elements(held):
    """What an NPC (or player) can wield: what they hold plus every compound whose parents they hold."""
    return list(held) + [c for c, (a, b) in COMPOUNDS.items() if a in held and b in held and c not in held]


def elem_cap(p):
    """A player's element capacity (older saves: whatever they already hold, at least two)."""
    return p.get("elem_cap") or max(2, len(p.get("affinity", [])))


def roll_affinity(rng, con_elem=None, species="human", cap=99):
    n = min(cap, rng.choices([c for c, _ in AFFINITY_COUNT], [w for _, w in AFFINITY_COUNT])[0])
    out = [con_elem] if con_elem in ELEMENTS else []
    lean = SPECIES[species]["lean"]
    pool = {e: w * (3 if e in lean else 1) for e, w in AFFINITY_W.items() if e not in out}
    while len(out) < n and pool:
        e = rng.choices(list(pool), list(pool.values()))[0]
        out.append(e)
        pool.pop(e)
    return out


def special_odds(virtue, sin):
    """Chance of a special constitution, and the weight each alignment gets. 2% neutral, up to 5% at an extreme."""
    p = 0.02 + 0.03 * max(virtue, sin) / 100
    wr = max(0.05, 1 + 3 * virtue / 100 - 0.95 * sin / 100)
    wd = max(0.05, 1 + 3 * sin / 100 - 0.95 * virtue / 100)
    return p, wr, wd


def roll_constitution(rng, virtue=0.0, sin=0.0):
    p, wr, wd = special_odds(virtue, sin)
    if rng.random() < p:
        keys = SPECIAL_CONS
        return rng.choices(keys, [_con_weight(k, wr, wd) for k in keys])[0]
    ords = [k for k, c in CONSTITUTIONS.items() if not c.get("special")]
    return rng.choices(ords, [CONSTITUTIONS[k]["w"] for k in ords])[0]


def mitigate(amount: float, mitigation: float) -> int:
    return int(max(1, amount - mitigation))          # hard floor: a hit always scratches


def crit_chance(will_a: float, will_d: float) -> float:
    return 0.05 + 0.25 * will_a / max(1e-9, will_a + will_d)


def evasion_chance(h_a, w_a, d_a, h_b, w_b, d_b) -> float:
    """Chance that A ducks B's attack. Evasion score = Haste*0.6 + Will*0.4 (effective); Destiny is luck."""
    ea, eb = h_a * 0.6 + w_a * 0.4, h_b * 0.6 + w_b * 0.4
    return max(0.05, min(0.85, 0.15 + 0.65 * ea / max(1e-9, ea + eb) + (d_a - d_b) * 0.004))


FLEE_WILL_SHARE = 0.4            # running away is mostly speed: Haste counts for the rest


def flee_chance(will_p: float, will_e: float, haste_p=None, haste_e=None) -> float:
    """Chance to break away: nerve (Will) and speed (Haste), you against them. Without Haste figures it is Will alone."""
    if haste_p is None or haste_e is None:
        sp, se = will_p, will_e
    else:
        sp = FLEE_WILL_SHARE * will_p + (1 - FLEE_WILL_SHARE) * haste_p
        se = FLEE_WILL_SHARE * will_e + (1 - FLEE_WILL_SHARE) * haste_e
    return min(0.9, max(0.1, 0.5 + 0.4 * (sp - se) / max(1e-9, sp + se)))


def carry_penalty(weight: float, cap: float) -> float:
    """Temporary haste penalty (never touches the base stat)."""
    half = cap * 0.5
    if weight <= half:
        return 0.0
    return min(0.6, 0.5 * (weight - half) / max(1e-9, half))


def travel_days(dist_km: float, haste_eff_ratio: float) -> int:
    speed = KM_PER_DAY * min(3.0, max(0.5, haste_eff_ratio) ** 0.3)
    return max(1, math.ceil(dist_km / speed))


def roll_lifespan_years(rng, fortitude: int, destiny: int, con_bonus: int) -> int:
    years = rng.randint(58, 85) + con_bonus + round((destiny - 10) * 0.3) + (fortitude - 5)
    return max(55, years)


def attitude_state(score: float) -> str:
    for cap, name in ATTITUDE_STATES:
        if score < cap:
            return name
    return "Sworn"


def table(header, rows, right=()):
    """Aligned columns with no borders. Columns listed in `right` are right-aligned (numbers); the last column is never padded."""
    allr = ([[str(h) for h in header]] if header else []) + [[str(c) for c in r] for r in rows]
    if not allr:
        return ""
    n = len(allr[0])
    w = [max(len(r[i]) for r in allr) for i in range(n)]
    out = []
    for r in allr:
        cells = [c if i == n - 1 else (c.rjust(w[i]) if i in right else c.ljust(w[i])) for i, c in enumerate(r)]
        out.append("  ".join(cells).rstrip())
    return "\n".join(out)


def money_str(copper: int) -> str:
    g, rem = divmod(int(copper), 10000)
    s, c = divmod(rem, 100)
    parts = [f"{g}g" if g else "", f"{s}s" if s else "", f"{c}c" if c or not (g or s) else ""]
    return " ".join(p for p in parts if p)


def max_durability(tier: int, rarity: str) -> int:
    return int(round(DUR_BASE * (1 + 0.2 * (tier - 1)) * RARITY_MULT[rarity]))


def shelf_days(kind: str, rarity: str, part=None):
    """Days until an item rots (herb, gall) or disperses (pills). None = never."""
    if kind == "herb":
        return int(HERB_SHELF * RARITY_MULT[rarity])
    if kind == "material":
        if part == "meat":
            return max(2, int(MEAT_SHELF * RARITY_MULT[rarity]))
        return int(GALL_SHELF * RARITY_MULT[rarity]) if part == "gall" else None
    if kind == "medicine":
        return int(PILL_SHELF * RARITY_MULT[rarity])
    if kind == "breakthrough":
        return int(PILL_SHELF * 2 * RARITY_MULT[rarity])
    return None


# ---------------------------------------------------------------- pets
def pet_purity(rng, beast_realm: int, layer: int, species: str) -> int:
    """How close to the original bloodline: wilder ground and higher realms carry purer blood; spirit beasts more so."""
    v = rng.uniform(10, 60) + 15 * beast_realm + 3 * layer + (10 if species in PET_SPIRIT_SPECIES else 0)
    return int(max(1, min(100, v)))


def pet_grade_of(purity: int) -> int:
    """Grade 1 (Mongrel) to 6 (Primordial)."""
    return 1 + sum(1 for b in PET_BANDS if purity >= b)


def pet_slots(realm: int, taming: float = 0.0) -> int:
    """How many beasts you can lead at your realm; a practised beast tamer leads one more at 40% mastery and another at 75%."""
    return (1 if realm < 2 else 2 if realm < 4 else 3) + (1 if taming >= 0.40 else 0) + (1 if taming >= 0.75 else 0)


def pet_hunger(pet: dict, day: int) -> int:
    return max(0, day - pet.get("fed", day))


def pet_hunger_word(days: int) -> str:
    return "fed" if days <= PET_FEED_EVERY else "hungry" if days < PET_STARVE_AT else "starving"


def pet_power(pet: dict, day: int) -> float:
    """How hard a pet hits and how tough it is: grade, level and bond lift it, hunger drags it down."""
    days = pet_hunger(pet, day)
    hunger = 1.0 if days <= PET_FEED_EVERY else 0.8 if days < PET_STARVE_AT else 0.55
    bond = 0.85 + 0.15 * min(1.0, pet.get("bond", 0) / 20.0)
    grown = (0.5 + 0.5 * min(1.0, pet.get("growth", 0) / PET_CUB_DAYS)) if pet.get("cub") else 1.0
    if pet.get("egg"):
        return 0.0
    return PET_GRADES[pet["grade"] - 1][1] * (1 + PET_LEVEL_STEP * pet.get("level", 1)) * (1 + PET_EVO_STEP * pet.get("evo", 0)) * bond * hunger * grown


def pet_level_xp(level: int) -> int:
    return 10 * level


def tame_chance(will: float, spirit: float, beast_will: float, hp_frac: float, destiny: int, fed: bool) -> float:
    """Will and Spirit against the beast's own will, easier the more it is beaten down, nudged by luck and a proper meal."""
    mine = will * 0.6 + spirit * 0.4
    ratio = mine / max(1e-9, mine + beast_will)
    ch = ratio * 0.9 * (1.4 - hp_frac) + 0.003 * destiny + (PET_TAME_FOOD_BONUS if fed else 0.0)
    return max(0.05, min(0.90, ch))


def home_guard_mult(pets, day: int) -> float:
    """Chance multiplier for a robbery: every pet on guard that is fed and on its feet cuts it, the stronger the pet the more."""
    m = 1.0
    for x in pets:
        if x.get("post") == "home" and not x.get("downed") and pet_hunger(x, day) < PET_STARVE_AT:
            m *= 1.0 / (1.0 + PET_GUARD_K * pet_power(x, day))
    return m


def pet_price(grade: int) -> int:
    return int(PET_CUB_PRICE * PET_PRICE_STEP ** (grade - 1))


def pet_ready(pet: dict, day: int) -> bool:
    """A pet that can do its job right now: grown, on its feet, travelling with you and not starving."""
    return not (pet.get("egg") or pet.get("cub") or pet.get("downed") or pet.get("post")) and pet_hunger(pet, day) < PET_STARVE_AT


def scout_avert(pet: dict) -> float:
    """Chance a scouting pet gets you around an ambush."""
    return min(0.7, 0.2 + 0.08 * pet["grade"] + 0.01 * pet.get("level", 1))


def mount_speed(pet: dict) -> float:
    """Travel-speed multiplier from riding a mount."""
    return 1.0 + min(0.5, 0.15 + 0.08 * pet["grade"])


# ---------------------------------------------------------------- windows (boxed menus)
WIN_W = 38


def bar(frac: float, n: int = 10) -> str:
    k = max(0, min(n, round(frac * n)))
    return "█" * k + "░" * (n - k)


def wrap(text: str, width: int, indent: int = 0) -> list:
    """Word-wrap into lines of at most `width` characters, every line indented by `indent` spaces."""
    out, cur = [], ""
    for word in str(text).split():
        if cur and len(cur) + 1 + len(word) > width - indent:
            out.append(" " * indent + cur)
            cur = word
        else:
            cur = (cur + " " + word) if cur else word
    if cur:
        out.append(" " * indent + cur)
    return out


def window(head, sections, width=WIN_W) -> str:
    """A boxed menu. `head` lines may be (left, right) pairs, justified to the box; `sections` are (heading or None, [lines]).
    Rows have no right border, so long text can never break the frame."""
    w = max(width, max((len(l) for _, ls in sections for l in ls), default=0) + 3)
    def row(l):
        if l == "":
            return ""
        if isinstance(l, tuple):
            left, right = l
            return "  " + left + " " * max(2, w - 2 - len(left) - len(right)) + right
        return "  " + l
    out = ["╔" + "═" * w + "╗"] + [row(l) for l in head]
    for h, ls in sections:
        if h:
            label = f" {h} "
            pad = w - len(label)
            sep = "╠" + "═" * (pad // 2) + label + "═" * (pad - pad // 2) + "╣"
        else:
            sep = "╠" + "═" * w + "╣"
        out.append(sep)
        out += [row(l) for l in ls]
    out.append("╚" + "═" * w + "╝")
    return "\n".join(out)


def pet_sale_price(pet: dict) -> int:
    """What a handler pays for a pet: a share of a cub of its grade, better for a trained and bonded animal."""
    share = min(0.8, 0.35 + 0.02 * pet.get("level", 1) + 0.002 * pet.get("bond", 0))
    return max(1, int(pet_price(pet["grade"]) * share))


def pursuit_chance(haste_them: float, haste_me: float, destiny_them: float = 10, destiny_me: float = 10, moved: bool = False, hidden: bool = False) -> float:
    """Daily chance a pursuer catches up: their Haste against yours, nudged by luck; halved once you have moved on, cut again while concealed."""
    share = haste_them / max(1e-9, haste_them + haste_me)
    ch = PURSUIT_BASE + PURSUIT_SLOPE * share + (destiny_them - destiny_me) * PURSUIT_LUCK
    if moved:
        ch *= PURSUIT_MOVED
    if hidden:
        ch *= PURSUIT_HIDDEN
    return max(0.0, min(PURSUIT_MAX, ch))
