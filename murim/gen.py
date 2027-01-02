"""Offline generators. They fill sheets; every number comes from rules.py, every text
field from the name tables (an AI may later overwrite the text fields via sheets.apply_flavor)."""
import math
import random
from .data import *
from . import rules
from .sheets import require_valid

EPITHETS = ["of the Azure Moon", "of Ten Thousand Cuts", "of the Silent Crane", "of Nine Winters",
            "of the Broken Sky", "of Crimson Dusk", "of the Hidden Dragon"]


def new_id(w, prefix):
    c = w["counters"]
    c[prefix] = c.get(prefix, 0) + 1
    return f"{prefix}_{c[prefix]:04d}"


def person_name(rng):
    return f"{rng.choice(SURNAMES)} {rng.choice(GIVEN)}{rng.choice(GIVEN).lower()}"


def dist(a, b):
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


# ---------------------------------------------------------------- items
def gen_technique(w, rng, tier, rarity=None, *, ttype=None, element="any", weapon=None, forbidden=False, origin_sect=None, formation=None):
    tier = max(1, min(8, tier))
    rarity = rarity or rng.choices(RARITIES, RARITY_W)[0]
    ttype = ttype or rng.choices(TECH_TYPES, [32, 26, 14, 14, 14])[0]
    elem, wep = None, None
    if ttype == "strike":
        elem = rng.choices(list(ART_ELEM_W), list(ART_ELEM_W.values()))[0] if element == "any" and rng.random() < 0.8 else (None if element == "any" else element)
        names = TECH_NAMES["strike"][elem]
    elif ttype == "weapon":
        wep = weapon or rng.choice(WEAPONS)
        names = TECH_NAMES["weapon"][wep]
    else:
        names = TECH_NAMES[ttype]
        if ttype == "support" and formation:                        # a formation keeps whatever element the card gives it
            elem = element if element in ELEMENTS else None
        elif ttype == "support":                                    # support arts have an element: Water heals best, Wood regrows, Void steadies qi
            pool = [None, "Water", "Wood", "Void"] + (["Fire"] if rarity == "legendary" else [])
            wts = [25, 35, 25, 10] + ([10] if rarity == "legendary" else [])
            elem = (rng.choices(pool, wts)[0] if element == "any" else (element if element in SUPPORT_ELEM else None))
            names = TECH_NAMES.get(f"support_{elem}", names)
    f = TECH_RARITY_F[rarity]
    pm = round(rng.uniform(0.9, 1.15) * f, 2)
    effect = ("formation" if formation else (SUPPORT_ELEM[elem][0] or rng.choice(["heal", "heal", "qi"]))) if ttype == "support" else None
    effects = _tech_effects(rng, ttype, elem, wep, rarity, forbidden)
    area = "sweep" if ttype in ("strike", "weapon") and (ttype == "weapon" or elem in SWEEP_ELEMS) and rng.random() < {"common": 0.2, "uncommon": 0.25, "rare": 0.3, "legendary": 0.35}[rarity] else "single"
    t = {"id": new_id(w, "tec"), "name": f"{ITEM_TIER_PREFIX[tier]} {rng.choice(names)}" + (f" {rng.choice(EPITHETS)}" if rarity in ("rare", "legendary") else ""),
         "tier": tier, "rarity": rarity, "ttype": ttype, "element": elem, "weapon": wep, "power_mult": pm,
         "cost_mult": round(max(0.5, pm * rng.uniform(0.75, 1.1)), 2), "effect": effect, "forbidden": bool(forbidden),
         "scales": tech_scales(ttype, elem), "cooldown": tech_cooldown(tier, rarity, area), "effects": effects,
         "needs": tech_needs(ttype, tech_scales(ttype, elem), tier, rarity), "windup": tech_windup(ttype, pm), "area": area,
         "align": "demonic" if forbidden else rng.choices(["orthodox", "unorthodox"], [70, 30])[0],
         "learn_days": int(rng.uniform(8, 14) * tier * (1 + 0.25 * RARITIES.index(rarity))), "origin_sect": origin_sect,
         "description": f"{_a(rarity).capitalize()} {ttype} art" + (f" of {elem}" if elem else "") + (", forbidden" if forbidden else "") + "."}
    if formation and ttype == "support":
        t["formation"] = formation
        t["description"] = f"{_a(rarity).capitalize()} formation art of {elem}." if elem else f"{_a(rarity).capitalize()} formation art."
    require_valid("technique", t)
    w.setdefault("techniques", {})[t["id"]] = t
    return t["id"]


def tech_scales(ttype, elem):
    """Which of your stats feed an art's damage (strikes by element; weapon arts are driven by Might)."""
    if ttype == "strike":
        return dict(ELEM_SCALES[elem])
    return {"might": 1.0} if ttype == "weapon" else {}


def tech_cooldown(tier, rarity, area="single"):
    return max(0, RARITIES.index(rarity) - 1) + (1 if tier >= 5 else 0) + (1 if area == "sweep" else 0)


def tech_needs(ttype, scales, tier, rarity):
    """The stat an art leans on must reach this value for full power (below it the art weakens, it is never refused)."""
    stat = max(scales, key=scales.get) if scales else NEEDS_STAT.get(ttype)
    if not stat:
        return {}
    return {stat: int(3 + 1.5 * tier + 0.5) + (1 if rarity in ("rare", "legendary") else 0)}


def tech_windup(ttype, power_mult):
    """Strong attack arts take a moment to gather: 0, 1 or 2 rounds (deterministic from the art's power)."""
    if ttype not in ("strike", "weapon"):
        return 0
    return 0 if power_mult < 1.3 else 1 if power_mult < 1.8 else 2


