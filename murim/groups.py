"""Bands of fighters: synergy, the raid estimate, and one-step raids."""
from collections import Counter

from .data import *
from . import gen, rules

RAID_K = 1.0        # calibration of the expected-loss estimate against real engine fights


class GroupMixin:
    def _group_of(self, n):
        gid = n.get("group")
        return self.w.get("groups", {}).get(gid) if gid else None

    def _group_alive(self, g):
        out = []
        for i in g["members"]:
            m = self.npc(i)
            if m and m["is_alive"] and not m.get("fled") and m["location"] == self.p["loc"]:
                out.append(m)
        return out

    def _synergy(self, g, alive, disrupted=False):
        """Group multiplier on enemy damage (and, halved, on their effective HP). Capped at x3."""
        if len(alive) < 2:
            return 1.0, []
        S, parts = 1.0, []
        sects = {m.get("sect") for m in alive}
        if len(sects) == 1 and None not in sects:
            S += 0.10
            parts.append("same sect +10%")
        if len(alive) >= 3 and Counter(m["style"] for m in alive).most_common(1)[0][1] / len(alive) >= 0.6:
            S += 0.05
            parts.append("same style +5%")
        fm = g.get("formation")
        if fm and len(alive) >= fm["min"] and not disrupted:
            S += fm["bonus"]
            parts.append(f"{fm['name']} +{fm['bonus'] * 100:.0f}%")
        if len(alive) >= 3 and any(m["id"] == g["leader"] for m in alive):
            S += 0.15
            parts.append("leader aura +15%")
        if len(alive) >= 3 and any(m["style"] in SUPPORT_STYLES for m in alive):
            S += 0.10
            parts.append("support +10%")
        if g.get("home") and g["loc"] == self.p["loc"]:
            S += 0.15
            parts.append("home ground +15%")
        return min(3.0, S), parts

    def _raid_estimate(self, g, alive, disrupted=False):
        """Expected HP you lose cutting the band down one after another (leader first), as the real engine would play it."""
        P = self._cb_player()
        mine = max(1.0, (P["d"]["might"] * 2 + P["weapon_power"]) * 0.9)
        order = sorted(alive, key=lambda m: (m["id"] != g["leader"], m["hp"]))
        left, loss = list(order), 0.0
        S0, parts = self._synergy(g, alive, disrupted)
        for m in order:
            S, _ = self._synergy(g, left, disrupted)
            E = self._cb_npc(m)
            my = max(1.0, mine - E["d"]["poise_total"])
            ttk = m["hp"] * (1 + (S - 1) * 0.5) / my
            hit = max(1.0, (E["d"]["might"] * 2 + E["weapon_power"]) * 0.9 * S - P["d"]["poise_total"])
            loss += ttk * hit
            left.remove(m)
        loss *= RAID_K
        return {"loss": loss, "frac": loss / max(1, self.p["hp"]), "S": S0, "parts": parts}

    @staticmethod
    def _raid_category(frac):
        a, b, c = RAID_CUTS
        return "crush" if frac <= a else "rout" if frac <= b else "grind" if frac <= c else "none"

    def _raid_tag(self, g):
        alive = self._group_alive(g)
        if not alive:
            return ""
        est = self._raid_estimate(g, alive)
        cat = self._raid_category(est["frac"])
        return {"crush": "you could crush them", "rout": "you could rout them", "grind": "a gruelling fight",
                "none": "too strong to sweep aside"}[cat]

    def _group_scale(self, n, c):
        g = self._group_of(n)
        if not g:
            return 1.0, 1.0, []
        S, parts = self._synergy(g, self._group_alive(g), c.get("disrupted", False))
        return S, 1 + (S - 1) * 0.5, parts

    def _next_in_queue(self, c):
        g = self.w.get("groups", {}).get(c.get("group")) if c.get("group") else None
        if not g or self.dead:
            return ""
        rest = self._group_alive(g)
        if not rest:
            return f" The {g['name']} is broken."
        rest.sort(key=lambda m: (m["id"] != g["leader"], m["realm"], m["hp"]))
        text = " " + self._start_combat(rest[0]["id"], c["lethal"], f"{len(rest)} still stand. ", c.get("disrupted", False))
        nc = self.s["combat"]
        fm = c.get("fx_m", {})
        nc["fx_e"], nc["fx_m"], nc["cd"] = fm.pop(rest[0]["id"], []), fm, dict(c.get("cd", {}))
        return text

    def _mark_fled(self, n):
        n["fled"] = True
        loc = self.w["locations"].get(n["location"])
        if loc and n["id"] in loc["residents"]:
            loc["residents"].remove(n["id"])
        n["location"] = "road"

    def _auto_kill(self, n):
        rng, p = self.rng, self.p
        n["is_alive"], n["hp"] = False, 0
        p["kills"] += 1
        self._deed("virtue", 0.6)
        loot = int(rng.uniform(0.5, 1.5) * 40 * 2.4 ** n["realm"] * 0.8)
        p["money"] += loot
        got = []
        self._equip_npc(n)
        for slot, chance in (("weapon", 0.35), ("armor", 0.25)):
            gi = n.get("gear_items", {}).get(slot)
            if gi and rng.random() < chance:
                it = self.item(gi)
                it["dur"] = max(1, round(it["max_dur"] * rng.uniform(0.4, 0.9)))
                self._give(gi, 1)
                got.append(it["name"])
        return loot, got

    def _raid_resolve(self, g, alive, est, cat, ambush=False):
        p, rng = self.p, self.rng
        hp = p["hp"]
        leader = next((m for m in alive if m["id"] == g["leader"]), alive[0])
        if cat == "grind":
            fighters = [leader] + [m for m in alive if m is not leader and m["realm"] >= p["realm"] - 1]
            auto = [m for m in alive if m not in fighters]
            share = len(auto) / len(alive)
            loss = est["loss"] * share * rng.uniform(0.7, 1.3)
            flee_p = 0.25
        else:
            fighters, auto = [], list(alive)
            loss = est["loss"] * rng.uniform(0.5, 1.5)
            flee_p = 0.2 if cat == "crush" else 0.45
        loss = int(max(0, min(hp - 1, loss)))
        p["hp"] -= loss
        killed, fled, money, items = 0, 0, 0, []
        for m in auto:
            if m is not leader and rng.random() < flee_p or (m is leader and rng.random() < flee_p * 0.6):
                self._mark_fled(m)
                fled += 1
            else:
                lt, got = self._auto_kill(m)
                killed += 1
                money += lt
                items += got
        if killed:
            P = self._cb_player()
            p["mastery"][P["cat"]] = p["mastery"].get(P["cat"], 0) + killed
            wid, aid = p["equipped"].get("weapon"), p["equipped"].get("armor")
            self._wear(wid, killed * 0.6)
            self._wear(aid, max(0.5, killed * 0.3))
        verb = {"crush": "You crush", "rout": "You rout", "grind": "You grind through the outer ranks of"}[cat]
        text = f"{verb} the {g['name']} (x{est['S']:.2f} synergy): {killed} fall, {fled} flee; you lose {loss} HP."
        if money:
            text += f" Spoils: {rules.money_str(money)}" + (f", {', '.join(items)}" if items else "") + "."
        if ambush:
            text = "The ambush is over almost before it starts. " + text
        if cat == "grind":
            rest = self._group_alive(g)
            if rest:
                rest.sort(key=lambda m: (m["id"] != g["leader"], m["realm"], m["hp"]))
                text += " " + self._start_combat(rest[0]["id"], True, "The hard core stands against you. ")
        elif not self._group_alive(g):
            text += " The band is broken."
        self._check_quests()
        return text

    def raid(self, target=""):
        if self.dead or self.s["combat"]:
            return self._fail("You are already fighting." if self.s["combat"] else "You are dead.")
        n = self._find_npc(target) if target else None
        if n:
            g = self._group_of(n)
        else:
            g = next((x for x in self.w.get("groups", {}).values() if x["loc"] == self.p["loc"] and self._group_alive(x)), None)
        if not g:
            return self._fail("No band to raid here. Raids work on hostile groups: bandit camps and gangs.")
        alive = self._group_alive(g)
        if not alive:
            return self._fail("They are all dead or gone.")
        if not all(m["is_hostile"] or m["role"] in ("bandit", "assassin") for m in alive):
            return self._fail("They are not outlaws; you cannot raid them (that would be a crime).")
        est = self._raid_estimate(g, alive)
        cat = self._raid_category(est["frac"])
        if cat == "none":
            return self._finish(False, f"The {g['name']} ({len(alive)} fighters, x{est['S']:.2f} synergy) is too strong to sweep aside. "
                                       f"Cutting through them would cost about {est['frac'] * 100:.0f}% of your health. Pick them off, ambush the leader, or come back stronger.",
                                kind="raid", result="refused")
        text = self._raid_resolve(g, alive, est, cat)
        if not self.s["combat"] and not self.dead:
            self._run_days(1)
        return self._finish(True, text, kind="raid", result=cat)
