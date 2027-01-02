"""Item cards: one compact, honest sheet for any item, like an NPC's. What it shows depends on what the character knows
(see lore.py): an unidentified pill gets only its look, hint and anything a seller claimed."""
from .data import *
from . import rules
from .craft import TRADES, NEED

KIND_LABEL = {"weapon": "weapon", "armor": "armour", "medicine": "pill", "herb": "herb", "material": "material", "container": "vial",
              "manual": "manual", "breakthrough": "breakthrough pill", "package": "parcel"}


class CardMixin:
    def _effect_text(self, effect, pot, stat=None, hi=None):
        """What a pill of this effect and potency would do to you right now; with `hi`, a range up to that potency."""
        p, d = self.p, self.pd()
        ratio = lambda x: max(0.1, min(3.0, x / TIER_SCALE[p["realm"]]))
        span = lambda f: (f"{f(pot)}" if hi is None or f(hi) == f(pot) else f"{f(pot)}–{f(hi)}")
        if effect == "heal_hp":
            return f"restores about {span(lambda x: int(ratio(x) * 0.4 * d['max_hp']))} health"
        if effect == "restore_qi":
            return f"restores about {span(lambda x: int(ratio(x) * 0.4 * d['max_qi']))} qi"
        if effect == "boost_meter":
            return f"adds about {span(lambda x: round(max(5, 20 * ratio(x))))}% to your cultivation progress"
        if effect == "cure_deviation":
            return f"eases about {span(lambda x: round(max(3, 10 * ratio(x))))}% of qi deviation"
        if effect == "extend_lifespan":
            return f"adds about {span(lambda x: int(180 * x))} days to your life"
        if effect == "cure_status":
            return "clears poisons, burns, bleeding and other afflictions (up to its own tier)"
        if effect == "conceal":
            return f"seals your breath and pulse for about {span(lambda x: int(20 + 10 * x))} days"
        return f"tempers your {stat or 'might'} (about {span(lambda x: round(ratio(x) * 60))}% of the next point)"

    def _effect_preview(self, it):
        """What this pill would do to you right now (mirrors _apply_item; a test keeps them in step)."""
        if it["effect"] == "grant_element":
            return f"binds {it['element'].lower()} to your qi (it can fail and tear at you; opposed elements refuse to share a body" + (" unless bridged" if not it.get("bridge") else "; this one bridges them") + ")"
        if it["effect"] == "teach_art":
            return f"teaches the {self.w['techniques'].get(self.w.get('catalog_made', {}).get(it['art']), {}).get('name') or 'art sealed inside it'} and binds {it['grant'].lower()} qi to you"
        pot = it["potency"] * self._fresh(it)
        if it["effect"] in DOSE_EFFECTS:   # the body takes up a range of the nominal dose
            lo, hi = RARITY_DOSE[it["rarity"]]
            b = self._dose_boost()[1]
            return self._effect_text(it["effect"], pot * lo * b, it.get("stat"), hi=pot * hi * b)
        return self._effect_text(it["effect"], pot, it.get("stat"))

    def _recipes_text(self, it):
        """What craftsmen can make of it, and how the craftsman's tier changes the result."""
        key = "herb" if it["kind"] == "herb" else it.get("part") if it["kind"] == "material" else None
        if not key:
            return []
        lines, tier, rar, sp = [], it["tier"], it["rarity"], it.get("species", "")
        for role, table in TRADES.items():
            for kind, det in table.get(key, []):
                lo0, hi0 = self._q_range(0)
                lo3, hi3 = self._q_range(3)
                if kind == "weapon":
                    base = rules.weapon_power(tier, rar)
                    what = f"{sp.title()} {PART_NAME[key]} {WEAPON_BASE[det][0]} (power {base * lo0:.1f}–{base * hi0:.1f}; with a tier-{tier + 3} smith {base * lo3:.1f}–{base * hi3:.1f})"
                elif kind == "armor":
                    noun = ARMOR_NOUN[(tier - 1) // 2]
                    ac = ARMOR_CLASSES[ARMOR_NOUN_CLASS[noun]]
                    base = rules.armor_power(tier, rar) * ac["poise"]
                    what = f"{sp.title()} Hide {noun} (poise +{base * lo0:.1f}–{base * hi0:.1f}; tier-{tier + 3} smith {base * lo3:.1f}–{base * hi3:.1f}; {ac['short']})"
                else:
                    base = TIER_SCALE[tier - 1] * RARITY_MULT[rar] * (0.5 + 0.5 * self._fresh(it))
                    what = (f"{ITEM_TIER_PREFIX[tier]} {MED_NAMES[det]}: {self._effect_text(det, base * lo0, hi=base * hi0)}"
                            f"; from a tier-{tier + 3} {role}, {self._effect_text(det, base * lo3, hi=base * hi3)}")
                need = f", needs {NEED[key]} of them" if NEED.get(key, 1) > 1 else ""
                lines.append(f"{role}: {what}{need}")
        if lines:
            lines.append(f"A craftsman's tier must be at least {tier}; a better one makes it better, and your luck shifts the roll.")
        return lines

    def item_card(self, item_id):
        iid = str(item_id).strip()
        p = self.p
        if iid not in p["inventory"]:
            stocked = next((e for sh in self._shops_here().values() for e in sh["stock"] if e["item"] == iid), None)
            if not stocked:
                return self._fail("You don't see that.")
        it = self.item(iid)
        k = it["kind"]
        known = self._lore_level(it) >= 2
        label = KIND_LABEL.get(k, k)
        rows = [f"{self.iname(it)} · {label} · tier {it['tier']} · {it['rarity']}" if k != "breakthrough" else f"{self.iname(it)} · {label} · {it['rarity']}"]
        if k in ("medicine", "herb") and not known:
            entry = self._lore_entry(it)
            rows.append(f"Looks: {entry['look']}. You don't know what it is.")
            if self._lore_level(it) >= 1:
                rows.append("A hint: " + self._unknown_line(it).split(";")[0])
            c = p.setdefault("claims", {}).get(self._lore_key(it))
            if c and self.npc(c["npc"]):
                rows.append(f"{self.npc(c['npc'])['name']} said it was {c['text']}.")
            rows.append(f"Freshness: {self._fresh(it) * 100:.0f}%" + (" (sealed in a vial)" if it.get("stored_in") else ""))
            rows += self._price_lines(it, iid)
            rows.append(f"Weighs {it['weight']:.1f}kg")
            return self._finish(True, "\n".join(rows), kind="card", item=iid)
        rows.append(it.get("description", ""))
        # function
        if k == "medicine":
            rows.append("Function: " + self._effect_preview(it) + (f"; secret: {self._hidden_text(it)}" if self._lore_level(it) >= 3 and self._lore_entry(it)["hidden"] else ""))
        elif k == "herb":
            rows.append("Function: a reagent; raw it does nothing. Alchemists and herbalists brew it into pills." + (f" Secret: {self._hidden_text(it)}." if self._lore_level(it) >= 3 and self._lore_entry(it)["hidden"] else ""))
        elif k == "weapon":
            cur = p["equipped"].get("weapon")
            diff = f" ({it['power'] - self.item(cur)['power']:+.1f} against your {self.item(cur)['name']})" if cur and cur != iid else ""
            wt = WEAPON_TRAITS.get(it.get("base"))
            rows.append(f"Function: {it['category']} weapon, power {it['power']}{diff}; {rules.melee_note(it['category'])}" + (f"; {wt['short']}" if wt else "") + (f"; {it['affix']['name'].lower()}: {it['affix']['short']}" if it.get("affix") else "") + (f"; {self._elem_note(it)}" if self._elem_state(it) else "") + (f"; chains up to {CHAIN_RULES[it['category']]['max']} extra strike{'s' if CHAIN_RULES[it['category']]['max'] > 1 else ''} on your Haste and luck" if it["category"] in CHAIN_RULES else "") + ("; two-handed" if rules.hands_of(it) == 2 else "; one-handed, can pair in the off-hand") + ".")
        elif k == "armor":
            cur = p["equipped"].get("armor")
            diff = f" ({it['poise_bonus'] - self.item(cur)['poise_bonus']:+.1f} against your {self.item(cur)['name']})" if cur and cur != iid else ""
            ac = ARMOR_CLASSES.get(it.get("armor_class")) or SHIELD_CLASSES.get(it.get("armor_class"))
            if it.get("slot") == "offhand":
                rows.append(f"Function: shield for the off-hand, guard {rules.guard_of(it):.2f}, poise +{it['poise_bonus']}" + (f"; {ac['short']}" if ac else "") + ".")
            else:
                rows.append(f"Function: armour, poise +{it['poise_bonus']}{diff}" + (f"; {ac['short']}" if ac else "") + (f"; {it['affix']['name'].lower()}: {it['affix']['short']}" if it.get("affix") else "") + ".")
        elif k == "material":
            rows.append(f"Function: raw {it['part']} from a {it.get('species', 'beast')}; craftsmen make gear or pills from it.")
        elif k == "container":
            rows.append(f"Function: holds {it['cap']} pills; pills inside never disperse.")
        elif k == "manual":
            t = self.w["techniques"][it["technique"]]
            rows.append(f"Function: teaches {t['name']} ({self._tech_tag(t)}{', FORBIDDEN' if t['forbidden'] else ''}).")
        elif k == "breakthrough":
            rows.append(f"Function: helps you pass out of {REALMS[it['for_realm']]}.")
        # needs
        need = []
        if it.get("req_realm"):
            need.append(REALMS[it["req_realm"]])
        need += [f"{a.title()} {b}" for a, b in it.get("req_stats", {}).items()]
        if need:
            rows.append("Needs: " + ", ".join(need))
        # condition and freshness
        if it.get("max_dur"):
            rows.append(f"Condition: {self._dur_pct(it) * 100:.0f}% durability" + (f", works at {self._condition(it) * 100:.0f}%" if self._condition(it) < 1 else "")
                        + (f"; mended {it['repairs']}x" if it.get("repairs") else "") + "; a smith can mend it, at a small loss of power each time")
        if it.get("shelf"):
            fr = self._fresh(it)
            left = int(it["shelf"] * fr)
            word = "rots" if (k == "herb" or it.get("part") in ("gall", "meat")) else "disperses"
            rows.append(f"Freshness: {fr * 100:.0f}%, about {left} days until it {word}" + ("; sealed in a vial, it will not age" if it.get("stored_in") else ""))
        # who can work it
        recipes = self._recipes_text(it)
        if recipes:
            rows.append("Can be worked by / made into:")
            rows += ["  " + r for r in recipes]
        elif k in ("weapon", "armor"):
            rows.append("Worked by: a blacksmith (repair).")
        rows += self._price_lines(it, iid)
        rows.append(f"Weighs {it['weight']:.1f}kg" + (f"; origin: {it['origin']}" if it.get("origin") else ""))
        return self._finish(True, "\n".join(r for r in rows if r), kind="card", item=iid)
