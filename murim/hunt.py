"""Exposure of a special constitution, the factions that hunt it, and how to hide it. All hidden from the player."""
from .data import *
from . import gen, rules

WHISPERS = ((20, "Whispers drift along the roads about a rare body walking the jianghu."),
            (45, "Strangers watch you a little too long. People are asking questions about you."),
            (70, "Everywhere you go, voices fall silent. Something is hunting you."))


class HuntMixin:
    def _special(self):
        return bool(CONSTITUTIONS[self.p["con"]].get("special"))

    def _concealed(self):
        return self.p.get("conceal_until", -1) > self.day

    def _hunting_sects(self):
        """Sects that want this body. Demonic and unorthodox ones always do; orthodox ones only if their leader is greedy,
        or (for a demonic body) because they hunt the sin. Righteous orthodox sects protect or recruit instead."""
        con = CONSTITUTIONS[self.p["con"]]
        out = []
        for s in self.w["sects"].values():
            if s["allegiance"] in ("Demonic", "Unorthodox"):
                out.append(s)
                continue
            ld = self.npc(s["leader"])
            if ld and ld["is_alive"] and ld["leanings"]["greed"] > 60 and ld["leanings"]["righteousness"] < 50:
                out.append(s)
            elif con["align"] == "demonic":
                out.append(s)
        return out

    def _sheltered(self):
        sid = self.p.get("sect")
        if not sid:
            return False
        s = self.w["sects"][sid]
        return s["allegiance"] == "Orthodox" and s not in self._hunting_sects()

    def _expose(self, amount, witness=None, witnesses=0):
        if not self._special():
            return
        p = self.p
        m = 0.15 if self._concealed() else 1.0
        if p["realm"] >= 5:
            m *= 0.2                                           # returning to simplicity: the body hides itself
        p["exposure"] = min(100.0, p.get("exposure", 0.0) + amount * m)
        p["expo_day"] = self.day
        if m >= 0.5:
            if witness:
                witness["knows_con"] = True
            loc = self.loc()
            if witnesses and loc["tier"] >= 1:
                pool = [self.npc(i) for i in loc["residents"] if self.npc(i) and self.npc(i)["is_alive"] and self.npc(i)["type"] != "beast"]
                for n in self.rng.sample(pool, min(witnesses, len(pool))):
                    n["knows_con"] = True
        self._whisper()

    def _whisper(self):
        done = self.p.setdefault("whispers", [])
        for th, msg in WHISPERS:
            if self.p.get("exposure", 0) >= th and th not in done:
                done.append(th)
                self._note(msg)

    # ------------------------------------------------------------ pursuit
    def _is_pursuer(self, n):
        """Hunters, killers and people you have wronged follow a fugitive; ordinary bandits and beasts stay with their ground."""
        if n["type"] == "beast" or not n["is_alive"]:
            return False
        grp = self.w.get("groups", {}).get(n.get("group"), {})
        return bool(n["role"] in PURSUER_ROLES or grp.get("kind") == "hunters" or n.get("has_blacklisted_player"))

    def _start_pursuit(self, n):
        if not self._is_pursuer(n):
            return ""
        self.p["pursuit"] = {"npc": n["id"], "left": PURSUIT_DAYS, "from": self.p["loc"]}
        return f" {n['name']} does not let go so easily; you doubt this is over."

    def _pursuit_tick(self):
        p = self.p
        pu = p.get("pursuit")
        if not pu or self.dead or self.s["combat"]:
            return
        n = self.npc(pu["npc"])
        if not n or not n["is_alive"]:
            p.pop("pursuit")
            return
        loc = self.loc()
        if loc["tier"] >= 2 and self._guard_here():
            p.pop("pursuit")
            self._note(f"The watch stands between you and {n['name']}; the pursuit ends here.")
            return
        pu["left"] -= 1
        d = self.pd()
        moved = p["loc"] != pu["from"] or bool(p.get("journey"))
        ch = rules.pursuit_chance(rules.derived(n, armor=n["gear"]["armor"])["haste"], d["haste"], n.get("destiny", 10), p["destiny"], moved, self._concealed())
        if self._prng("pursue", self.day, n["id"]).random() < ch:
            p.pop("pursuit")
            n["location"] = p["loc"]
            self._note(f"⚠ {n['name']} catches up with you! " + self._start_combat(n["id"], True, ""))
            return
        if pu["left"] <= 0:
            p.pop("pursuit")
            self._note(f"You seem to have lost {n['name']} for good.")

    def _hunt_tick(self):
        if not self._special() or self.dead:
            return
        p = self.p
        e = p.get("exposure", 0.0)
        if self.day - p.get("expo_day", -999) <= 30:
            e += 0.15 * (0.5 if self._sheltered() else 1.0)    # rumours keep spreading while there is fresh news
        else:
            e -= 0.1
        e = max(0.0, min(100.0, e))
        p["exposure"] = e
        if e < 10:
            p.pop("hunt_after", None)
            p["whispers"] = []
        if e < 20 or self.s["combat"]:
            return
        if "hunt_after" not in p:
            p["hunt_after"] = self.day + self.rng.randint(14, 25)
        if self.day < p["hunt_after"] or self.day - p.get("last_hunt", -999) < 25:
            return
        chance = (e - 15) / 100 * 0.04
        if self._concealed():
            chance *= 0.25
        if self._sheltered():
            chance *= 0.4
        if self.rng.random() < chance:
            self._spawn_hunters(e)

    def _spawn_hunters(self, e):
        p, rng = self.p, self.rng
        sects = [s for s in self._hunting_sects() if s["id"] != p.get("sect")]
        if not sects:
            return
        s = rng.choices(sects, [max(1, x["strength"]) for x in sects])[0]
        size = 1 if e < 35 else rng.randint(2, 3) if e < 60 else rng.randint(3, 4) if e < 80 else rng.randint(4, 6)
        realm = max(0, min(7, p["realm"] - 1 + (e >= 50) + (e >= 85)))
        loc = self.loc()
        gid = gen.gen_group(self.w, rng, p["loc"], s["allegiance"], size, realm, kind="hunters", temp=True, now_day=self.day,
                            role="disciple", leader_role="elder" if e >= 90 else "disciple", sect=s["id"], title=f"{s['name']} Hunter")
        g = self.w["groups"][gid]
        g["name"] = f"hunters of the {s['name']}"
        p["last_hunt"] = self.day
        alive = self._group_alive(g)
        est = self._raid_estimate(g, alive)
        cat = self._raid_category(est["frac"])
        lead = f"Hunters of the {s['name']} find you. \"We know what you carry in your bones.\" "
        if cat in ("crush", "rout"):
            self._note(lead + self._raid_resolve(g, alive, est, cat, ambush=True))
        else:
            self._note(self._start_combat(g["leader"], True, lead))
