"""Story layer: road events scaled by distance, overheard talk, and rumoured treasure with a guardian beast.

The engine decides what happens and tags each beat; the chatbot dramatises it.
"""
import math

from .data import *
from . import gen, rules, library

LEAD_KINDS = ["bamboo forest", "ruined temple", "hidden cave", "misty valley", "river gorge", "dense forest", "old battlefield"]
SPEAKERS = ["a peddler", "a wandering pilgrim", "a retired soldier", "a tipsy porter", "a herb-gatherer", "a travelling storyteller", "an old woodcutter"]
ROAD_KINDS = ["ambush", "gossip", "find", "caravan", "traveller", "shrine", "storm"]
ROAD_W = [30, 17, 14, 12, 8, 6, 8]
COMPASS = ["east", "south-east", "south", "south-west", "west", "north-west", "north", "north-east"]


def compass(dx, dy):
    return COMPASS[int(((math.degrees(math.atan2(dy, dx)) + 360 + 22.5) % 360) // 45)]


class StoryMixin:
    # ------------------------------------------------------------ journeys
    def _plan_road(self, days):
        """One roll per day of travel, at most four events: a short hop may be empty, a long road can be eventful."""
        plan = []
        w = list(ROAD_W)
        if self.p["bounty"] > 0:
            w[0] += 10
        for d in range(1, days + 1):
            if len(plan) >= 4:
                break
            if self.rng.random() < 0.5:
                plan.append((d, self.rng.choices(ROAD_KINDS, w)[0]))
        scout = self._scout()
        if scout:                                                      # a scouting companion may get you round an ambush (private dice, the plan itself is unchanged)
            rr = self._prng("scout", self.day, self.p["loc"])
            plan = [(d, "scouted" if (k == "ambush" and rr.random() < rules.scout_avert(scout)) else k) for d, k in plan]
        return plan

    def _go(self, dest_id, dist):
        p = self.p
        days = rules.travel_days(dist, self._speed_ratio())
        mount = self._mount()
        if mount:
            days = max(1, round(days / rules.mount_speed(mount)))
        p["journey"] = {"dest": dest_id, "origin": p["loc"], "days": days, "done": 0, "plan": self._plan_road(days), "km": round(dist)}
        return self._continue_journey(fresh=True)

    def resume(self):
        if self.s["combat"]:
            return self._fail("Finish the fight first.")
        if not self.p.get("journey"):
            return self._fail("You are not on a journey.")
        return self._continue_journey()

    def _continue_journey(self, fresh=False):
        p = self.p
        j = p["journey"]
        dest = self.w["locations"][j["dest"]]
        out = [f"The road to {dest['name']}: {j['km']} km, {j['days']} day(s)."] if fresh else []
        reported = j.get("reported", 0)
        while j["done"] < j["days"]:
            nxt = min([d for d, _ in j["plan"] if d > j["done"]] + [j["days"]])
            step = nxt - j["done"]
            passed = self._run_days(step)
            j["done"] += passed
            if self.dead:
                p["journey"] = None
                return self._finish(False, " ".join(out) + " You died on the road.", kind="travel")
            if passed < step:
                out.append("Your journey is cut short.")
                return self._finish(True, " ".join(out), kind="travel", interrupted=True)
            evs = [k for d, k in j["plan"] if d == j["done"]]
            if j["done"] - 1 > reported:
                out.append(f"Days {reported + 1}-{j['done'] - 1}: quiet road." if j["done"] - 1 > reported + 1 else f"Day {reported + 1}: quiet road.")
            reported = j["done"]
            j["reported"] = reported
            if evs:
                out.append(f"Day {j['done']}: " + self._road_event(evs[0]))
                if self.s["combat"]:
                    out.append("(The journey is paused; `continue` after the fight.)")
                    return self._finish(True, " ".join(out), kind="travel", paused=True)
            elif j["done"] == nxt and j["done"] == j["days"]:
                pass
        if reported < j["days"]:
            out.append(f"Day {j['days']}: quiet road." if reported + 1 == j["days"] else f"Days {reported + 1}-{j['days']}: quiet road.")
        origin = j["origin"]
        p["journey"] = None
        arr = self._arrive(j["dest"])
        road = sorted([origin, j["dest"]])
        if road not in self.w["roads"]:
            self.w["roads"].append(road)
        out.append(arr)
        return self._finish(True, " ".join(out), kind="travel", days=j["days"], arrived=j["dest"])

    def _road_event(self, kind):
        p, rng = self.p, self.rng
        if kind == "scouted":
            sc = self._scout()
            return f"[scout] {sc['name'] if sc else 'your scout'} stiffens, then leads you round a bend in the road; whoever lay in wait never sees you pass."
        tier = min(8, p["realm"] + 1)
        who = rng.choice(SPEAKERS)
        if kind == "ambush":
            self._spawn_ambusher(rng.randint(max(0, p["realm"] - 1), p["realm"]), "bandits on the road")
            return "an ambush!" if self.s["combat"] else "an ambush, over before it begins."
        if kind == "gossip":
            if rng.random() < 0.55:
                lead = self._make_lead(who)
                return "[lead] " + self._lead_text(lead)
            news = self.w.get("news", [])
            if news and rng.random() < 0.5:
                return f"[talk] {who} shares news: {rng.choice(news[-6:])}"
            return "[talk] " + self._colour(who)
        if kind == "find":
            if rng.random() < 0.6:
                i = gen.gen_item(self.w, rng, tier, kind="herb")
                self._give(i, 2)
                return f"[find] 2x {self.iname(i)} growing by the roadside."
            g = int(40 * 2.2 ** p["realm"] * rng.uniform(0.5, 1.5))
            p["money"] += g
            return f"[find] a dropped purse with {rules.money_str(g)}."
        if kind == "caravan":
            return f"[colour] a merchant caravan rolls past, wheels creaking; the drivers wave and move on."
        if kind == "traveller":
            self._deed("virtue", 0.5)
            if rng.random() < 0.5:
                i = gen.gen_item(self.w, rng, tier, kind="medicine")
                self._give(i, 1)
                return f"[kindness] you help {who} with a broken cart; in thanks they press {self.iname(i)} on you."
            return f"[kindness] you share your water with {who}, who blesses your journey."
        if kind == "shrine":
            d = self.pd()
            p["hp"], p["qi"] = min(d["max_hp"], p["hp"] + d["max_hp"] // 5), min(d["max_qi"], p["qi"] + d["max_qi"] // 5)
            p["deviation"] = max(0.0, p["deviation"] - 3)
            return "[shrine] a mossy roadside shrine; you rest a while and feel steadier (a little HP, qi and calm restored)."
        self._run_days(1)
        return "[weather] a storm pins you under a rock ledge for an extra day."

    # ------------------------------------------------------------ colour talk
    def _colour(self, who):
        rng, w = self.rng, self.w
        sect = rng.choice(list(w["sects"].values()))
        hq = w["locations"][sect["hq"]]["name"]
        loc = self.loc()
        near = [l for l in w["locations"].values() if l["tier"] >= 2 and l["id"] != loc["id"]]
        town = rng.choice(near)["name"] if near else "the next town"
        return rng.choice([
            f"{who} says the {sect['name']} is recruiting disciples at {hq}, but only for those with real talent.",
            f"{who} grumbles about tolls and thin harvests; even {town} feels the pinch.",
            f"{who} swears the herb prices at {town} have doubled since the last moon.",
            f"{who} claims a masked swordsman beat three guards at {town} and vanished before dawn.",
            f"{who} whispers that the {sect['name']} and its rivals are sharpening their blades again.",
            f"{who} says the old roads grow dangerous after dusk; wise travellers sleep in towns."])

    def _overheard(self, loc):
        """Talk at the inn or tavern when you arrive. Sometimes it is a real lead."""
        if loc["tier"] < 1 or not ({"inn", "tavern"} & set(loc["buildings"])):
            return ""
        if self.day - loc.get("heard_day", -999) < 12:
            return ""
        loc["heard_day"] = self.day
        rng = self.rng
        who = rng.choice(["a drunk porter", "two merchants", "an old farmer", "a pair of mercenaries", "the innkeeper", "a travelling scholar"])
        r = rng.random()
        if r < 0.30:
            lead = self._make_lead(who)
            return "[overheard] " + self._lead_text(lead)
        if r < 0.50:
            camps = [l for l in self.w["locations"].values() if l["kind"] == "bandit camp" and l["id"] not in self.p["known"] and gen.dist(l, loc) < 90]
            if camps:
                c = min(camps, key=lambda l: gen.dist(l, loc))
                self.p["known"].append(c["id"])
                return (f"[overheard] {who} mutters that caravans avoid the road near {c['name']}, "
                        f"{gen.dist(c, loc):.0f} km {compass(c['x'] - loc['x'], c['y'] - loc['y'])}: outlaws camp there. (marked on your map)")
        news = self.w.get("news", [])
        if news and r < 0.7:
            return f"[overheard] {who} gossips: {rng.choice(news[-6:])}"
        return "[overheard] " + self._colour(who.capitalize() if who.startswith("the") else who)

    # ------------------------------------------------------------ treasure leads
    def _make_lead(self, source):
        p, w, rng = self.p, self.w, self.rng
        loc = self.loc()
        ang, r = rng.uniform(0, 2 * math.pi), rng.uniform(18, 55)
        x = max(5, min(WORLD_SIZE - 5, loc["x"] + r * math.cos(ang)))
        y = max(5, min(WORLD_SIZE - 5, loc["y"] + r * math.sin(ang)))
        kind = rng.choice(LEAD_KINDS)
        site = gen.make_location(w, rng, x, y, 0, kind=kind)
        sl = w["locations"][site]
        sl["generated"] = True
        realm = max(0, min(7, p["realm"] + rng.choice([0, 0, 1])))
        role = gen.pick_beast(rng, realm, kind)
        gid = gen.gen_beast(w, rng, role, site, sl["allegiance"], realm=realm, layer=rng.randint(1, 3), now_day=self.day)
        w["npcs"][gid]["guards_cache"] = True
        sl["residents"] = [gid]
        tier = min(8, realm + 1 + (1 if rng.random() < 0.25 else 0))
        cache = []
        for _ in range(rng.randint(1, 2)):
            k = rng.choices(["manual", "medicine", "weapon", "armor", "herb"], [30, 25, 15, 10, 20])[0]
            rar = rng.choices(RARITIES, [10, 35, 40, 15])[0]
            made = library.catalog_item(w, rng, tier, "tomb", known=self._held_arts()) if k == "manual" else None
            cache.append(made or gen.gen_item(w, rng, tier, kind=k, rarity=rar))
        if self._prng("cache_lg", site).random() < LONGEVITY_CACHE_P:
            cache.append(gen.gen_item(w, rng, tier, kind="medicine", rarity="rare", effect="extend_lifespan"))
        er = self._prng("cache_el", site).random()
        if er < 0.08:
            cache.append(library.gen_element_item(w, self._prng("cache_el2", site)))
        elif er < 0.095:
            cache.append(library.gen_element_item(w, self._prng("cache_el2", site), bridge=True))
        sl["cache"] = cache
        sl["description"] = f"{kind.title()} — something valuable lies here."
        lead = {"id": gen.new_id(w, "lead"), "site": site, "guardian": gid, "source": source, "state": "open", "day": self.day,
                "dx": sl["x"] - loc["x"], "dy": sl["y"] - loc["y"], "km": round(gen.dist(sl, loc))}
        w.setdefault("leads", {})[lead["id"]] = lead
        if site not in p["known"]:
            p["known"].append(site)
        return lead

    def _lead_text(self, lead):
        sl = self.w["locations"][lead["site"]]
        g = self.w["npcs"][lead["guardian"]]
        gap = g["realm"] - self.p["realm"]
        feel = "a beast no stronger than you" if gap <= 0 else "a beast stronger than you are"
        return (f"{lead['source']} speaks of treasure at {sl['name']} ({sl['kind']}), {lead['km']} km {compass(lead['dx'], lead['dy'])}; "
                f"a {g['role']} guards it, {feel}. (marked on your map)")

    def leads(self):
        rows = []
        for l in self.w.get("leads", {}).values():
            if l["state"] != "open":
                continue
            rows.append(f"{self._lead_text(l)} Told by {l['source']}, day {l['day']}.")
        return self._finish(True, "\n".join(rows) or "No rumours of treasure yet. Listen at inns, and talk to travellers.", kind="leads")

    def _claim_cache(self, n):
        """Killing a treasure guardian opens its hoard."""
        loc = self.w["locations"].get(n["location"])
        if not loc or not loc.get("cache"):
            return ""
        got = loc.pop("cache")
        for i in got:
            self._give(i, 1)
        for l in self.w.get("leads", {}).values():
            if l["guardian"] == n["id"]:
                l["state"] = "done"
        self._deed("virtue", 0.0)
        return " Behind its lair you find the hoard: " + ", ".join(self.iname(i) for i in got) + "."
