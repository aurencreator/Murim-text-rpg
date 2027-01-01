"""The Game facade: one object that owns all state. UIs (terminal, MCP, browser) call its methods."""
import json
import math
import os
import random
from pathlib import Path

from .data import *
from . import rules, gen
from .core import Core, SAVE_VERSION
from .combat import CombatMixin
from .items import ItemsMixin
from .craft import CraftMixin
from .actions import ActionsMixin
from .social import SocialMixin
from .population import PopulationMixin
from .groups import GroupMixin
from .techniques import TechMixin
from .hunt import HuntMixin
from .story import StoryMixin
from .lore import LoreMixin
from .cards import CardMixin
from .trade import TradeMixin
from .forge import ForgeMixin
from .theft import TheftMixin
from .status import StatusMixin
from .bank import BankMixin
from .sect import SectMixin
from .library import LibraryMixin
from .pets import PetMixin
from .combatview import CombatViewMixin


def default_save_path():
    return Path(os.environ.get("MURIM_HOME", Path.home() / ".murim")) / "save.json"


class Game(CombatViewMixin, PetMixin, LibraryMixin, SectMixin, BankMixin, StatusMixin, TheftMixin, ForgeMixin, TradeMixin, CardMixin, LoreMixin, StoryMixin, HuntMixin, TechMixin, GroupMixin, PopulationMixin, CraftMixin, ItemsMixin, SocialMixin, ActionsMixin, CombatMixin, Core):
    @classmethod
    def new(cls, name="Wanderer", seed=None, path=None, narrator=None):
        seed = seed if seed is not None else random.randrange(1 << 30)
        rng = random.Random(seed)
        w = {}
        gen.gen_skeleton(w, rng)
        legacy = cls._load_legacy(path)
        con_key = rules.roll_constitution(rng, legacy["virtue"], legacy["sin"])
        con = CONSTITUTIONS[con_key]
        base = rules.roll_start_stats(random.Random(f"{seed}:stats"))                 # private dice: the rest of the seed's world is unchanged
        stats = {k: max(2, base[k] + con["mods"].get(k, 0)) for k in STATS}
        destiny, insight = rng.randint(1, 20), rng.randint(1, 20)
        destiny, insight = min(25, destiny + con.get("destiny", 0)), min(25, insight + con.get("insight", 0))
        species = rules.roll_species(random.Random(f"{seed}:species"))              # private dice: a human's world is exactly as before
        S = SPECIES[species]
        stats = {k: max(2, v + S["mods"].get(k, 0)) for k, v in stats.items()}
        while sum(stats.values()) > rules.pool_cap(0, 0) - 1:                      # a bloodline never overfills the starting pool
            stats[max(stats, key=stats.get)] -= 1
        elem_cap = rules.roll_elem_cap(random.Random(f"{seed}:cap"), con)           # private dice again
        affinity = rules.roll_affinity(rng, con["elem"], species, elem_cap)
        elem = affinity[0]
        life = int(rules.roll_lifespan_years(rng, stats["fortitude"], destiny, con["life"]) * S["life"])
        # starting village: a tier-2 village well away from every sect seat
        hqs = [l for l in w["locations"].values() if l["tier"] >= 5]
        for _ in range(500):
            x, y = rng.uniform(30, WORLD_SIZE - 30), rng.uniform(30, WORLD_SIZE - 30)
            if all(math.hypot(x - h["x"], y - h["y"]) >= 35 for h in hqs):
                break
        start = gen.make_location(w, rng, x, y, 2)
        gen.gen_location_detail(w, rng, start, 0, force=("inn", "herbalist", "job_board", "general_trader", "blacksmith"),
                                kin=species)     # non-humans wake among their own people
        sl = w["locations"][start]
        sl["first_visit_day"] = sl["last_visit_day"] = 0
        p = {"name": name, "stats": stats, "inner_qi": 1.0, "destiny": destiny, "insight": insight, "con": con_key,
             "element": elem, "affinity": affinity, "elem_cap": elem_cap, "species": species, "deeds": {"virtue": 0.0, "sin": 0.0}, "techniques": {}, "slots": [], "fx": [], "exposure": 0.0, "journey": None, "lifespan_days": life * 365, "birth_day": -16 * 365, "hp": 1, "qi": 0, "deviation": 0.0,
             "realm": 0, "layer": 0, "meter": 0.0, "stat_xp": {}, "mastery": {}, "inventory": {},
             "equipped": {"weapon": None, "armor": None, "offhand": None}, "pets": [], "money": START_PURSE, "loc": start, "start_loc": start,
             "known": [start], "visited": [start], "sect": None, "sect_rank": 0, "sect_pts": 0, "sect_aff": {}, "fac_aff": {}, "bounty": 0,
             "injured_until": -1, "fate_used_day": -9999, "kills": 0, "tutorial_until": 14, "hints": [], "warned": [], "lore": {"heal_hp": 2}, "lore_try": {},
             "recent_pills": [], "last_prayer_day": -999, "hard_today": False}
        state = {"version": SAVE_VERSION, "seed": seed, "day": 0, "player": p, "world": w, "quests": {},
                 "combat": None, "log": [], "dead": False}
        g = cls(state, path, narrator)
        g.rng = rng
        sword = gen.gen_item(w, rng, 1, kind="weapon", rarity="common", category="Sword")
        pill = gen.gen_item(w, rng, 1, kind="medicine", rarity="common", effect="heal_hp")
        g._give(sword)
        g._give(pill)
        p["equipped"]["weapon"] = sword
        d = g.pd()
        p["hp"], p["qi"] = d["max_hp"], d["max_qi"]
        g.save()
        return g

    @staticmethod
    def _legacy_path(path):
        return Path(path).parent / "legacy.json" if path else None

    @classmethod
    def _load_legacy(cls, path):
        lp = cls._legacy_path(path)
        try:
            d = json.loads(lp.read_text()) if lp and lp.exists() else {}
        except Exception:
            d = {}
        return {"virtue": float(d.get("virtue", 0)), "sin": float(d.get("sin", 0)), "lives": int(d.get("lives", 0))}

    @staticmethod
    def _upgrade_to_stat_pool(state):
        """Version 1 saves multiplied stats by 3 per realm. Re-express them on the pool scale so nothing is lost or wildly inflated."""
        import random
        rng = random.Random(state.get("seed", 0))
        p = state["player"]
        cap = rules.pool_cap(p["realm"], p["layer"])
        tot = sum(p["stats"].values())
        target = max(min(tot, cap), 0.85 * cap) if p["realm"] > 0 else min(tot, cap)
        scale = target / tot
        p["stats"] = {k: max(5, min(rules.stat_cap(p["realm"], p["layer"]), int(round(v * scale)))) for k, v in p["stats"].items()}
        for it in state["world"]["items"].values():            # item power moves from 3^tier to the gentle tier curve
            t = it.get("tier", 1)
            f = TIER_SCALE[t - 1] / 3 ** (t - 1)
            for key in ("power", "poise_bonus", "potency"):
                if key in it:
                    it[key] = round(it[key] * f, 2)
        for n in state["world"]["npcs"].values():
            gen.restat(n, rng)
            n["gear"] = {"weapon_power": round(3 * TIER_SCALE[n["realm"]] * rng.uniform(0.8, 1.2) * (0.5 if n["type"] == "beast" else 1.0), 1),
                         "armor": round(0.4 * TIER_SCALE[n["realm"]] * rng.uniform(0.5, 1.2), 1)}
            n.pop("gear_items", None)
        state["version"] = 2

    @classmethod
    def load(cls, path, narrator=None):
        path = Path(path)
        try:
            state = json.loads(path.read_text())
        except (ValueError, OSError):                      # damaged save: fall back to the backup
            bak = path.with_suffix(".bak")
            if not bak.exists():
                raise
            state = json.loads(bak.read_text())
        if state.get("version", 1) < 2:
            cls._upgrade_to_stat_pool(state)
        for it in state["world"]["items"].values():          # older saves: give every item its durability / shelf life
            gen.finish_item(it)
        for t in state["world"].get("techniques", {}).values():        # older saves: arts gain scales, cooldown and effects
            gen.upgrade_technique(t)
        pl = state["player"]
        if "affinity" not in pl:                                 # older saves: element and constitution become the affinity
            con_e = CONSTITUTIONS[pl["con"]]["elem"]
            pl["affinity"] = list(dict.fromkeys([pl["element"]] + ([con_e] if con_e in ELEMENTS else []))) if pl["element"] in ELEMENTS else ["Fire"]
            pl["element"] = pl["affinity"][0]
        pl.setdefault("deeds", {"virtue": 0.0, "sin": 0.0})
        pl.setdefault("pets", [])
        pl.setdefault("techniques", {})
        pl.setdefault("fx", [])
        pl["equipped"].setdefault("offhand", None)
        pl.setdefault("sect_rank", 0)
        pl.setdefault("sect_pts", 0)
        pl.setdefault("slots", [])
        pl.setdefault("exposure", 0.0)
        pl.setdefault("journey", None)
        pl.setdefault("lore", {"heal_hp": 2})
        pl.setdefault("lore_try", {})
        g = cls(state, path, narrator)
        for iid in list(state["player"]["inventory"]):
            g._stamp(iid)
        return g

    def intro(self):
        p, con = self.p, CONSTITUTIONS[self.p["con"]]
        loc, d = self.loc(), self.pd()
        sects = ", ".join(f"{s['name']} ({s['allegiance']})" for s in self.w["sects"].values())
        folk = [self.npc(i) for i in loc["residents"] if self.npc(i) and self.npc(i)["is_alive"]]
        keeper = next((n for n in folk if n["building"] == "inn"), None)
        stats = " ".join(f"{k[:3].upper()} {p['stats'][k]}" for k in STATS)
        heard = self._overheard(loc)
        memories = (f"[memories] Memories of this body flood the character's mind: sixteen years of life in {loc['name']}"
                    + (f", {keeper['name']}'s face at the inn" if keeper else "") + ", the lanes, the shrine and the faces of the neighbours, and the plain knowledge of what a mending pill is for.")
        sp = rules.species_of(p)
        kin = (f" They are {SPECIES[sp]['desc']}, and this is a village of their own people; the neighbours share their blood."
               if sp != "human" else "")
        return (f"[OPENING SCENE: dramatise it in this order. The character wakes; memories of this body flood their mind; then they take stock of the body, the pack and the village.]\n"
                f"{p['name']}, sixteen, wakes in {loc['name']} ({TIERS[loc['tier']]['name']}, {loc['allegiance'].lower()} lands), a quiet village far from the great powers.{kin}\n"
                f"{memories}\n"
                f"Body: {stats} (every point from here on must be earned), HP {p['hp']}, Qi {p['qi']}. Born with the {con['name']}: {con['desc']} "
                f"Qi leans toward {' and '.join(p['affinity'])}. The house you woke in is yours, with a chest at the foot of the bed for keeping things (`vault`). Pack: a plain sword, a mending pill, {rules.money_str(p['money'])}. "
                f"Nearby: {keeper['name'] + ' keeps the inn; ' if keeper else ''}{len(folk)} villagers; buildings: {', '.join(loc['buildings'])}.\n"
                f"{heard}\nTales name the great powers of the jianghu: {sects}, and the Heavenly Court. Nobody knows how many years they have; make them count.")