def _tech_effects(rng, ttype, elem, wep, rarity, forbidden):
    """Secondary effects of an attack art: what it tends to inflict, and how often."""
    if ttype not in ("strike", "weapon"):
        return []
    eff = []
    if ttype == "strike" and not elem and not forbidden:
        return []                                       # plain qi arts carry no secondary effect
    if ttype == "strike":
        if elem:
            eff.append(ELEM_STATUS[elem])
    elif rng.random() < 0.75:
        eff.append(rng.choice(WEAPON_STATUS[wep]))
    if forbidden:
        eff.append(rng.choice(["sap", "poison"]))
    elif rarity in ("rare", "legendary") and rng.random() < (0.5 if rarity == "rare" else 0.85):
        eff.append(rng.choice(STATUS_ELEM_ATTACK))
    eff = list(dict.fromkeys(eff))[:2]
    return [{"status": s, "chance": round(rng.uniform(0.40, 0.65) + (0.2 if (s == "poison" and elem == "Venom") else 0.0), 2)} for s in eff]


def upgrade_technique(t):
    """Older saves: give an art its scales, cooldown and effect list (no dice, so a saved world stays the same)."""
    t.setdefault("area", "single")
    t.setdefault("windup", tech_windup(t["ttype"], t["power_mult"]))
    t.setdefault("scales", tech_scales(t["ttype"], t["element"]))
    t.setdefault("needs", tech_needs(t["ttype"], t["scales"], t["tier"], t["rarity"]))
    if "effects" in t and "cooldown" in t:
        return
    t.setdefault("cooldown", tech_cooldown(t["tier"], t["rarity"], t["area"]))
    if "effects" not in t:
        eff = []
        if t["ttype"] == "strike" and t["element"]:
            eff.append({"status": ELEM_STATUS[t["element"]], "chance": 0.4})
        if t.get("effect") in ("stun", "bleed", "poison"):
            eff.append({"status": t["effect"], "chance": 0.35})
            t["effect"] = None
        t["effects"] = eff[:2]


def _a(word):
    return ("an " if word[0] in "aeiou" else "a ") + word


def make_affix(it, kind):
    """The extra a rarity brings: None for common. Private dice, so the seeded world is untouched."""
    r = random.Random("affix" + it["id"])
    rar = it["rarity"]
    if rar == "common":
        return None
    pool = WEAPON_AFFIX if kind == "weapon" else SHIELD_AFFIX if kind == "shield" else ARMOR_AFFIX
    if rar == "uncommon":
        return dict(r.choice(pool["uncommon"]))
    if rar == "legendary" and kind == "weapon":
        el = r.choice(ELEMENTS)
        return dict(name=ELEM_ADJ[el], element=el, fx=(ELEM_STATUS[el], ELEM_WEAPON_FX), short=f"{el.lower()}-infused: wakes only for a body that holds {el}; crits and pierces more", **LEGENDARY_WEAPON_EXTRA)
    a = dict(r.choice(pool["rare"]))
    if rar == "legendary":
        if a.get("fx"):
            a["fx"] = (a["fx"][0], round(a["fx"][1] * LEGENDARY_BOOST, 3))
        for k in ("resist", "crit_guard", "qi_save", "stun_guard", "duck", "guard"):
            if k in a:
                a[k] = round(a[k] * LEGENDARY_BOOST, 3)
        if kind == "shield":
            a["guard"] = round(a.get("guard", 0.0) + 0.05, 3)
            a["short"] += ", a steadier guard"
        else:
            b = r.choice([x for x in pool["rare"] if x["name"] != a["name"]])
            for k, v in b.items():
                if k not in ("name", "short"):
                    a[k] = v
            a["name"] += " " + b["name"]
            a["short"] += ", " + b["short"]
    return a


