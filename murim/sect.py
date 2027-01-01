"""Sect life: ranks earned with contribution points, missions posted by the sect, a hall that trades points for goods,
promotion trials, stipends, and the politics between sects (relations shift yearly; wars bring skirmish missions)."""
import math

from .data import *
from . import gen, rules

RANKS = [("outer disciple", 0, 0), ("inner disciple", 100, 1), ("core disciple", 400, 2), ("elder", 1500, 3)]     # name, points, realm needed
STIPEND = (0, 75, 240, 660)                  # copper per 30 days, times 1.8^realm
MISSION_KINDS = {"Righteous": ["camp", "hunt", "pelts"], "Unorthodox": ["fetch", "deliver", "hunt"], "Demonic": ["hunt", "camp", "fetch"]}
BOARD_DAYS = 30
TRIAL_COOLDOWN = 30
MONEY_SHARE = 0.6                           # sect missions pay this share of the usual coin, plus points


class SectMixin:
    # ------------------------------------------------------------ helpers
    def _sect(self):
        sid = self.p["sect"]
        return self.w["sects"][sid] if sid else None

    def _rank_name(self):
        return RANKS[self.p.get("sect_rank", 0)][0]

    def _my_hall(self):
        """The sect (if it is yours) whose hall you are standing in."""
        loc, p = self.loc(), self.p
        if not p["sect"] or loc.get("sect_influence") != p["sect"]:
            return None
        return self._sect() if {"sect_branch", "sect_headquarters"} & set(loc["buildings"]) else None

    def _sect_points(self, n):
        self.p["sect_pts"] = self.p.get("sect_pts", 0) + n
        nxt = self._next_rank()
        if nxt and self.p["sect_pts"] >= nxt[1] and self.p["realm"] >= nxt[2]:
            self._note(f"★ You have earned enough standing to be tried for {nxt[0]}: `sect trial` at a hall of your sect.")

    def _next_rank(self):
        r = self.p.get("sect_rank", 0)
        return RANKS[r + 1] if r + 1 < len(RANKS) else None

    def _sect_credit(self, q):
        pts = q["reward"].get("pts", 0)
        self._sect_points(pts)
        self.p["sect_aff"][q["sect"]] = self.p["sect_aff"].get(q["sect"], 0) + 4
        if q.get("rival"):
            self.p["sect_aff"][q["rival"]] = self.p["sect_aff"].get(q["rival"], 0) - 5
        return f" The sect credits you {pts} contribution points (now {self.p['sect_pts']})."

    def _sect_stipend(self):
        p = self.p
        r = p.get("sect_rank", 0)
        if not p["sect"] or r < 1 or p["sect_aff"].get(p["sect"], 0) < 0:
            return
        pay = int(STIPEND[r] * 1.8 ** p["realm"])
        p["money"] += pay
        self._note(f"Your {self._rank_name()}'s stipend arrives from the {self._sect()['name']}: {rules.money_str(pay)}.")

    def _sect_relations(self, sect):
        rel = {}
        for oid, r in sect["relations"].items():
            rel.setdefault(r, []).append(self.w["sects"][oid]["name"])
        return rel

    # ------------------------------------------------------------ the command
    def sect(self, action="", arg=None):
        p = self.p
        if not p["sect"]:
            return self._fail("You belong to no sect. Petition at a sect hall with `join`.")
        action = (str(action) or "status").strip().lower() or "status"
        if action in ("status", "info"):
            return self._sect_status()
        hall = self._my_hall()
        if not hall:
            return self._fail("That is done at a hall of your own sect (a branch or the headquarters).")
        if action in ("missions", "mission", "board"):
            return self._sect_missions(hall)
        if action in ("exchange", "shop", "hall"):
            return self._sect_exchange(hall, arg)
        if action == "trial":
            return self._sect_trial(hall)
        return self._fail("sect [status | missions | exchange [n] | trial]")

    def _sect_status(self):
        p, sect = self.p, self._sect()
        r = p.get("sect_rank", 0)
        nxt = self._next_rank()
        need = ""
        if nxt:
            need = f" Next, {nxt[0]}: {nxt[1]} points" + (f" and the {REALMS[nxt[2]]} realm" if p["realm"] < nxt[2] else "") + " (then a trial)."
        rel = self._sect_relations(sect)
        pol = "; ".join(f"{k}: {', '.join(v)}" for k, v in rel.items() if k != "neutral")
        stip = f" Stipend {rules.money_str(int(STIPEND[r] * 1.8 ** p['realm']))} a month." if STIPEND[r] else ""
        rows = [f"{'Rank':<10}{self._rank_name()}", f"{'Points':<10}{p.get('sect_pts', 0)} contribution points"]
        if need:
            rows += rules.wrap(need.strip(), 50, 0)
        if stip:
            rows.append(f"{'Stipend':<10}{rules.money_str(int(STIPEND[r] * 1.8 ** p['realm']))} a month")
        rel_rows = [ln for k, v in rel.items() if k != "neutral" for ln in rules.wrap(f"{k.title()}: {', '.join(v)}", 50, 0)]
        sections = [(None, rows)] + ([("RELATIONS", rel_rows)] if rel_rows else []) + [(None, ["Members keep goods in the sect vault for free."])]
        return self._finish(True, rules.window([(sect["name"], sect["allegiance"])], sections, width=56), kind="sect")

    # ------------------------------------------------------------ missions
    def _sect_missions(self, hall):
        p, loc, rng = self.p, self.loc(), self.rng
        boards = self.w.setdefault("sect_boards", {})
        b = boards.get(loc["id"])
        if not b or self.day - b["day"] > BOARD_DAYS:
            givers = [self.npc(i) for i in loc["residents"] if self.npc(i) and self.npc(i)["is_alive"] and self.npc(i)["role"] in ("elder", "instructor", "disciple")]
            b = boards[loc["id"]] = {"day": self.day, "quests": []}
            if givers:
                for _ in range(3):
                    b["quests"].append(self._make_sect_mission(rng.choice(givers), hall)["id"])
                enemies = [oid for oid, r in hall["relations"].items() if r in ("war", "rival")]
                if enemies and rng.random() < (0.9 if any(hall["relations"][e] == "war" for e in enemies) else 0.4):
                    b["quests"].append(self._make_skirmish(rng.choice(givers), hall, rng.choice(enemies))["id"])
        offers = [self.s["quests"][i] for i in b["quests"] if self.s["quests"][i]["state"] == "offered"]
        head = [("SECT MISSIONS", hall["name"] if isinstance(hall, dict) and hall.get("name") else loc["name"])]
        return self._finish(True, rules.window(head, [("POSTED", self._quest_lines(offers) or ["No missions are posted just now."])], width=56), kind="sect")

    def _mission_points(self, kind_mult=1.0):
        p = self.p
        return max(5, int(20 * 1.6 ** p["realm"] * kind_mult))

    def _make_sect_mission(self, giver, hall):
        q = self._make_quest(giver, MISSION_KINDS.get(hall["allegiance"], ["hunt"]))
        q["sect"] = hall["id"]
        q["reward"]["money"] = max(1, int(q["reward"]["money"] * MONEY_SHARE))
        q["reward"]["pts"] = self._mission_points({"hunt": 1.0, "camp": 1.5, "pelts": 0.9, "fetch": 0.8, "deliver": 0.9}.get(q["kind"], 1.0))
        q["story"] = f"The {hall['name']} posts: {q['story']}"
        q["on_fail"] = {"affinity": -10, "sect": -5}
        return q

    def _make_skirmish(self, giver, hall, eid):
        """War or rivalry: a raiding party of the other sect is camped nearby and must be cleared."""
        rng, p, w, loc = self.rng, self.p, self.w, self.loc()
        enemy = w["sects"][eid]
        ang, r = rng.uniform(0, 6.283), rng.uniform(15, 50)
        site = gen.make_location(w, rng, max(3, min(WORLD_SIZE - 3, loc["x"] + r * math.cos(ang))),
                                 max(3, min(WORLD_SIZE - 3, loc["y"] + r * math.sin(ang))), 0, kind=rng.choice(["mountain pass", "old battlefield", "river gorge"]))
        sl = w["locations"][site]
        sl["generated"] = True
        size = rng.randint(2, 4)
        gid = gen.gen_group(w, rng, site, enemy["allegiance"], size, rng.randint(max(0, p["realm"] - 1), p["realm"]), kind="camp", home=True,
                            now_day=self.day, role="disciple", sect=eid, title=f"{enemy['name'].split()[0]} Raider")
        for i in w["groups"][gid]["members"]:
            w["npcs"][i]["war_raider"] = True
        sl["residents"] = list(w["groups"][gid]["members"])
        scale = rules.income_scale(p["realm"])
        q = {"id": gen.new_id(w, "qst"), "kind": "camp", "giver": giver["id"], "giver_loc": loc["id"], "site": site, "sect": hall["id"], "rival": eid,
             "objectives": [{"kind": "group_dead", "target": gid, "label": f"Drive off the {enemy['name']} raiders at {sl['name']}"}],
             "reward": {"money": int(QUEST_PAY["camp"] * scale * size / 3 * MONEY_SHARE), "pts": self._mission_points(2.0 if hall["relations"].get(eid) == "war" else 1.6)},
             "deadline_day": self.day + rng.randint(25, 50), "on_fail": {"affinity": -10, "sect": -8}, "state": "offered",
             "story": f"The {hall['name']} is at {hall['relations'].get(eid)} with the {enemy['name']}, whose raiders have been seen nearby."}
        self.s["quests"][q["id"]] = q
        return q

    # ------------------------------------------------------------ exchange
    def _hall_stock(self, sect):
        w, p, rng = self.w, self.p, self.rng
        h = w.setdefault("sect_halls", {}).get(sect["id"])
        if h and self.day - h["day"] <= BOARD_DAYS and h["realm"] == p["realm"]:
            return h["stock"]
        tier = min(8, p["realm"] + 1)
        mk = lambda **kw: gen.gen_item(w, rng, tier, origin_sect=sect["id"], **kw)
        picks = [
            (mk(kind="medicine", rarity="common", effect=rng.choice(["heal_hp", "restore_qi", "cure_status", "cure_deviation"])), 0),
            (mk(kind=rng.choice(["weapon", "armor"]), rarity=rng.choices(RARITIES, [55, 35, 9, 1])[0]), 0),
            (mk(kind="manual", rarity=rng.choices(RARITIES, [30, 45, 22, 3])[0]), 1),
            (mk(kind="medicine", rarity="rare", effect=rng.choice(["boost_meter", "stat_xp", "extend_lifespan"])), 2),
        ]
        stock = [{"item": i, "cost": max(4, int(self.item(i)["value"] / 10)), "rank": r} for i, r in picks]
        w["sect_halls"][sect["id"]] = {"day": self.day, "realm": p["realm"], "stock": stock}
        return stock

    def _sect_exchange(self, hall, n):
        p = self.p
        stock = self._hall_stock(hall)
        r = p.get("sect_rank", 0)
        disc = 1 - 0.1 * r
        if n is None or str(n).strip() == "":
            rows = []
            for k, e in enumerate(stock, 1):
                it = self.item(e["item"])
                rows.append(f"{k}) {it['name']} ({it['rarity']} {it['kind']}) — {max(1, int(e['cost'] * disc))} points"
                            + (f" [needs {RANKS[e['rank']][0]}]" if e["rank"] > r else ""))
            return self._finish(True, f"Hall exchange (you have {p.get('sect_pts', 0)} points, {int((1 - disc) * 100)}% rank discount):\n" + ("\n".join(rows) if rows else "sold out."), kind="sect")
        if not str(n).isdigit() or not (1 <= int(n) <= len(stock)):
            return self._fail("Pick a number from the list.")
        e = stock[int(n) - 1]
        it = self.item(e["item"])
        cost = max(1, int(e["cost"] * disc))
        if e["rank"] > r:
            return self._fail(f"That is kept for a {RANKS[e['rank']][0]}.")
        if p.get("sect_pts", 0) < cost:
            return self._fail(f"It costs {cost} points; you have {p.get('sect_pts', 0)}.")
        p["sect_pts"] -= cost
        stock.pop(int(n) - 1)
        self._give(e["item"], 1)
        if it["kind"] == "medicine":
            self._learn_lore(it, 2)                      # the hall tells you what it is
        return self._finish(True, f"You trade {cost} points for {it['name']}.", kind="sect")

    # ------------------------------------------------------------ promotion trial
    def _sect_trial(self, hall):
        p, rng = self.p, self.rng
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        nxt = self._next_rank()
        if not nxt:
            return self._fail("You already hold the highest seat a disciple can.")
        if p.get("sect_pts", 0) < nxt[1] or p["realm"] < nxt[2]:
            return self._fail(f"The elders will not try you yet: {nxt[0]} needs {nxt[1]} points and the {REALMS[nxt[2]]} realm.")
        wait = p.get("sect_trial_until", 0) - self.day
        if wait > 0:
            return self._fail(f"The elders will not hold another trial for {wait} days.")
        r = p.get("sect_rank", 0)
        realm = min(7, p["realm"] + (1 if r == 2 else 0))
        nid = gen.gen_npc(self.w, rng, "elder" if r >= 2 else "disciple", p["loc"], hall["allegiance"], sect=hall["id"], realm=realm,
                          layer=1 if r == 0 else 3 if r == 1 else 2, hostile=False, now_day=self.day, title="Trial Examiner")
        self.w["npcs"][nid]["temp"] = True
        p["sect_trial_until"] = self.day + TRIAL_COOLDOWN
        text = self._start_combat(nid, lethal=False, ambush_text=f"The elders pit {self.w['npcs'][nid]['name']} against you for the trial of the {nxt[0]}. ")
        self.s["combat"]["trial"] = hall["id"]
        return self._finish(True, text, kind="sect_trial", npc=nid)

    def _sect_promote(self):
        p = self.p
        p["sect_rank"] = p.get("sect_rank", 0) + 1
        p["sect_aff"][p["sect"]] = p["sect_aff"].get(p["sect"], 0) + 10
        return f" The elders name you {RANKS[p['sect_rank']][0]} of the {self._sect()['name']}!"
