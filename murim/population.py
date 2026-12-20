"""Hidden masters, visitors and small outskirts events."""
from .data import *
from . import gen, rules


class PopulationMixin:
    def _role_shown(self, n):
        return n["cover"] if n.get("hidden") and not n.get("revealed") else n["role"]

    def _try_notice(self, loc):
        """One Insight/Spirit roll per arrival against each unnoticed hidden master here."""
        d = self.pd()
        S = 0.6 * self.p["insight"] * 2 + 0.4 * d["spirit"]
        out = []
        for rid in loc["residents"]:
            n = self.npc(rid)
            if not (n and n["is_alive"] and n.get("hidden")) or n.get("sensed") or n.get("revealed"):
                continue
            cap = TIERS[loc["tier"]]["npc_realm"] if loc["tier"] else 1
            C = 10 + 8 * max(0, n["realm"] - cap)
            if self.rng.random() < 0.05 + 0.65 * S / (S + C):
                n["sensed"] = True
                out.append(f"Something about {n['name']} ({n['cover']}) feels off: too still, too calm.")
        return " ".join(out)

    def _outskirts_beast(self, loc):
        if loc["tier"] in (1, 2) and self.rng.random() < 0.03 and not self.s["combat"]:
            role = gen.pick_beast(self.rng, 0)
            self._spawn_fight(role, 0, f"a stray {role} from the outskirts")

    # ------------------------------------------------------------ visitors
    def _visitor_tick(self):
        loc = self.loc()
        T = loc["tier"]
        if T < 1:
            return
        vis = loc.setdefault("visitors", [])
        for v in list(vis):
            if v["until"] <= self.day:
                self._drop_visitor(loc, v)
        if len(vis) >= 2 or self.rng.random() >= VISITOR_P[T]:
            return
        self._make_visitor(loc, vis)

    def _drop_visitor(self, loc, v):
        loc["visitors"].remove(v)
        for i in v["ids"]:
            if i in loc["residents"]:
                loc["residents"].remove(i)
        self.w["shops"].get(loc["id"], {}).pop(v.get("shop", ""), None)

    def _make_visitor(self, loc, vis):
        T, w, rng = loc["tier"], self.w, self.rng
        al = loc["allegiance"]
        kinds = ["caravan", "swordsman"] + (["envoy"] if T >= 3 else []) + (["master"] if T >= 4 and rng.random() < 0.3 else [])
        if self.p["bounty"] > 0 and T >= 2 and rng.random() < 0.35:
            kinds = ["hunter"]
        k = rng.choice(kinds)
        gid = f"v{self.day}_{rng.randint(0, 9999)}"
        ids, text, shop = [], "", ""
        if k == "caravan":
            m = gen.gen_npc(w, rng, "merchant", loc["id"], al, realm=0, now_day=self.day, title="Travelling Merchant")
            ids.append(m)
            for _ in range(rng.randint(1, 2)):
                ids.append(gen.gen_npc(w, rng, "mercenary", loc["id"], al, realm=rng.randint(0, 1), now_day=self.day, title="Caravan Guard"))
            shop = f"caravan_{gid}"
            w["shops"].setdefault(loc["id"], {})[shop] = {"owner": m, "stock": gen.gen_stock(w, rng, "general_trader", min(6, T + 1))}
            text = "A merchant caravan has stopped here, with guards."
        elif k == "swordsman":
            ids.append(gen.gen_npc(w, rng, "wandering swordsman", loc["id"], al, realm=rng.randint(1, 2), now_day=self.day, title="Wandering Swordsman"))
            text = "A wandering swordsman is passing through."
        elif k == "envoy":
            sects = [s for s in w["sects"].values()]
            sid = loc.get("sect_influence") or rng.choice(sects)["id"]
            ids.append(gen.gen_npc(w, rng, "elder", loc["id"], al, sect=sid, realm=rng.randint(2, 3), now_day=self.day, title="Sect Envoy"))
            text = "A sect envoy is visiting."
        elif k == "master":
            ids.append(gen.gen_npc(w, rng, "wandering swordsman", loc["id"], "Independent", realm=rng.randint(3, 4), now_day=self.day, title="Wandering Master"))
            text = "A wandering master has arrived. Few people dare meet their eye."
        else:
            r = min(4, max(0, self.p["realm"] + (0 if self.p["bounty"] < 500 else 1)))
            h = gen.gen_npc(w, rng, "mercenary", loc["id"], al, realm=r, now_day=self.day, hostile=True, title="Bounty Hunter")
            w["npcs"][h]["has_blacklisted_player"] = True
            ids.append(h)
            text = "A bounty hunter has come for you."
        for i in ids:
            w["npcs"][i]["visitor"] = gid
        loc["residents"].extend(ids)
        vis.append({"group": gid, "ids": ids, "until": self.day + rng.randint(3, 10), "kind": k, "shop": shop})
        self._note(text)
        if k == "hunter" and not self.s["combat"]:
            self._note(self._start_combat(ids[0], True, "The bounty hunter confronts you. "))