def gen_item(w, rng, tier, kind=None, rarity=None, for_realm=None, category=None, effect=None, forbidden=False, origin_sect=None, ttype=None, element="any", catalog=None):
    tier = max(1, min(8, tier))
    kind = kind or rng.choices(["weapon", "armor", "medicine", "herb"], [30, 20, 35, 15])[0]
    rarity = rarity or rng.choices(RARITIES, RARITY_W)[0]
    it = {"id": new_id(w, "itm"), "kind": kind, "tier": tier, "rarity": rarity,
          "req_realm": tier - 1, "req_stats": {}, "weight": 0.1}
    epi = (" " + rng.choice(EPITHETS)) if rarity in ("rare", "legendary") else ""
    pre = ITEM_TIER_PREFIX[tier]
    if kind == "weapon":
        cat = category or rng.choice(WEAPONS)
        base = rng.choice(WEAPON_BASE[cat])
        if base == "Dagger" and random.Random("parry" + it["id"]).random() < PARRYING_CHANCE:
            base = "Parrying Dagger"
        wt = WEAPON_TRAITS[base]
        ax = make_affix(it, "weapon")
        adj = (ax["name"] + " ") if ax else ""
        it.update(category=cat, power=round(rules.weapon_power(tier, rarity) * wt.get("pow", 1.0), 1), req_stats=dict(WEAPON_REQ[cat]),
                  weight=round((WEAPON_WEIGHT[cat] + 0.3 * tier) * wt["weight"], 1), base=base, name=f"{pre} {adj}{base}{epi}",
                  description=f"{_a(rarity).capitalize()} {cat.lower()} of {pre.lower()} make: {wt['short']}" + (f"; {ax['short']}" if ax else "") + ".")
        if ax:
            it["affix"] = ax
    elif kind == "armor":
        nm = rng.choice(ARMOR_NAMES)
        sr = random.Random("shield" + it["id"])                 # private dice: shields don't disturb seeded worlds
        if sr.random() < SHIELD_CHANCE:
            scls = sr.choice(list(SHIELD_CLASSES))
            sc = SHIELD_CLASSES[scls]
            ax = make_affix(it, "shield")
            adj = (ax["name"] + " ") if ax else ""
            it.update(poise_bonus=round(rules.armor_power(tier, rarity) * sc["poise"], 1), weight=round((3 + tier * 1.2) * sc["weight"], 1),
                      armor_class=scls, slot="offhand", name=f"{pre} {adj}{sc['noun']}{epi}",
                      description=f"{rarity.title()} shield, {pre.lower()} grade: {sc['short']}" + (f"; {ax['short']}" if ax else "") + ". Carried in the off-hand.")
            if ax:
                it["affix"] = ax
        else:
            cls = ARMOR_NAME_CLASS[nm]
            ac = ARMOR_CLASSES[cls]
            ax = make_affix(it, "armor")
            adj = (ax["name"] + " ") if ax else ""
            it.update(poise_bonus=round(rules.armor_power(tier, rarity) * ac["poise"], 1), weight=round((3 + tier * 1.2) * ac["weight"], 1),
                      armor_class=cls, name=f"{pre} {adj}{nm}{epi}",
                      description=f"{rarity.title()} protective gear, {pre.lower()} grade: {ac['short']}" + (f"; {ax['short']}" if ax else "") + ".")
            if ax:
                it["affix"] = ax
    elif kind == "medicine":
        eff = effect or rng.choice([e for e in MED_EFFECTS if e != "extend_lifespan"])       # a longevity pill is never ordinary stock
        if eff == "extend_lifespan" and rarity in ("common", "uncommon"):
            rarity = it["rarity"] = "rare"
        it.update(effect=eff, potency=round(TIER_SCALE[tier - 1] * RARITY_MULT[rarity], 2), req_realm=max(0, tier - 2),
                  name=f"{pre} {MED_NAMES[eff]}{epi}", description=f"{_a(rarity).capitalize()} pill.")
        if eff == "extend_lifespan":
            it["description"] = f"{_a(rarity).capitalize()} pill that adds years to a life. Almost nobody sells one."
        if eff == "stat_xp":
            it["stat"] = rng.choice(STATS)
    elif kind == "breakthrough":
        r = tier - 1 if for_realm is None else for_realm
        it.update(for_realm=r, req_realm=r, name=f"{REALMS[r]} Breakthrough Pill",
                  description=f"Eases passage out of the {REALMS[r]} realm.", rarity="rare" if rarity == "common" else rarity)
    elif kind == "herb":
        it.update(req_realm=0, name=rng.choice(HERBS), description="A gathered herb.", effect="herb")
    elif kind == "package":
        it.update(req_realm=0, weight=1.0, name="Sealed Parcel", description="A wax-sealed parcel. Do not open.")
    elif kind == "manual":
        if catalog:
            from . import library
            tid = library.instantiate(w, catalog)
            forbidden, rarity = w["techniques"][tid]["forbidden"], w["techniques"][tid]["rarity"]
            tier, it["tier"], it["rarity"] = w["techniques"][tid]["tier"], w["techniques"][tid]["tier"], rarity
        else:
            tid = gen_technique(w, rng, tier, rarity, forbidden=forbidden, origin_sect=origin_sect, ttype=ttype, element=element)
        t = w["techniques"][tid]
        it.update(technique=tid, req_realm=tier - 1, weight=0.4, name=f"Manual: {t['name']}",
                  description=f"{_a(rarity).capitalize()} manual of the {t['name']}" + (" — a forbidden art" if forbidden else "") + ".")
    elif kind == "container":
        it.update(req_realm=0, weight=0.4, cap=2 + tier + (1 if rarity in ("rare", "legendary") else 0),
                  name=f"{pre} Jade Vial{epi}", description="A sealed jade vial. Pills kept inside never disperse.")
    it["value"] = rules.item_value(kind, tier, it["rarity"])
    if it.get("effect") == "extend_lifespan":
        it["value"] = int(LONGEVITY_BASE * PRICE_TIER_STEP ** (tier - 1) * RARITY_PRICE_GOODS[it["rarity"]])
    finish_item(it)
    require_valid("item", it)
    w["items"][it["id"]] = it
    return it["id"]


def finish_item(it):
    """Durability for gear, shelf life for perishables. Safe to call on old saves (fills only what is missing)."""
    if it["kind"] == "weapon" and "base" not in it:
        b = rules.weapon_base_of(it.get("name", ""))
        if b:
            it["base"] = b
    if it["kind"] == "armor" and "armor_class" not in it:
        cls = rules.armor_class_of(it.get("name", ""))
        if cls:
            it["armor_class"] = cls
    if it["kind"] in ("weapon", "armor") and "max_dur" not in it:
        it["max_dur"] = it["dur"] = rules.max_durability(it["tier"], it["rarity"])
        mult = ARMOR_CLASSES.get(it.get("armor_class"), {}).get("dur", 1.0) if it["kind"] == "armor" else 1.0
        mult *= (it.get("affix") or {}).get("dur", 1.0)
        if mult != 1.0:
            it["max_dur"] = it["dur"] = max(1, round(it["max_dur"] * mult))
        it["repairs"] = 0
    if "shelf" not in it:
        sh = rules.shelf_days(it["kind"], it["rarity"], it.get("part"))
        if sh:
            it["shelf"] = sh
    return it


def gen_material(w, rng, species, part, tier, rarity=None):
    tier = max(1, min(8, tier))
    rarity = rarity or rng.choices(RARITIES, RARITY_W)[0]
    if part == "core" and rarity == "common":
        rarity = "uncommon"
    epi = (" " + rng.choice(EPITHETS)) if rarity in ("rare", "legendary") else ""
    it = {"id": new_id(w, "itm"), "kind": "material", "tier": tier, "rarity": rarity, "part": part, "species": species,
          "req_realm": 0, "req_stats": {}, "weight": PART_WEIGHT[part], "name": f"{species.title()} {PART_NAME[part]}{epi}",
          "description": f"{_a(rarity).capitalize()} {part} taken from a {species}. A craftsman may know what to make of it."}
    it["value"] = int(rules.item_value("material", tier, rarity) * PART_VALUE[part])
    finish_item(it)
    require_valid("item", it)
    w["items"][it["id"]] = it
    return it["id"]


