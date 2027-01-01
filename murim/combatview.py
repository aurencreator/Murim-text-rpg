"""A read-only picture of the fight in progress, for the app's combat window. It never changes the game."""
from .data import *
from . import figures

HP_WORDS = ((0.9, "unhurt"), (0.65, "scratched"), (0.4, "wounded"), (0.2, "badly hurt"), (0.0, "barely standing"))


def hp_word(frac):
    return next(w for lim, w in HP_WORDS if frac > lim or lim == 0.0)


class CombatViewMixin:
    def _fx_chips(self, lst):
        return [{"s": f["s"], "left": max(0, int(f["left"])), "kind": STATUS_LIB[f["s"]]["kind"]} for f in lst]

    def _art_options(self, c, P):
        """Every active art you know, with what it costs and why you cannot use it right now."""
        p, out = self.p, []
        for tid in p.get("techniques", {}):
            t = self._tech(tid)
            if not t or t["ttype"] not in ACTIVE_TYPES:
                continue
            cost, cd, why = self._tech_qi(t), c["cd"].get(tid, 0), ""
            if cd > 0:
                why = f"cooling down ({cd})"
            elif p["qi"] < cost:
                why = "not enough qi"
            elif t["ttype"] == "weapon" and P["cat"] != t["weapon"]:
                why = f"needs a {t['weapon'].lower()}"
            out.append({"id": tid, "name": t["name"], "tier": t["tier"], "element": t["element"], "ttype": t["ttype"], "qi": cost, "cd": cd,
                        "windup": t.get("windup", 0), "sweep": t.get("area") == "sweep", "formation": t.get("formation"),
                        "slotted": tid in p.get("slots", []), "ok": not why, "why": why})
        return sorted(out, key=lambda a: (not a["slotted"], -a["tier"], a["name"]))

    def combat_view(self):
        c = self.s.get("combat")
        if not c or self.dead:
            return None
        p, n = self.p, self.npc(c["enemy"])
        P, E = self._cb_player(), self._cb_npc(n)
        emax = max(1, int(E["d"]["max_hp"]))
        frac = max(0.0, min(1.0, n["hp"] / emax))
        beast = n["type"] == "beast"
        band = []
        g = self.w.get("groups", {}).get(c.get("group")) if c.get("group") else None
        if g:
            for i in g["members"]:
                m = self.npc(i)
                if m and (m["is_alive"] and not m.get("fled")) and m["location"] == p["loc"]:
                    band.append({"name": m["name"], "leader": i == g["leader"], "current": i == c["enemy"],
                                 "word": hp_word(max(0.0, min(1.0, m["hp"] / max(1, self._cb_npc(m)["d"]["max_hp"]))))})
        pets = [{"name": x["name"], "hp": max(0, int(x["hp"])), "max": int(self._cb_pet(x)["d"]["max_hp"]), "down": bool(x.get("downed"))}
                for x in p.get("pets", []) if not x.get("egg")]
        guard = self._guard_dict()
        fld = c.get("field")
        actions = [{"id": "attack", "label": "Attack", "cmd": "a", "key": "1"},
                   {"id": "coat", "label": "Coat and strike", "cmd": "a infuse", "key": "2", "hint": "spend qi to harden the blow for three rounds"},
                   {"id": "duck", "label": "Duck", "cmd": "dodge", "key": "3", "hint": "a Haste and Will gamble: a counter if it works, a hit and a stun if it fails"},
                   {"id": "defend", "label": "Defend", "cmd": "d", "key": "4"}]
        if guard["guard"] >= GUARD_MIN:
            actions.append({"id": "guard", "label": "Strike from guard", "cmd": "g", "key": "5", "hint": f"behind your {guard['guard_name']}"})
        actions.append({"id": "flee", "label": "Flee", "cmd": "f", "key": "0"})
        if beast and n["hp"] <= PET_TAME_HP * emax:
            actions.append({"id": "tame", "label": "Tame", "cmd": "tame", "key": "t", "hint": "it is hurt enough to bond with"})
        return {
            "round": c["round"], "lethal": bool(c.get("lethal", True)), "opening": c.get("opening"), "disrupted": bool(c.get("disrupted")),
            "you": {"name": p["name"], "hp": [max(0, int(p["hp"])), int(P["d"]["max_hp"])], "qi": [max(0, int(p["qi"])), int(P["d"]["max_qi"])],
                    "fx": self._fx_chips(p["fx"]), "coat": int(c.get("coat", 0)), "charge": bool(c.get("charge")),
                    "ward": int((c.get("ward") or {}).get("hp", 0)), "figure": figures.player_figure(P["cat"]), "weapon": P["cat"]},
            "enemy": {"name": n["name"], "role": n["role"], "beast": beast, "realm": REALMS[n["realm"]], "style": STYLES[n["style"]]["name"],
                      "threat": self._threat_tag(n), "hp_frac": round(frac, 3), "hp_word": hp_word(frac), "fx": self._fx_chips(c["fx_e"]),
                      "figure": figures.enemy_figure(n["role"], beast)},
            "field": ({"kind": fld["kind"], "art": fld["art"], "left": fld["left"]} if fld else None),
            "band": band if len(band) > 1 else [], "pets": pets, "actions": actions, "arts": self._art_options(c, P),
        }
