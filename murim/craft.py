"""Craftsmen: show them a material and they quote what they can make (exact stat ranges, price, days);
show them worn gear and they quote a repair. Python decides every number; luck (Destiny) and the
craftsman's tier shape the quality roll."""
from .data import *
from . import rules, gen
from .social import GOOD

SMITH = {"hide": [("armor", None)], "bone": [("weapon", "Mace"), ("weapon", "Blade")], "fang": [("weapon", "Dagger"), ("weapon", "Fists")]}
ALCH = {"gall": [("medicine", "heal_hp"), ("medicine", "cure_deviation"), ("medicine", "cure_status")],
        "core": [("medicine", "restore_qi"), ("medicine", "boost_meter"), ("medicine", "stat_xp")],
        "herb": [("medicine", "heal_hp"), ("medicine", "restore_qi")]}
TRADES = {"blacksmith": SMITH, "alchemist": ALCH, "herbalist": {"herb": ALCH["herb"]}}
NEED = {"herb": 2}


def _clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


class CraftMixin:
    # ------------------------------------------------------------ who and how good
    def _craftsmen(self):
        out = []
        for rid in self.loc()["residents"]:
            n = self.npc(rid)
            if n and n["is_alive"] and n["role"] in TRADES and n.get("building") in self.loc()["buildings"]:
                out.append(n)
        return out

    def _craft_tier(self, n):
        return max(1, min(8, max(1, self.loc()["tier"] - 1) + n["realm"]))

    def _price_mult(self, n):
        return TIERS[max(1, self.loc()["tier"])]["mult"] * GOOD.get(rules.attitude_state(self.attitude(n)), 1.0) * (0.9 + n["leanings"]["greed"] / 500)

    @staticmethod
    def _q_range(margin):
        lo = 0.75 + 0.03 * min(margin, 5)
        return lo, lo + 0.2

    def _roll_q(self, lo, hi, luck_sign=1):
        d = self.p["destiny"]
        u = self.rng.random()
        shifted = _clamp(u + luck_sign * (d - 10) * 0.015)
        return lo + (hi - lo) * shifted, u, d

    # ------------------------------------------------------------ options
    def _options_for(self, n, iid):
        it = self.item(iid)
        ct, pm = self._craft_tier(n), self._price_mult(n)
        opts = []
        if it["kind"] in ("weapon", "armor"):
            if n["role"] != "blacksmith":
                return [], f"{n['name']} doesn't repair gear."
            if it["dur"] >= it["max_dur"]:
                return [], f"{it['name']} is in perfect shape."
            if ct < it["tier"]:
                return [], f"{n['name']} (craft tier {ct}) cannot mend tier-{it['tier']} work; seek a finer smith."
            key = "power" if it["kind"] == "weapon" else "poise_bonus"
            lo, hi = REPAIR_LOSS[it["rarity"]]
            old = it[key]
            miss = 1 - self._dur_pct(it)
            price = max(1, int(it["value"] * (0.15 + 0.35 * miss) * pm))
            f = (lambda x: f"{x:.1f}") if old >= 10 else (lambda x: f"{x:.2f}")
            opts.append(dict(kind="repair", label=f"repair to 100% durability; {key.replace('_', ' ')} {f(old)} → {f(old * (1 - hi))}–{f(old * (1 - lo))} (−{lo * 100:.0f}–{hi * 100:.0f}% each repair)",
                             price=price, days=1, need=0, iid=iid))
            return opts, ""
        key = "herb" if it["kind"] == "herb" else it.get("part") if it["kind"] == "material" else None
        recipes = TRADES[n["role"]].get(key)
        if not recipes:
            return [], f"{n['name']} ({n['role']}) has no use for that."
        if ct < it["tier"]:
            return [], f"{n['name']} (craft tier {ct}) cannot work tier-{it['tier']} material; seek a finer craftsman."
        need = NEED.get(key, 1)
        lo, hi = self._q_range(ct - it["tier"])
        tier, rar = it["tier"], it["rarity"]
        sp = it.get("species", "")
        fresh = self._fresh(it)
        for kind, det in recipes:
            acls = None
            if kind == "weapon":
                base = rules.weapon_power(tier, rar)
                dur = rules.max_durability(tier, rar)
                name = f"{sp.title()} {PART_NAME[key]} {WEAPON_BASE[det][0]}"
                stats = (f"pow {base * lo:.1f}–{base * hi:.1f}, dur {dur * lo:.0f}–{dur * hi:.0f}, {WEAPON_TRAITS[WEAPON_BASE[det][0]]['short']}, req "
                         + (", ".join(f"{a.title()} {b}" for a, b in WEAPON_REQ[det].items()) or "none"))
            elif kind == "armor":
                noun = ARMOR_NOUN[(tier - 1) // 2]
                acls = ARMOR_NOUN_CLASS[noun]
                ac = ARMOR_CLASSES[acls]
                base = rules.armor_power(tier, rar) * ac["poise"]
                dur = rules.max_durability(tier, rar) * ac.get("dur", 1.0)
                name = f"{sp.title()} Hide {noun}"
                stats = f"poise+{base * lo:.1f}–{base * hi:.1f}, dur {dur * lo:.0f}–{dur * hi:.0f}, {ac['short']}"
            else:
                base = TIER_SCALE[tier - 1] * RARITY_MULT[rar] * (0.5 + 0.5 * fresh)
                if key == "herb" and self._lore_entry(it)["hidden"] == "potent_brew":
                    base *= 1.15
                name = f"{ITEM_TIER_PREFIX[tier]} {MED_NAMES[det]}"
                stats = f"potency {base * lo:.1f}–{base * hi:.1f} ({det.replace('_', ' ')})" + (", herb freshness lowers it" if key == "herb" and fresh < 1 else "")
            value = rules.item_value(kind, tier, rar)
            opts.append(dict(kind="make", make=kind, detail=det, label=f"{name}: {stats}", name=name, base=base, lo=lo, hi=hi, tier=tier, rarity=rar,
                             price=max(1, int(value * 0.5 * pm)), days=1 + tier // 2, need=need, iid=iid, species=sp, part=key, acls=acls))
        return opts, ""

    def _all_options(self, iid):
        res, notes = [], []
        for n in self._craftsmen():
            if self._locked(n):
                notes.append(f"{n['name']} wants nothing to do with you.")
                continue
            opts, why = self._options_for(n, iid)
            if why:
                notes.append(why)
            res += [(n, o) for o in opts]
        return res, notes

    # ------------------------------------------------------------ commands
    def show_quote(self, item_id):
        iid = str(item_id).strip()
        if iid not in self.p["inventory"]:
            return self._fail("You don't have that.")
        if not self._craftsmen():
            return self._fail("There is no blacksmith or alchemist here.")
        it = self.item(iid)
        if it["kind"] in ("medicine", "herb") and self._lore_level(it) < 2:
            return self._fail("You don't know what that is well enough to ask. `identify` it, or have it `appraise`d first.")
        res, notes = self._all_options(iid)
        lines = []
        for k, (n, o) in enumerate(res, 1):
            have = self.p["inventory"][iid]
            need = f" · needs {o['need']} (you have {have})" if o["need"] > 1 else ""
            lines.append(f"{k}) {o['label']} · {rules.money_str(o['price'])} · {o['days']}d{need}  [{n['name']}, craft tier {self._craft_tier(n)}]")
        if not lines:
            notes = [x for x in notes if "has no use for that" not in x]
            return self._finish(True, f"No craftsman here can make anything of {self.iname(it)}. " + " ".join(notes), kind="quote")
        return self._finish(True, f"{it['name']} ({self._stat_line(it)}):\n" + "\n".join(lines) + "\n→ craft " + iid + " <number>", kind="quote")

    def craft(self, item_id, choice=1):
        p = self.p
        iid = str(item_id).strip()
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        if iid not in p["inventory"]:
            return self._fail("You don't have that.")
        if self.item(iid)["kind"] in ("medicine", "herb") and self._lore_level(self.item(iid)) < 2:
            return self._fail("You don't know what that is well enough to work with it. `identify` it, or have it `appraise`d first.")
        res, notes = self._all_options(iid)
        if not res:
            return self._fail("Nobody here can do anything with that. " + " ".join(notes))
        if not 1 <= choice <= len(res):
            return self._fail(f"Choose 1–{len(res)} (see 'show {iid}').")
        n, o = res[choice - 1]
        it = self.item(iid)
        if p["money"] < o["price"]:
            return self._fail(f"Too expensive: {rules.money_str(o['price'])}.")
        if o["need"] > p["inventory"][iid]:
            return self._fail(f"Needs {o['need']} of them; you have {p['inventory'][iid]}.")
        p["money"] -= o["price"]
        if o["kind"] == "repair":
            lo, hi = REPAIR_LOSS[it["rarity"]]
            key = "power" if it["kind"] == "weapon" else "poise_bonus"
            u = self.rng.random()
            loss = lo + (hi - lo) * _clamp(u - (p["destiny"] - 10) * 0.015)
            old = it[key]
            it[key] = round(old * (1 - loss), 1)
            it["dur"], it["repairs"], it["warned"] = it["max_dur"], it.get("repairs", 0) + 1, False
            self.rolls.append(f"Repair: loss range {lo * 100:.0f}–{hi * 100:.0f}% ({it['rarity']}); luck Destiny {p['destiny']} shifts it; rolled {u * 100:.0f} → −{loss * 100:.1f}%")
            msg = f"{n['name']} mends {it['name']}: durability restored, {key.replace('_', ' ')} {old:.1f} → {it[key]}."
            new = None
        else:
            q, u, d = self._roll_q(o["lo"], o["hi"])
            self.rolls.append(f"Craft: quality range ×{o['lo']:.2f}–{o['hi']:.2f} (craftsman tier {self._craft_tier(n)} vs material tier {o['tier']}); luck Destiny {d} shifts the roll; rolled {u * 100:.0f} → ×{q:.2f}")
            new = gen.gen_item(self.w, self.rng, o["tier"], kind=o["make"], rarity=o["rarity"],
                               category=o["detail"] if o["make"] == "weapon" else None, effect=o["detail"] if o["make"] == "medicine" else None)
            ni = self.item(new)
            ni["name"] = o["name"]
            if o["make"] == "weapon":
                b = WEAPON_BASE[o["detail"]][0]
                ni["base"] = b
                ni["weight"] = round((WEAPON_WEIGHT[o["detail"]] + 0.3 * ni["tier"]) * WEAPON_TRAITS[b]["weight"], 1)
                ni["power"] = round(o["base"] * q, 1)
            elif o["make"] == "armor":
                acls = o.get("acls") or rules.armor_class_of(o["name"]) or "leather"
                ac = ARMOR_CLASSES[acls]
                ni["armor_class"] = acls
                ni["weight"] = round((3 + ni["tier"] * 1.2) * ac["weight"], 1)
                ni["max_dur"] = ni["dur"] = max(1, round(rules.max_durability(ni["tier"], ni["rarity"]) * ac.get("dur", 1.0)))
                ni["poise_bonus"] = round(o["base"] * q, 1)
            else:
                ni["potency"] = round(o["base"] * q, 2)
            if ni.get("max_dur"):
                ni["max_dur"] = ni["dur"] = max(1, round(ni["max_dur"] * q))
            ni["description"] = f"Made by {n['name']} from {it['name']}."
            self._remove_item(iid, o["need"])
            self._give(new)
            msg = f"{n['name']} crafts {ni['name']} ({self._stat_line(ni)})."
        self._run_days(o["days"])
        return self._finish(True, msg + f" (paid {rules.money_str(o['price'])}, {o['days']} day(s))", kind="craft", item=new)

    def repair(self, item_id):
        iid = str(item_id).strip()
        if iid not in self.p["inventory"] or self.item(iid)["kind"] not in ("weapon", "armor"):
            return self._fail("Name a weapon or armor you carry.")
        res, notes = self._all_options(iid)
        if not res:
            return self._fail("No smith here can repair that. " + " ".join(notes))
        return self.craft(iid, 1)