# ---------------------------------------------------------------- npcs
def npc_stats(rng, realm, layer, style, soft=False):
    """Split a share of the realm's stat pool across the six stats, tilted by fighting style."""
    cap = rules.pool_cap(realm, 0 if soft and realm == 0 else layer)
    total = cap * rng.uniform(0.78, 0.95)
    k = 0.5 if realm == 0 else 1.0               # mortals stay mortal: halved style tilt
    wts = {s: max(0.35, 1 + 0.1 * k * style["bias"].get(s, 0) + rng.uniform(-0.2, 0.2)) for s in STATS}
    top = rules.stat_cap(realm, layer)
    return {s: max(3, min(top, int(round(total * wts[s] / sum(wts.values()))))) for s in STATS}


def restat(n, rng):
    """Re-derive an NPC's stats from the pool (used when an older save is upgraded)."""
    n["stats"] = npc_stats(rng, n["realm"], n["layer"], STYLES[n["style"]], n["role"] in ("farmer", "merchant", "innkeeper", "scholar"))
    if n["type"] == "beast" and n["realm"] == 0:
        n["stats"] = {k: max(3, v - 1) for k, v in n["stats"].items()}
    n["hp"] = rules.derived(n)["max_hp"]


def gen_npc(w, rng, role, loc_id, allegiance, *, sect=None, realm=0, layer=None, building=None,
            notable=False, hostile=False, style=None, now_day=0, title=None, name=None, leader=False, kin=None):
    layer = rng.randint(0, 3) if layer is None else layer
    style = style or rng.choice(ROLE_STYLES[role])
    st = STYLES[style]
    soft = role in ("farmer", "merchant", "innkeeper", "scholar")
    stats = npc_stats(rng, realm, layer, st, soft)
    qi = (1 + layer * 2) if realm == 0 else QI_THRESHOLD[realm - 1] * (1 + layer * 0.25)
    centre = ROLE_LEANINGS.get(role, (50, 40, 45, 45, 50))
    leanings = {k: max(0, min(100, c + rng.randint(-15, 15))) for k, c in zip(LEANING_KEYS, centre)}
    elem = st["elem"]
    if elem == "*":
        elem = rng.choice(ELEMENTS[:4])
        alt = random.Random(hash(rng.getstate()) ^ 0x5EED).random()          # private stream: a quarter of fighters use the newer elements
        if alt < 0.25:
            elem = ["Wood", "Earth", "Blood", "Venom"][int(alt * 16) % 4] if allegiance != "Orthodox" else ["Wood", "Earth"][int(alt * 8) % 2]
    age = rng.randint(50, 85) if role in ("elder", "hidden master") else rng.randint(18, 58)
    life_y = rules.roll_lifespan_years(rng, stats["fortitude"], rng.randint(1, 20), 0) + LIFESPAN_BONUS[realm]
    life_y = max(life_y, age + 5 + (LIFESPAN_BONUS[realm] // 6))
    nid = new_id(w, "npc")
    con = None
    if ROLE_TYPE[role] != "beast":                    # a private stream: the world's own dice are never moved by this roll
        prom = notable or role in ("elder", "hidden master")
        chance = NPC_SPECIAL_LEADER if leader else NPC_SPECIAL_PROMINENT if prom else NPC_SPECIAL_OTHER
        con = rules.roll_npc_constitution(random.Random(hash(rng.getstate()) ^ int(nid.split("_")[1])), allegiance, chance)
    sp = "human"
    if ROLE_TYPE[role] != "beast":                    # species too has its own private stream
        sr = random.Random(hash(rng.getstate()) ^ int(nid.split("_")[1]) ^ 0x5BEC)
        sp = kin if (kin and sr.random() < KIN_RESIDENT_P) else rules.roll_species(sr)
    if sp != "human":
        S = SPECIES[sp]
        stats = {k: max(2, stats[k] + S["mods"].get(k, 0)) for k in STATS}
        life_y = int(life_y * S["life"])
        if elem is not None and S["lean"] and elem not in S["lean"] and sr.random() < 0.3:
            elem = sr.choice(S["lean"])
    if con:
        c = CONSTITUTIONS[con]
        stats = {k: stats[k] + c["mods"].get(k, 0) for k in STATS}
        elem = c["elem"] or elem
        life_y = max(life_y + c["life"], age + 5)
    n = {"id": nid, "name": name or person_name(rng), "type": ROLE_TYPE[role], "role": role,
         "allegiance": allegiance, "sect": sect, "realm": realm, "layer": layer, "stats": stats, "inner_qi": float(qi),
         "style": style, "element": elem, "weapon": st["weapon"], "leanings": leanings,
         "affinity": -40 if hostile else 0, "is_alive": True, "is_hostile": hostile, "has_blacklisted_player": False,
         "destiny": rng.randint(1, 20), "location": loc_id, "building": building, "birth_day": now_day - age * 365, "lifespan_days": int(life_y * 365),
         "notable": notable, "title": title or role, "memory": [], "last_tick_day": now_day,
         "gear": {"weapon_power": round(3 * TIER_SCALE[realm] * rng.uniform(0.8, 1.2), 1), "armor": round(0.5 * TIER_SCALE[realm] * rng.uniform(0.5, 1.2), 1)}}
    if con:
        n["con"] = con
    if sp != "human":
        n["species"] = sp
    if ROLE_TYPE[role] != "beast":
        er = random.Random(hash(rng.getstate()) ^ int(nid.split("_")[1]) ^ 0xE1E)       # private stream: holds the element capacity and the rites they know
        myriad = bool(con and CONSTITUTIONS[con].get("cap_all"))
        prominent = bool(notable or leader or role in ("elder", "hidden master"))
        cap = rules.roll_elem_cap(er, CONSTITUTIONS[con] if con else None)
        held = rules.npc_elements(er, elem, cap, prominent, allegiance, sp, myriad)
        n["elem_cap"] = cap
        if len(held) > 1:
            n["elements"] = held
        if role in ("elder", "hidden master") and allegiance in ("Unorthodox", "Demonic") and er.random() < NPC_RITE_P:
            from . import library
            want = ("Blood", "Dark", "Bone", "Venom") if allegiance == "Demonic" else ("Venom", "Bone", "Dark", "Blood")
            pool = [c for c in library.catalog().values() if "rite" in c and c["element"] in want and 2 <= c["tier"] <= realm + 2]
            if pool:                                    # a master teaches the rite of one art, shaped by what their lands practise
                n["rites"] = [er.choices(pool, [3 if c["element"] == want[0] else 2 if c["element"] == want[1] else 1 for c in pool])[0]["id"]]
    n["hp"] = rules.derived(n)["max_hp"]
    require_valid("npc", n)
    w["npcs"][n["id"]] = n
    return n["id"]


def gen_beast(w, rng, role, loc_id, allegiance="Independent", *, realm=0, layer=None, now_day=0):
    b = BEASTS[role]
    nid = gen_npc(w, rng, role, loc_id, allegiance, realm=realm, layer=layer, hostile=True, now_day=now_day,
                  name=f"{rng.choice(b['adj'])} {role.title()}", title=role)
    n = w["npcs"][nid]
    n["gear"] = {"weapon_power": round((0.4 if realm == 0 else 0.73) * 3 * TIER_SCALE[realm] * rng.uniform(0.8, 1.2), 1), "armor": round(0.3 * TIER_SCALE[realm] * rng.uniform(0.6, 1.2), 1)}
    if realm == 0:                                   # animals are no match for a trained fighter, but dangerous to a fresh one
        n["stats"] = {k: max(3, v - 1) for k, v in n["stats"].items()}
        n["hp"] = rules.derived(n)["max_hp"]
    n["affinity"] = -100
    if b.get("elem"):
        n["element"] = b["elem"]
    return nid


def pick_beast(rng, realm, wild_kind=None):
    fits = [r for r, b in BEASTS.items() if b["realm"][0] <= realm <= b["realm"][1]]
    local = [r for r in fits if wild_kind in BEASTS[r]["wild"]] if wild_kind else []
    pool = local or fits or ["wolf"]
    return rng.choice(pool)


def beast_drops(w, rng, n):
    """Material item ids harvested from a dead beast: at least one ordinary part, sometimes a core."""
    b = BEASTS[n["role"]]
    tier = min(8, n["realm"] + 1)
    weights = [40, 32, 20, 8] if n["layer"] >= 2 else RARITY_W
    ordinary = [x for x in b["parts"] if x != "core"]
    got = [x for x in ordinary if rng.random() < 0.5]
    if not got and ordinary:
        got = [rng.choice(ordinary)]
    if "core" in b["parts"] and rng.random() < 0.3 + 0.1 * n["layer"]:
        got.append("core")
    return [gen_material(w, rng, n["role"], part, tier, rng.choices(RARITIES, weights)[0]) for part in got]


# ---------------------------------------------------------------- regions / sects
def region_of(w, x, y):
    """-> (allegiance, sect_id or None) from nearest sphere of influence."""
    best = None
    for s in w["sects"].values():
        hq = w["locations"][s["hq"]]
        d = math.hypot(hq["x"] - x, hq["y"] - y)
        if d <= s["influence"] and (best is None or d < best[0]):
            best = (d, s["allegiance"], s["id"])
    if best:
        return best[1], best[2]
    cap = w["locations"].get(w.get("imperial", ""))
    if cap and math.hypot(cap["x"] - x, cap["y"] - y) <= 55:
        return "Imperial", None
    return "Independent", None


def _place_name(rng, tier, used):
    for _ in range(30):
        nm = f"{rng.choice(PLACE_A)} {rng.choice(PLACE_B[tier])}"
        if nm not in used:
            used.add(nm)
            return nm
    return nm


def make_location(w, rng, x, y, tier, *, kind=None, name=None, sect_seat=None, allegiance=None):
    al, sid = region_of(w, x, y)
    kind = kind or ("settlement" if tier else rng.choice(WILD_KINDS))
    used = w.setdefault("used_names", [])
    usedset = set(used)
    if name is None:
        name = _place_name(rng, tier, usedset) if tier else f"{rng.choice(PLACE_A)} {kind.title()}"
        used.append(name)
    loc = {"id": new_id(w, "loc"), "name": name, "tier": tier, "kind": kind, "x": round(x, 1), "y": round(y, 1),
           "allegiance": allegiance or al, "sect_influence": sid, "sect_seat": sect_seat, "generated": False,
           "buildings": [], "residents": [], "danger": 0, "first_visit_day": None, "last_visit_day": None,
           "description": ""}
    if tier == 0:
        loc["danger"] = min(10, rng.randint(2, 6) + (2 if loc["allegiance"] == "Demonic" else 0))
    require_valid("location", loc)
    w["locations"][loc["id"]] = loc
    return loc["id"]


def gen_sect(w, rng, allegiance, x, y, now_day=0):
    taken = {s["name"].rsplit(" ", 1)[0] for s in w["sects"].values()}
    free_prefix = [p for p in SECT_A if p not in taken] or SECT_A
    nm = f"{rng.choice(free_prefix)} {rng.choice(SECT_B[allegiance])}"
    sid = new_id(w, "sct")
    hq = make_location(w, rng, x, y, 6, name=f"{nm.rsplit(' ', 1)[0]} {rng.choice(['Mountain Seat', 'Peak'])}",
                       sect_seat=sid, allegiance=allegiance)
    strength = rng.randint(4, 6)
    sect = {"id": sid, "name": nm, "allegiance": allegiance, "hq": hq, "leader": "", "strength": strength,
            "relations": {}, "influence": 45 + 6 * strength + rng.randint(-5, 10), "description": f"A {allegiance.lower()} power.",
            "founded_day": now_day}
    w["locations"][hq]["sect_influence"] = sid
    styles = {"Orthodox": ["orthodox_sword", "iron_body", "elemental_adept"], "Unorthodox": ["wind_walker", "elemental_adept", "venom_hand"],
              "Demonic": ["venom_hand", "berserker", "elemental_adept"]}[allegiance]
    sect["leader"] = gen_npc(w, rng, "elder", hq, allegiance, sect=sid, realm=strength, layer=rng.randint(1, 3), notable=True, leader=True,
                             style=rng.choice(styles), now_day=now_day, title="Sect Leader", building="sect_headquarters")
    w["sects"][sid] = sect
    w["locations"][hq]["residents"].append(sect["leader"])
    w["notables"].append(sect["leader"])
    return sid


def gen_skeleton(w, rng):
    """World powers only: the Imperial capital, the 8 great sects with HQ cities, tier-5 capitals,
    and their relations. Everything else is generated when the player arrives."""
    w.update(sects={}, locations={}, npcs={}, items={}, shops={}, counters={}, roads=[], notables=[], used_names=[], imperial="")
    pts = []

    def free(minr, tries=200):
        for _ in range(tries):
            x, y = rng.uniform(25, WORLD_SIZE - 25), rng.uniform(25, WORLD_SIZE - 25)
            if all(math.hypot(x - a, y - b) >= minr for a, b in pts):
                pts.append((x, y))
                return x, y
        x, y = rng.uniform(25, WORLD_SIZE - 25), rng.uniform(25, WORLD_SIZE - 25)
        pts.append((x, y))
        return x, y

    for al, n in (("Orthodox", 3), ("Unorthodox", 3), ("Demonic", 2)):
        for _ in range(n):
            x, y = free(55)
            gen_sect(w, rng, al, x, y)
    x, y = free(55)
    w["imperial"] = make_location(w, rng, x, y, 6, name="Heavenly Court Imperial City", kind="settlement", allegiance="Imperial")
    for _ in range(5):
        x, y = free(38)
        make_location(w, rng, x, y, 5, kind="settlement")
    ids = list(w["sects"])
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            sa, sb = w["sects"][a], w["sects"][b]
            pair = {sa["allegiance"], sb["allegiance"]}
            if pair == {"Orthodox", "Demonic"}:
                rel = rng.choices(["war", "rival"], [40, 60])[0]
            elif pair == {"Orthodox", "Unorthodox"}:
                rel = rng.choices(["rival", "neutral"], [50, 50])[0]
            elif pair == {"Unorthodox", "Demonic"}:
                rel = rng.choices(["ally", "neutral"], [30, 70])[0]
            else:
                rel = rng.choices(["ally", "neutral", "rival"], [45, 40, 15])[0]
            sa["relations"][b] = sb["relations"][a] = rel
    return pts


# ---------------------------------------------------------------- location details
def roll_realm(rng, T, shift=0):
    odds = POP_REALM[max(1, min(6, T))]
    return min(7, rng.choices(range(len(odds)), odds)[0] + shift)


def beast_realm(rng, danger):
    for top, odds in BEAST_ODDS:
        if danger <= top:
            return rng.choices(range(len(odds)), odds)[0]
    return 0


def _resident_realm(role, T, rng):
    """Realm of a resident, drawn from the tier's population table (guards sit one notch above)."""
    if role in ("magistrate", "guard captain"):
        return max(1 if T >= 3 else 0, roll_realm(rng, T, 1))
    if role == "guard":
        return min(4, roll_realm(rng, T, 1 if rng.random() < 0.6 else 0))
    if role in ("elder", "instructor"):
        return min(4, roll_realm(rng, T, 1))
    if role in ("disciple", "mercenary", "wandering swordsman", "assassin", "smuggler", "bandit"):
        return roll_realm(rng, min(T, 5))
    if role in ("blacksmith", "alchemist", "healer", "herbalist"):
        return min(1, roll_realm(rng, T))
    return 0


def gen_hidden_master(w, rng, loc_id, allegiance, realm, now_day=0):
    """A master living under an ordinary cover role. Revealed only by notice, assessment or a fight."""
    cover = rng.choice(COVER_ROLES)
    nid = gen_npc(w, rng, "hidden master", loc_id, allegiance, realm=realm, now_day=now_day, title=cover)
    n = w["npcs"][nid]
    n.update(hidden=True, cover=cover, sensed=False, revealed=False)
    return nid


def gen_group(w, rng, loc_id, allegiance, size, realm, *, kind="gang", temp=False, home=False, now_day=0,
              role="bandit", leader_role=None, sect=None, title=None):
    """A hostile band. The leader is often one realm above the rest; some bands know a formation art."""
    gid = new_id(w, "grp")
    leader_realm = min(7, realm + (1 if size >= 3 and rng.random() < 0.6 else 0))
    ids = []
    for i in range(size):
        nid = gen_npc(w, rng, (leader_role or role) if i == 0 else role, loc_id, allegiance, sect=sect, realm=leader_realm if i == 0 else realm,
                      layer=rng.randint(0, 2), hostile=True, now_day=now_day,
                      title=(title or "Bandit") + (" Leader" if title and i == 0 else " Chief" if i == 0 else ""))
        n = w["npcs"][nid]
        n["group"] = gid
        if temp:
            n["temp"] = True
        ids.append(nid)
    top = max(w["npcs"][i]["realm"] for i in ids)
    fm = None
    ok = [f for f in FORMATIONS if f[1] <= size]
    if ok and rng.random() < (0.30 if kind == "camp" else 0.12):
        f = rng.choice(ok)
        fm = {"name": f[0], "min": f[1], "bonus": round(min(1.0, f[2] + 0.1 * top), 2)}
    g = {"id": gid, "kind": kind, "name": f"{rng.choice(GROUP_ADJ)} {rng.choice(GROUP_NOUN)} {'Band' if kind == 'camp' else 'Gang'}",
         "leader": ids[0], "members": ids, "formation": fm, "loc": loc_id, "home": home}
    w["npcs"][ids[0]]["name"] = w["npcs"][ids[0]]["name"]
    require_valid("group", g)
    w.setdefault("groups", {})[gid] = g
    return gid


def gen_beast_king(w, rng, loc_id, allegiance, danger, now_day=0):
    role = rng.choice(["spirit fox", "thunder hawk"])
    b = BEASTS[role]
    realm = min(b["realm"][1], max(3, beast_realm(rng, danger) + 1))
    nid = gen_beast(w, rng, role, loc_id, allegiance, realm=realm, layer=3, now_day=now_day)
    n = w["npcs"][nid]
    n.update(king=True, title=f"{role.title()} King")
    n["name"] = f"{rng.choice(b['adj'])} {role.title()} King"
    return nid


def _kin_village(loc, T, seat, kin):
    """A species village: asked for by the start, or a small chance for an ordinary tier-1/2 settlement (a private stream)."""
    if kin:
        return None if kin == "human" else kin      # "human" is an explicit request for an ordinary village (the start)
    if T not in (1, 2) or seat:
        return None
    r = random.Random(f"kin:{loc['id']}:{loc['name']}:{loc['x']}:{loc['y']}")      # ids repeat across worlds; names and places do not
    if r.random() >= KIN_VILLAGE_P:
        return None
    others = {k: v for k, v in SPECIES_W.items() if k != "human"}
    return r.choices(list(others), list(others.values()))[0]


def gen_location_detail(w, rng, loc_id, now_day=0, force=(), kin=None):
    loc = w["locations"][loc_id]
    if loc["generated"]:
        return
    T = loc["tier"]
    loc["generated"] = True
    if T == 0:
        loc["description"] = f"{loc['kind'].title()} — wild, unclaimed ground."
        loc["residents"] = []
        dg = loc["danger"]
        if loc["kind"] == "bandit camp":
            realm = rng.choices([0, 1, 2, 3], [50, 32, 14, 4])[0]
            size = rng.randint(3, 5) + (1 if realm >= 2 else 0)
            gid = gen_group(w, rng, loc_id, loc["allegiance"], size, realm, kind="camp", home=True, now_day=now_day)
            loc["residents"] = list(w["groups"][gid]["members"])
            loc["description"] = f"{w['groups'][gid]['name']}'s camp."
            return
        for _ in range(rng.choices([0, 1, 2], [3, 5, 2])[0] + (1 if dg >= 7 else 0)):
            realm = beast_realm(rng, dg)
            loc["residents"].append(gen_beast(w, rng, pick_beast(rng, realm, loc["kind"]), loc_id, loc["allegiance"],
                                              realm=realm, layer=rng.randint(0, 2), now_day=now_day))
        if dg >= 7 and rng.random() < 0.08:
            loc["residents"].append(gen_beast_king(w, rng, loc_id, loc["allegiance"], dg, now_day))
        if rng.random() < WILD_MASTER_P.get(loc["kind"], 0.01):
            loc["residents"].append(gen_hidden_master(w, rng, loc_id, "Independent", rng.randint(2, 4), now_day))
        return
    al, sid = loc["allegiance"], loc.get("sect_influence")
    seat = loc.get("sect_seat")
    blds = []
    for b, (bt, role, kind) in BUILDINGS.items():
        if b in LAZY_BUILDINGS or bt > T or (b in SECT_SEAT_ONLY and not seat):
            continue
        if b == "sect_branch" and not (sid or seat):
            continue
        p = 1.0 if (bt == 1 or b in force) else (0.75 if bt == T else 0.9)
        if seat == w["sects"].get(sid, {}).get("id") and b in SECT_SEAT_ONLY:
            p = 1.0
        if rng.random() < p:
            blds.append(b)
    if T >= 2 and "job_board" not in blds:
        blds.append("job_board")
    loc["buildings"] = blds
    kin = _kin_village(loc, T, seat, kin)
    if kin:
        loc["species"] = kin
    res = list(loc["residents"])
    for b in blds:
        role = BUILDINGS[b][1]
        if role:
            sect_here = sid if role in ("elder", "disciple") else None
            res.append(gen_npc(w, rng, role, loc_id, al, sect=sect_here, realm=_resident_realm(role, T, rng), building=b, now_day=now_day, kin=kin))
        if BUILDINGS[b][2] == "shop":
            owner = res[-1]
            w["shops"].setdefault(loc_id, {})[b] = {"owner": owner, "stock": gen_stock(w, rng, b, T)}
    pop = rng.randint(*TIERS[T]["pop"])
    for _ in range(pop):
        role = rng.choice(["farmer", "farmer", "porter", "hunter", "scholar", "merchant"])
        res.append(gen_npc(w, rng, role, loc_id, al, realm=roll_realm(rng, T), now_day=now_day, kin=kin))
    if T >= 3:
        res.append(gen_npc(w, rng, "guard captain", loc_id, al, realm=_resident_realm("guard captain", T, rng), now_day=now_day))
    for _ in range(TIERS[T]["guards"]):
        res.append(gen_npc(w, rng, "guard", loc_id, al, realm=_resident_realm("guard", T, rng), now_day=now_day))
    if T >= 3:
        for _ in range(rng.randint(0, 2)):
            role = rng.choice(["disciple", "wandering swordsman", "mercenary"])
            res.append(gen_npc(w, rng, role, loc_id, al, sect=sid if role == "disciple" else None, realm=_resident_realm(role, T, rng), now_day=now_day))
    if rng.random() < HIDDEN_MASTER_P[T]:
        res.append(gen_hidden_master(w, rng, loc_id, "Independent", min(7, TIERS[T]["npc_realm"] + rng.randint(1, 3)), now_day))
    loc["residents"] = list(dict.fromkeys(res))
    loc["description"] = f"{TIERS[T]['name']} under {al.lower()} sway." if T < 6 else "A seat of power."
    if kin:
        loc["description"] = f"A {SPECIES[kin]['name']} village under {al.lower()} sway; most here are {SPECIES[kin]['name']}."


def gen_stock(w, rng, building, T):
    kinds = SHOP_ITEM_KINDS[building]
    max_t = {1: 1, 2: 2, 3: 2, 4: 3, 5: 4, 6: 5}[T]
    stock = []
    for _ in range(rng.randint(4, 8)):
        k = rng.choice(kinds)
        tier = max(1, min(max_t, rng.choice([1, max_t, max_t])))
        rarity = rng.choices(RARITIES, SHOP_RARITY_W[T] if building != "black_market" else [30, 30, 28, 12])[0]
        if k == "manual":
            from . import library
            made = library.catalog_item(w, rng, tier, "market", cap=True, lean_elemental=SHELF_ELEMENTAL_LEAN) if rng.random() < SHELF_CATALOG_P else None
            iid = made or gen_item(w, rng, tier, kind=k, rarity=rarity, forbidden=(building == "black_market" and rng.random() < 0.35))
        elif k == "breakthrough":
            r = rng.randint(0, max(0, min(2, T - 2)))
            iid = gen_item(w, rng, r + 1, kind=k, for_realm=r)
        else:
            iid = gen_item(w, rng, tier, kind=k, rarity=rarity)
        it = w["items"][iid]
        price = int(it["value"] * TIERS[T]["mult"] * (1.3 if building == "black_market" else 1.0))
        stock.append({"item": iid, "price": max(1, price), "qty": 1 if it["kind"] == "manual" else rng.randint(1, 3) if it["kind"] != "herb" else rng.randint(2, 6)})
    if rng.random() < LONGEVITY_SHELF_P.get(building, 0.0):
        iid = gen_item(w, rng, min(max_t, rng.choice([1, 1, 2, 2, 3])), kind="medicine", rarity=rng.choice(["rare", "rare", "legendary"]), effect="extend_lifespan")     # mostly low tier: tens of gold
        stock.append({"item": iid, "price": int(w["items"][iid]["value"] * TIERS[T]["mult"] * (1.3 if building == "black_market" else 1.0)), "qty": 1})
    if building in ("alchemist", "black_market") and rng.random() < (0.6 if building == "black_market" else 0.4):
        iid = gen_item(w, rng, max(1, min(max_t, 2)), kind="medicine", effect="conceal")
        stock.append({"item": iid, "price": int(w["items"][iid]["value"] * TIERS[T]["mult"] * (1.3 if building == "black_market" else 1.0)), "qty": 1})
    if building in ("herbalist", "alchemist") and T >= 2:
        r = 0
        iid = gen_item(w, rng, 1, kind="breakthrough", for_realm=r)
        stock.append({"item": iid, "price": int(w["items"][iid]["value"] * TIERS[T]["mult"]), "qty": 1})
    return stock


# ---------------------------------------------------------------- exploration helpers
def pick_tier(w, rng, x, y):
    cities = [l for l in w["locations"].values() if l["tier"] >= 5]
    d = min((math.hypot(c["x"] - x, c["y"] - y) for c in cities), default=999)
    wt = {1: 30, 2: 30, 3: 20, 4: 8}
    if d < 50:
        wt[3] *= 1.5
        wt[4] *= 2
    if d > 120:
        wt[1] *= 1.5
        wt[4] *= 0.3
    ks = list(wt)
    return rng.choices(ks, [wt[k] for k in ks])[0]


def nearest_location(w, x, y, within):
    best = None
    for l in w["locations"].values():
        d = math.hypot(l["x"] - x, l["y"] - y)
        if d <= within and (best is None or d < best[0]):
            best = (d, l["id"])
    return best[1] if best else None


def find_or_make_site(w, rng, x, y):
    """The place found at (x, y): an existing location nearby, else a fresh settlement/wild site."""
    x = max(2, min(WORLD_SIZE - 2, x))
    y = max(2, min(WORLD_SIZE - 2, y))
    hit = nearest_location(w, x, y, 6)
    if hit:
        return hit
    if rng.random() < 0.55:
        return make_location(w, rng, x, y, pick_tier(w, rng, x, y))
    return make_location(w, rng, x, y, 0)


def make_stub_rumor(w, rng, px, py, known):
    """A rumor reveals a place that exists (skeleton city) or creates a stub settlement."""
    unseen = [l for l in w["locations"].values() if l["tier"] >= 5 and l["id"] not in known]
    if unseen and rng.random() < 0.5:
        return rng.choice(unseen)["id"]
    ang, r = rng.uniform(0, 2 * math.pi), rng.uniform(25, 80)
    x = max(5, min(WORLD_SIZE - 5, px + r * math.cos(ang)))
    y = max(5, min(WORLD_SIZE - 5, py + r * math.sin(ang)))
    hit = nearest_location(w, x, y, 6)
    return hit or make_location(w, rng, x, y, pick_tier(w, rng, x, y))
