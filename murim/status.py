"""Status effects. Tiered: the same status at different tiers stacks, the same tier refreshes. Resisted by the target's own stats.
Works in combat (per round) and in the open world (damage over time lingers, two rounds per day, and never kills)."""
from .data import *
from . import rules

PHRASE = {"burn": ("is set ablaze", "are set ablaze"), "poison": ("is poisoned", "are poisoned"), "bleed": ("is bleeding", "are bleeding"),
          "freeze": ("is frozen stiff", "are frozen stiff"), "stun": ("is stunned", "are stunned"), "shock": ("is shocked", "are shocked"),
          "soak": ("is drenched", "are drenched"), "sap": ("has their strength sapped", "have your strength sapped"),
          "bind": ("is bound by roots", "are bound by roots"), "crush": ("has their guard crushed", "have your guard crushed"),
          "rend": ("is rent open", "are rent open"), "fracture": ("is fractured", "are fractured"), "dread": ("is gripped by dread", "are gripped by dread")}


class StatusMixin:
    # ------------------------------------------------------------ art helpers (tier is the art's own)
    def _art_over(self, t):
        """True when the art is a realm above yours: you can learn it, but it runs at half power."""
        return bool(t) and (t["tier"] - 1) > self.p["realm"]

    def _art_power(self, t):
        return rules.tech_power(t["tier"] - 1) * (OVER_REALM_POWER if self._art_over(t) else 1.0)

    # ------------------------------------------------------------ applying
    def _fx_add(self, lst, status, tier, basis, name):
        """Put a status on a list, no roll. Returns a line (or '' if a stronger one of the same control status already holds)."""
        lib = STATUS_LIB[status]
        if status == "poison" and lst is self.p.get("fx"):
            self.p["poisoned"] = self.p.get("poisoned", 0) + 1                 # counts toward the Venom Tempering Rite
        tier = max(1, min(8, int(tier)))
        rounds = lib["rounds"] + (tier - 1) // 2
        d = max(1, int(basis * lib["coef"] * (1 + 0.1 * (tier - 1)))) if lib["kind"] == "dot" else 0
        me = name == "You"
        phrase = PHRASE[status][1 if me else 0]
        same = [f for f in lst if f["s"] == status]
        fresh = lib["kind"] != "dot"
        if lib["kind"] == "control":
            top = max(same, key=lambda f: f["t"], default=None)
            if top and top["t"] >= tier:
                top["left"], top["fresh"] = max(top["left"], rounds), fresh
                return f"{name} {phrase} again."
            lst[:] = [f for f in lst if f["s"] != status]
            lst.append({"s": status, "t": tier, "d": d, "left": rounds, "fresh": fresh})
            return f"{name} {phrase} (tier {tier})."
        for f in same:
            if f["t"] == tier:
                f["left"], f["d"], f["fresh"] = max(f["left"], rounds), max(f["d"], d), fresh
                return f"{name} {phrase} again (tier {tier} refreshed)."
        lst.append({"s": status, "t": tier, "d": d, "left": rounds, "fresh": fresh})
        stacked = bool(same)
        same = [f for f in lst if f["s"] == status]
        while len(same) > MAX_STATUS_TIERS:
            low = min(same, key=lambda f: f["t"])
            lst.remove(low)
            same.remove(low)
        return f"{name} {phrase} (tier {tier}{', stacking with the lower tier' if stacked else ''})."

    def _fx_apply(self, lst, status, tier, chance, basis, power, resist, name, src=""):
        """Try to inflict a status. chance x power/(power + resist x 0.35): an art far above the target's stat nearly always lands."""
        if lst is self.p.get("fx") and status in CONSTITUTIONS[self.p["con"]].get("resist", ()):
            self.rolls.append(f"{status.title()}: your body turns it aside")
            return ""
        cb = self.s.get("combat")
        if cb and lst is cb.get("fx_e") and cb.get("e_con") and status in CONSTITUTIONS[cb["e_con"]].get("resist", ()):
            self.rolls.append(f"{status.title()}: their body turns it aside")           # special bodies resist for enemies too
            return ""
        ch = chance * power / (power + resist * 0.35)
        if lst is self.p.get("fx") and status in ("bleed", "poison"):
            ch *= 1 - self._armor_trait("resist")                       # leather and the like turn some of it aside
        r = self.rng.random()
        self.rolls.append(f"{status.title()} T{tier}{' (' + src + ')' if src else ''} vs {name}: base {chance * 100:.0f}% × power {power:.1f}/"
                          f"(power + resist {resist:.0f}×0.35) = {ch * 100:.0f}%; rolled {r * 100:.0f} → {'afflicted' if r < ch else 'resisted'}")
        return self._fx_add(lst, status, tier, basis, name) if r < ch else ""

    # ------------------------------------------------------------ reading
    def _fx_has(self, lst, status):
        return any(f["s"] == status for f in lst)

    def _fx_mods(self, lst):
        """What the afflictions do to a fighter this round (the highest tier of each status counts)."""
        top = {}
        for f in lst:
            top[f["s"]] = max(top.get(f["s"], 0), f["t"])
        return {"dmg": min((0.9 - 0.02 * top["sap"]) if "sap" in top else 1.0, (0.85 - 0.02 * top["fracture"]) if "fracture" in top else 1.0),
                "haste": min((0.7 - 0.03 * top["freeze"]) if "freeze" in top else 1.0, (0.8 - 0.02 * top["bind"]) if "bind" in top else 1.0),
                "will": (0.8 - 0.02 * top["dread"]) if "dread" in top else 1.0,
                "poise": min((0.8 - 0.02 * top["crush"]) if "crush" in top else 1.0, 0.9 if "rend" in top else 1.0),
                "soak": (1.15 + 0.03 * top["soak"]) if "soak" in top else 1.0,
                "shock": "shock" in top, "stun": "stun" in top}

    def _fx_text(self, lst):
        return ", ".join(f"{f['s']} T{f['t']} ({max(1, f['left'])} round{'s' if f['left'] > 1 else ''} left)" for f in
                         sorted(lst, key=lambda f: (f["s"], -f["t"]))) or "none"

    # ------------------------------------------------------------ running down
    def _fx_round_end(self, lst, name, max_qi=0):
        """End of a combat round. Returns (damage, qi drained, lines). Fresh control/debuff statuses start counting next round."""
        dmg, drain, lines = 0, 0, []
        me = name == "You"
        for f in list(lst):
            lib = STATUS_LIB[f["s"]]
            if lib["kind"] == "dot":
                dmg += f["d"]
                lines.append(f"{name} {'suffer' if me else 'suffers'} {f['s']} ({f['d']}).")
            if f["s"] == "sap":
                drain += int(max_qi * (0.03 + 0.01 * f["t"]))
            if f.get("fresh") and lib["kind"] != "dot":
                f["fresh"] = False
            else:
                f["left"] -= 1
            if f["left"] <= 0:
                lst.remove(f)
        return dmg, drain, lines

    def _fx_settle(self):
        """After a fight only damage over time lingers."""
        self.p["fx"] = [f for f in self.p["fx"] if STATUS_LIB[f["s"]]["kind"] == "dot"]

    def _fx_clear(self, lst, max_tier=99):
        n = len(lst)
        lst[:] = [f for f in lst if f["t"] > max_tier]
        return n - len(lst)

    def _fx_day(self):
        """A day in the open world is two rounds of ticking. Lingering damage can wear you down but never kill you."""
        p = self.p
        for f in list(p["fx"]):
            n = min(f["left"], 2)
            if STATUS_LIB[f["s"]]["kind"] == "dot":
                p["hp"] = max(1, p["hp"] - f["d"] * n)
            f["left"] -= n if STATUS_LIB[f["s"]]["kind"] == "dot" else 2
            if f["left"] <= 0:
                p["fx"].remove(f)
                self._note(f"The {f['s']} runs its course.")

    # ------------------------------------------------------------ what enemies inflict
    def _enemy_status(self, n, kind, element=None):
        """(status, base chance) an enemy's blow may carry: the element they struck with on a technique, their style's habit on a plain blow."""
        if kind == "technique":
            s = ELEM_STATUS.get(element or n.get("element"))
            return (s, STATUS_ENEMY_CHANCE) if s else (None, 0)
        s = STYLE_STATUS.get(n["style"])
        return (s, STATUS_ENEMY_CHANCE) if s else (None, 0)

    # ------------------------------------------------------------ out of combat
    def channel(self, tid=None):
        """Use a support art between fights: it heals (or steadies your qi) and clears afflictions up to its tier."""
        p = self.p
        if self.s["combat"]:
            return self._fail("In a fight, use the art as your action.")
        t = self._known_tech(str(tid).strip().lower()) if tid else None
        if not t and not tid:
            t = next((self._tech(x) for x in p["slots"] if self._tech(x) and self._tech(x)["ttype"] == "support"), None)
        if not t or t["ttype"] != "support":
            return self._fail("Name a support art you know (channel <art id>).")
        if t.get("formation"):
            return self._fail(f"The {t['name']} is a formation: it needs a fight to lay its field over.")
        if p.get("channel_day") != self.day:
            p["channel_day"], p["channel_n"] = self.day, 0
        if p["channel_n"] >= 2:
            return self._fail("You are too drained to channel again today.")
        cost = self._tech_qi(t)
        if p["qi"] < cost:
            return self._fail(f"Not enough qi (need {cost}, have {p['qi']}).")
        d = self.pd()
        p["qi"] -= cost
        p["channel_n"] += 1
        pw = t["power_mult"] * (OVER_REALM_POWER if self._art_over(t) else 1.0) * self._art_fit(t) * SUPPORT_ELEM.get(t["element"], (None, 1.0))[1]
        if t["effect"] == "qi":
            gain = int(d["max_qi"] * 0.22 * pw)
            p["qi"] = min(d["max_qi"], p["qi"] + gain)
            msg = f"{t['name']} steadies your breath (+{gain} qi)."
        else:
            heal = int(d["max_hp"] * 0.12 * pw * (1 + 0.08 * t["tier"]))
            p["hp"] = min(d["max_hp"], p["hp"] + heal)
            msg = f"{t['name']} mends you (+{heal} HP)."
        cured = self._fx_clear(p["fx"], t["tier"])
        if cured:
            msg += f" It also draws out {cured} affliction{'s' if cured > 1 else ''}."
        p["mastery"][t["id"]] = p["mastery"].get(t["id"], 0) + 1.0
        return self._finish(True, msg, kind="channel")
