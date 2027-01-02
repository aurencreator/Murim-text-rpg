"""Item lifecycle: durability (gear is destroyed at 0), rot (herbs, gall), dispersal (pills), containers."""
import copy
from .data import *
from . import rules, gen


class ItemsMixin:
    # ------------------------------------------------------------ age / freshness
    def _stamp(self, iid):
        it = self.item(iid)
        if it.get("shelf") and "since" not in it:
            it["aged"], it["since"], it["stored_in"] = 0.0, self.day, None

    def _age(self, it):
        s = it.get("since")
        return it.get("aged", 0.0) + (self.day - s if s is not None else 0)

    def _fresh(self, it):
        """1.0 = brand new, 0.0 = rotten or fully dispersed. Items without a shelf life are always 1.0."""
        sh = it.get("shelf")
        return 1.0 if not sh else max(0.0, 1.0 - self._age(it) / sh)

    def _condition(self, it):
        """Below 25% durability gear performs worse: x1.0 at 25%, x0.6 at 0%."""
        pct = self._dur_pct(it)
        return 1.0 if pct >= 0.25 else 0.6 + 1.6 * pct

    def _dur_pct(self, it):
        return it["dur"] / it["max_dur"] if it.get("max_dur") else 1.0

    def _clone(self, iid):
        src = self.item(iid)
        it = copy.deepcopy(src)
        it["id"] = gen.new_id(self.w, "itm")
        for k in ("aged", "since", "stored_in", "warned"):
            it.pop(k, None)
        if it.get("max_dur"):
            it["dur"] = it["max_dur"]
        self.w["items"][it["id"]] = it
        return it["id"]

    def _rot_word(self, it):
        return "rots away" if (it["kind"] == "herb" or it.get("part") in ("gall", "meat")) else "has dispersed"

    def _sweep(self):
        """Remove spoiled stuff from the pack; warn once when something is nearly gone."""
        inv = self.p["inventory"]
        for iid in list(inv):
            it = self.item(iid)
            if not it.get("shelf"):
                continue
            f = self._fresh(it)
            if f <= 0:
                self._remove_item(iid, inv[iid])
                self._note(f"✖ Your {self.iname(it)} {self._rot_word(it)}.")
            elif f < 0.25 and not it.get("warned"):
                it["warned"] = True
                self._note(f"⚠ {self.iname(it)} is nearly spoiled ({f * 100:.0f}% left).")

    # ------------------------------------------------------------ wear
    def _wear(self, iid, amount):
        """Gear loses durability when used; at 0 it is destroyed. Returns True if it broke."""
        if not iid or iid not in self.p["inventory"]:
            return False
        it = self.item(iid)
        if not it.get("max_dur"):
            return False
        it["dur"] -= amount
        if it["dur"] <= 0:
            self._remove_item(iid, self.p["inventory"].get(iid, 1))
            self._note(f"✖ Your {it['name']} shatters!")
            return True
        if it["dur"] / it["max_dur"] < 0.25 and not it.get("warned"):
            it["warned"] = True
            self._note(f"⚠ {it['name']} is badly worn ({self._dur_pct(it) * 100:.0f}%).")
        return False

    # ------------------------------------------------------------ descriptions
    @staticmethod
    def _ax(it):
        a = it.get("affix")
        return f", {a['name'].lower()}: {a['short']}" if a else ""

    def _elem_note(self, it):
        st = self._elem_state(it)
        if not st:
            return ""
        el = it["affix"]["element"]
        return {"awake": f"its {el} is awake for you",
                "asleep": f"its {el} sleeps: you do not hold {el}, so it is only a fine blade in your hands",
                "rejects": f"its {el} sleeps and the blade resists you, since your body holds its opposite (x{ELEM_WEAPON_REJECT} power)"}[st]

    def _stat_line(self, it, full=False, known=False):
        k = it["kind"]
        if not known and k in ("medicine", "herb") and self._lore_level(it) < 2:
            s = self._unknown_line(it)
        elif k == "weapon":
            wt = WEAPON_TRAITS.get(it.get("base"))
            s = f"{it['category']} pow {it['power']}{', ' + wt['short'] if wt else ''}{self._ax(it)}, dur {self._dur_pct(it) * 100:.0f}%" + (f" (worn, works at {self._condition(it) * 100:.0f}%)" if self._condition(it) < 1 else "")
        elif k == "armor":
            ac = ARMOR_CLASSES.get(it.get("armor_class"))
            s = f"poise+{it['poise_bonus']}{', ' + ac['short'] if ac else ''}{self._ax(it)}, dur {self._dur_pct(it) * 100:.0f}%" + (f" (worn, works at {self._condition(it) * 100:.0f}%)" if self._condition(it) < 1 else "")
        elif k == "medicine":
            s = f"{it['effect'].replace('_', ' ')}, potency {self._fresh(it) * 100:.0f}%" + self._hidden_tag(it)
        elif k == "breakthrough":
            s = f"for {REALMS[it['for_realm']]}, potency {self._fresh(it) * 100:.0f}%"
        elif k == "herb":
            s = f"tier {it['tier']}, fresh {self._fresh(it) * 100:.0f}%"
        elif k == "material":
            s = f"{it['part']} T{it['tier']} {it['rarity']}" + (f", fresh {self._fresh(it) * 100:.0f}%" if it.get("shelf") else "")
        elif k == "container":
            s = f"holds {it['cap']} pills"
        elif k == "manual":
            t = self.w["techniques"][it["technique"]]
            s = f"{self._tech_tag(t)}{', FORBIDDEN' if t['forbidden'] else ''}, needs {REALMS[t['tier'] - 1]}"
        else:
            s = ""
        if it.get("stored_in"):
            s += " (in vial)"
        if full:
            req = ", ".join(f"{a.title()} {b}" for a, b in it.get("req_stats", {}).items())
            s += f" | {it['rarity']} T{it['tier']} | {it['weight']:.1f}kg | worth {rules.money_str(it['value'])}"
            if it["req_realm"]:
                s += f" | needs {REALMS[it['req_realm']]}"
            if req:
                s += f" | needs {req}"
            if it.get("repairs"):
                s += f" | repaired {it['repairs']}x"
        return s

    def inspect(self, item_id):
        return self.item_card(item_id)

    # ------------------------------------------------------------ containers
    def _vial_free(self, cid):
        used = sum(n for i, n in self.p["inventory"].items() if self.item(i).get("stored_in") == cid)
        return self.item(cid)["cap"] - used

    def store(self, pill_id, vial_id=None):
        p = self.p
        if pill_id not in p["inventory"]:
            return self._fail("You don't have that.")
        it = self.item(pill_id)
        if it["kind"] not in ("medicine", "breakthrough"):
            return self._fail("Only pills can be sealed in a vial.")
        if it.get("stored_in"):
            return self._fail("It is already in a vial.")
        vials = [vial_id] if vial_id else [i for i in p["inventory"] if self.item(i)["kind"] == "container"]
        vials = [v for v in vials if v in p["inventory"] and self.item(v)["kind"] == "container" and self._vial_free(v) > 0]
        if not vials:
            return self._fail("You have no vial with room. Herbalists and alchemists sell jade vials.")
        cid = vials[0]
        k = min(p["inventory"][pill_id], self._vial_free(cid))
        tid = pill_id
        if k < p["inventory"][pill_id]:                       # split the stack
            tid = self._clone(pill_id)
            for f in ("aged", "since"):
                self.item(tid)[f] = it.get(f)
            self.item(tid)["warned"] = it.get("warned", False)
            self.item(tid)["stored_in"] = None
            p["inventory"][pill_id] -= k
            p["inventory"][tid] = k
        t = self.item(tid)
        t["aged"], t["since"], t["stored_in"] = self._age(t), None, cid
        return self._finish(True, f"You seal {k}x {self.iname(t)} in {self.item(cid)['name']}. It will not disperse while stored.", kind="store")

    def take(self, pill_id):
        it = self.item(pill_id) if pill_id in self.p["inventory"] else None
        if not it or not it.get("stored_in"):
            return self._fail("That isn't in a vial.")
        it["since"], it["stored_in"] = self.day, None
        return self._finish(True, f"You take {self.iname(it)} out of its vial. It will start to disperse again.", kind="take")
