"""Stealing: pickpocketing, shelf theft (shops and caravans), night burglary, being caught, local heat, fencing, cutpurses.

The engine rolls everything; the chatbot only dramatises. Hidden numbers (heat, suspicion) never appear in output."""
import random

from .data import *
from . import gen, rules

HEAT_DECAY = 0.5                                   # heat points a district forgets per day
RARITY_LOCK = {"common": 1.0, "uncommon": 1.1, "rare": 1.25, "legendary": 1.5}
KIND_LOCK = {"medicine": 1.0, "herb": 1.0, "material": 1.05, "container": 1.1, "manual": 1.2, "weapon": 1.4, "armor": 1.6, "breakthrough": 1.15}
WATCH_ROLE = {"guard": 1.3, "guard captain": 1.4, "mercenary": 1.2, "magistrate": 1.1, "merchant": 1.0, "innkeeper": 1.0}
GUARDS = ("guard", "guard captain")
PURSE_ROLE = {"merchant": 2.5, "innkeeper": 1.5, "magistrate": 2.0, "elder": 3.0, "scholar": 1.0, "guard": 0.8, "guard captain": 1.0,
              "farmer": 0.5, "porter": 0.4}
POOR_ROLES = ("farmer", "porter", "scholar")
OUTLAW_ROLES = ("bandit", "assassin", "smuggler")
CUTPURSE_P = {2: 0.004, 3: 0.010, 4: 0.020, 5: 0.025, 6: 0.030}       # per day in a settlement
# building -> (coin multiplier on the district's haul, lock difficulty, sin weight, bounty multiplier if you are caught)
BURGLE = {"inn": (0.8, 1.0, 1.0, 1.0), "shrine": (0.6, 1.1, 2.2, 1.0), "magistrate_office": (3.0, 1.7, 1.5, 3.0),
          "sect_branch": (3.0, 1.8, 1.3, 2.0), "sect_headquarters": (4.0, 2.2, 1.3, 2.5)}


class TheftMixin:
    # ------------------------------------------------------------ heat: what this district thinks of a thief
    def _prng(self, *parts):
        """Private dice for the world's own doings, so the main sequence stays untouched."""
        return random.Random(":".join([str(self.s.get("seed", 0))] + [str(x) for x in parts]))

    def _heat(self, lid=None):
        h = self.p.get("heat", {}).get(lid or self.p["loc"])
        return max(0.0, h[0] - HEAT_DECAY * (self.day - h[1])) if h else 0.0

    def _add_heat(self, amount, lid=None):
        lid = lid or self.p["loc"]
        self.p.setdefault("heat", {})[lid] = [min(100.0, self._heat(lid) + amount), self.day]

    def _heat_pen(self, n):
        """Honest folk think less of you where you are known as a thief. Cheats, demonic folk and beasts do not care."""
        if n.get("swindler") or n.get("allegiance") == "Demonic" or n.get("type") == "beast":
            return 0.0
        return self._heat(n.get("location")) / 4

    def _heat_line(self):
        h = self._heat()
        if h >= 50:
            return "\nThe watch has been told to look out for a thief."
        if h >= 20:
            return "\nWary eyes follow you; people here have been talking about a thief."
        return ""

    # ------------------------------------------------------------ rolls
    def _alert_of(self, n):
        d = rules.derived(n)
        m = WATCH_ROLE.get(n["role"], 0.6) * (1.4 if n.get("wary_until", -1) > self.day else 1.0)
        return (d["will"] + 0.5 * d["haste"]) * m

    def _people(self):
        return [x for x in (self.npc(i) for i in self.loc()["residents"]) if x and x["is_alive"] and x["type"] != "beast"]

    def _attempt(self, target, lock=1.0, night=False, label="Theft"):
        """One stealth contest. Returns r (your skill over their alertness) and who is the sharpest watcher."""
        loc, d = self.loc(), self.pd()
        people = self._people()
        best, who = 0.0, None
        others = [n for n in people if n is not target]
        wagon = [n for n in others if n["role"] == "mercenary"]                        # caravan guards stand by the goods
        watch = [n for n in others if n["role"] in GUARDS]
        near = ([target] if target in people else []) + wagon[:2] + (watch[:1] if (watch and (night or self.rng.random() < 0.5)) else []) \
            + self.rng.sample(others, min(2, len(others)))                           # only those who could actually see
        for n in near:
            a = self._alert_of(n)
            if night:
                if n is target:
                    a *= 0.4                                           # asleep
                elif n["role"] in GUARDS:
                    a *= 0.9
                else:
                    continue
            elif n is not target:
                a *= 0.7 if n["role"] in GUARDS + ("mercenary",) else 0.4   # the watch scans the street, bystanders mind their own business
            if a > best:
                best, who = a, n
        base = best or (5 + 3 * loc["tier"])
        crowd = 1.0 if night else 1 + min(0.15, 0.01 * len(people))
        heat = 1 + self._heat() / 100
        alert0 = base * lock * crowd * heat
        mine0 = (d["haste"] * (1 + self._passives()[0]) + 0.5 * d["will"] + 0.2 * self.p["insight"]) * self._stealth_factor()        # a feel for how people look and what they miss; clanking armour spoils it
        rm, ra = self.rng.uniform(0.8, 1.2), self.rng.uniform(0.8, 1.2)
        mine, alert = mine0 * rm, alert0 * ra
        r = mine / max(0.1, alert)
        self.rolls.append(f"{label}: your Haste {d['haste']:.0f} + Will×0.5 + Insight×0.2 = {mine0:.1f} × roll {rm:.2f} = {mine:.1f} vs sharpest watcher "
                          f"{who['name'] if who else 'the surroundings'} {base:.1f} × lock {lock:.2f} × crowd {crowd:.2f} × district heat {heat:.2f} = {alert0:.1f} × roll {ra:.2f} = {alert:.1f}"
                          f" → ratio {r:.2f} ({'clean' if r >= 1.25 else 'narrow' if r >= 1.0 else 'caught' if r >= 0.8 else 'caught badly'})")
        return r, who

    def _guard_here(self):
        return next((x for x in self._people() if x["role"] in GUARDS), None)

    def _fine(self, value, kind):
        return max(3, int(value * (1.0 if kind == "purse" else 0.5)))

    def _sin_weight(self, victim, base):
        if victim is None:
            return base
        if victim["is_hostile"] or victim["role"] in OUTLAW_ROLES:
            return base * 0.3
        if victim["role"] in POOR_ROLES or self.loc()["tier"] <= 1:
            return base * 1.5
        if victim.get("swindler"):
            return base * 0.7
        return base

    # ------------------------------------------------------------ taking things
    def _take_item(self, src, owner, bld, value):
        """Put a copy of a shelf item into the pack, marked as stolen. Returns its new id."""
        tid = self._clone(src)
        self._give(tid, 1)
        self.item(tid)["stolen"] = {"loc": self.p["loc"], "day": self.day, "owner": owner["id"] if owner else None,
                                    "bld": bld, "src": src, "value": int(value)}
        return tid

    def _register(self, kind, victim, value, found_in, seen=None, sect=None):
        self.w.setdefault("thefts", []).append({"kind": kind, "loc": self.p["loc"], "owner": victim["id"] if victim else None, "value": int(value),
                                                "day": self.day, "found": self.day + found_in, "seen": seen, "sect": sect})

    def _begin_caught(self, catcher, goods, coins, value, kind, victim, bad, reason=None):
        """Someone has hold of your wrist. The next command must be return, bribe, run or fight."""
        if catcher["is_hostile"] or catcher["type"] == "beast":
            return f"{catcher['name']} rounds on you. " + self._start_combat(catcher["id"], True, "")
        self.s["caught"] = {"by": catcher["id"], "goods": list(goods), "coins": int(coins), "value": int(value), "kind": kind,
                            "victim": victim["id"] if victim else catcher["id"], "loc": self.p["loc"], "guards": bool(bad or catcher["role"] in GUARDS),
                            "sin": 0.0, "reason": reason}
        what = {"accused": "points you out as the thief and grips your arm", "watch": "stops you for questioning and has a hand on your arm"}.get(reason, "catches your wrist")
        return (f"{catcher['name']} {what}. {'The watch is closing in. ' if bad else ''}"
                f"[caught: return (give it back and pay up) · bribe <copper> · run · fight]")

    # ------------------------------------------------------------ the commands
    def steal(self, text):
        if self.dead:
            return self._fail("You are dead.")
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        if self.s.get("caught"):
            return self._fail("Someone still has hold of you.")
        words = [t for t in str(text).split() if t]
        iid = next((t for t in words if t in self.w["items"]), None)
        name = " ".join(t for t in words if t != iid and not t.isdigit())
        if iid:
            return self._steal_shelf(iid)
        if not name:
            return self._fail("Steal from whom? `steal <person>` for a pickpocket, or `steal <item_id>` for something on a shop or caravan shelf.")
        return self._pickpocket(name)

    def _pickpocket(self, name):
        n = self._find_npc(name)
        p, rng, loc = self.p, self.rng, self.loc()
        if not n:
            return self._fail("There is nobody like that here.")
        if n["type"] == "beast":
            return self._fail("Animals carry no purses.")
        T = max(1, loc["tier"])
        haul = 25 * LOOT_BASE / 40 * TIERS[T]["mult"] * REALM_INCOME ** n["realm"]
        purse = haul * PURSE_ROLE.get(n["role"], 1.0) * rng.uniform(0.3, 1.2)
        take = max(1, int(purse * rng.uniform(0.4, 0.9)))
        item = None
        if rng.random() < 0.12:
            item = gen.gen_item(self.w, rng, 1 + (n["realm"] > 0), kind=rng.choice(["medicine", "herb"]), rarity="common")
        r, who = self._attempt(n, 0.8, label="Pickpocket")
        goods = []
        p["money"] += take
        if item and self.weight() + self.item(item)["weight"] <= self.pd()["carry"]:
            goods.append(self._take_item(item, n, None, self.item(item)["value"]))
        n["wary_until"] = self.day + 5
        w = self._sin_weight(n, 0.8)
        self._deed("sin", w)
        value = take + sum(self.item(t)["value"] for t in goods)
        got = rules.money_str(take) + (f" and {self.iname(self.item(goods[0]))}" if goods else "")
        if r >= 1.0:
            seen = who["id"] if (who and who is not n) else None
            if r < 1.25:
                if who:
                    who["memory"].append(f"Day {self.day}: I think I saw the traveller {p['name']} brush against {n['name']}.")
                    who["suspects"] = True
                self._register("purse", n, value, 1, seen=who["id"] if who else None, sect=n.get("sect"))
                return self._finish(True, f"Your fingers slip into {n['name']}'s purse and out again: {got}. "
                                          f"But {who['name'] if who else 'someone'} was looking your way a heartbeat too long.", kind="steal", result="narrow")
            self._register("purse", n, value, rng.randint(0, 1), seen=seen, sect=n.get("sect"))
            return self._finish(True, f"{n['name']} never feels it. You walk on with {got}.", kind="steal", result="clean")
        catcher = who if (r < 0.8 and who and who["role"] in GUARDS) else n
        bad = r < 0.8
        c = self._begin_caught(catcher, goods, take, value, "purse", n, bad)
        if self.s.get("caught"):
            self.s["caught"]["sin"] = w
        return self._finish(True, c, kind="steal", result="caught")

    def _steal_shelf(self, iid):
        p, rng, loc = self.p, self.rng, self.loc()
        sh, e, bld = None, None, None
        for b, s in self._shops_here().items():
            for x in s["stock"]:
                if x["item"] == iid and x["qty"] > 0:
                    sh, e, bld = s, x, b
                    break
            if e:
                break
        if not e:
            return self._fail("Nobody here has that on a shelf.")
        owner = self.npc(sh["owner"])
        it = self.item(iid)
        if self.weight() + it["weight"] > self.pd()["carry"]:
            return self._fail("You couldn't carry that off.")
        lock = RARITY_LOCK[it["rarity"]] * KIND_LOCK.get(it["kind"], 1.0)
        r, who = self._attempt(owner, lock, label="Shelf theft")
        e["qty"] -= 1
        tid = self._take_item(iid, owner, bld, e["price"])
        owner["wary_until"] = self.day + 5
        w = self._sin_weight(owner, 1.0)
        self._deed("sin", w)
        name = self.iname(self.item(tid))
        if r >= 1.0:
            if r < 1.25:
                if who:
                    who["memory"].append(f"Day {self.day}: the traveller {p['name']} lingered by the goods.")
                    who["suspects"] = True
                self._register("shelf", owner, e["price"], 1, seen=who["id"] if who else None, sect=owner.get("sect"))
                return self._finish(True, f"The {name} slips into your sleeve. {who['name'] if who else 'Someone'} frowns, as if counting something, but says nothing.",
                                    kind="steal", result="narrow", item=tid)
            self._register("shelf", owner, e["price"], rng.randint(1, 4), sect=owner.get("sect"))
            return self._finish(True, f"While {owner['name']} is turned away, the {name} is yours. Nobody notices.", kind="steal", result="clean", item=tid)
        bad = r < 0.8
        catcher = who if (who and who is not owner and who["role"] in GUARDS + ("mercenary",)) else owner
        c = self._begin_caught(catcher, [tid], 0, e["price"], "shelf", owner, bad)
        if self.s.get("caught"):
            self.s["caught"]["sin"] = w
        return self._finish(True, c, kind="steal", result="caught")

    def burgle(self, target):
        if self.dead:
            return self._fail("You are dead.")
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        if self.s.get("caught"):
            return self._fail("Someone still has hold of you.")
        loc, p, rng = self.loc(), self.p, self.rng
        b = str(target).strip().lower().replace(" ", "_")
        if loc["tier"] < 1:
            return self._fail("There is nothing to break into out here.")
        shop = self._shops_here().get(b)
        if b not in loc["buildings"] and not shop:
            return self._fail("There is no such building here. Try one of: " + ", ".join(loc["buildings"]) + ".")
        spec = BURGLE.get(b)
        if not (shop or spec):
            return self._fail("Nothing in there is worth the risk.")
        if shop:
            owner = self.npc(shop["owner"])
        else:
            owner = self._need_building(b)
            owner = owner if isinstance(owner, dict) else None
        T = loc["tier"]
        haul = 25 * LOOT_BASE / 40 * TIERS[T]["mult"] * REALM_INCOME ** TIERS[T]["npc_realm"]
        mult, lock, sin, bmult = spec if spec else (0.6, 1.2, 1.2, 1.5)
        r, who = self._attempt(owner, lock, night=True, label="Burglary")
        goods, shelf_refs, coins, value = [], [], int(haul * mult * rng.uniform(0.6, 1.4)), 0
        if shop:
            stock = [x for x in shop["stock"] if x["qty"] > 0 and self.weight() + self.item(x["item"])["weight"] <= self.pd()["carry"]]
            rng.shuffle(stock)
            for x in stock[: (2 if r >= 1.25 else 1)]:
                x["qty"] -= 1
                goods.append(self._take_item(x["item"], owner, b, x["price"]))
                value += x["price"]
            coins = int(coins * 0.5)
        p["money"] += coins
        value += coins
        w = self._sin_weight(owner, sin)
        self._deed("sin", w)
        loot = rules.money_str(coins) + "".join(f", {self.iname(self.item(t))}" for t in goods)
        sect = owner.get("sect") if owner else None
        if r >= 1.0:
            seen = who["id"] if (who and who is not owner) else None
            self._register("burgle", owner, value, 1, seen=seen if r < 1.25 else None, sect=sect)
            if r < 1.25 and who:
                who["suspects"] = True
            self._run_days(1)
            tail = " A patrolling guard's lantern swung close; you held your breath until it passed." if r < 1.25 else ""
            return self._finish(True, f"Under cover of night you slip into the {b.replace('_', ' ')} and out again with {loot}.{tail}", kind="burgle",
                                result="narrow" if r < 1.25 else "clean")
        bad = r < 0.8
        catcher = (who if who and who["role"] in GUARDS else owner or who) if bad else (owner or who)
        if catcher is None:                                                    # nobody there to catch you: the lock simply beats you
            p["money"] -= coins
            self._deed("sin", -w)
            return self._finish(False, "The lock defeats you in the dark, and you slip away empty-handed.", kind="burgle", result="abort")
        c = self._begin_caught(catcher, goods, coins, value, "burgle", owner, bad)
        if self.s.get("caught"):
            self.s["caught"]["sin"] = w
            self.s["caught"]["bmult"] = bmult
        return self._finish(True, c, kind="burgle", result="caught")

    # ------------------------------------------------------------ being caught
    def _undo_loot(self, c):
        p = self.p
        for tid in c["goods"]:
            if tid in p["inventory"]:
                st = self.item(tid).get("stolen") or {}
                self._remove_item(tid, 1)
                sh = self.w["shops"].get(st.get("loc"), {}).get(st.get("bld")) if st.get("bld") else None
                if sh:
                    for x in sh["stock"]:
                        if x["item"] == st.get("src"):
                            x["qty"] += 1
                            break
        p["money"] -= min(p["money"], c["coins"])

    def _owed_goods(self, c):
        """Everything you still carry that was taken from this victim here (for an accusation, a stop by the watch)."""
        inv = self.p["inventory"]
        return [t for t in inv if (self.item(t).get("stolen") or {}).get("owner") == c["victim"] and self.item(t)["stolen"]["loc"] == c["loc"]]

    def _penalise(self, c, victim, catcher, aff, sect_pen):
        p = self.p
        for x in {id(v): v for v in (victim, catcher) if v}.values():
            if x:
                x["affinity"] = max(-100, x["affinity"] - aff)
                x["memory"].append(f"Day {self.day}: I caught {p['name']} stealing.")
        if victim and victim.get("sect"):
            p["sect_aff"][victim["sect"]] = p["sect_aff"].get(victim["sect"], 0) - sect_pen
            p["fac_aff"][victim["allegiance"]] = p["fac_aff"].get(victim["allegiance"], 0) - 3

    def _seized(self, c, victim, catcher, why):
        """The watch (or an angry crowd) has you: goods back, a fine, a beating, a record."""
        p = self.p
        goods = c["goods"] + [t for t in self._owed_goods(c) if t not in c["goods"]]
        c["goods"] = goods
        self._undo_loot(c)
        fine = int(self._fine(c["value"], c["kind"]) * 2)
        paid = min(p["money"], fine)
        p["money"] -= paid
        hit = max(1, min(p["hp"] - 1, int(self.pd()["max_hp"] * 0.10)))
        p["hp"] -= hit
        bounty = int(c["value"] * 2 * c.get("bmult", 1.0)) if self.loc()["tier"] >= 2 else 0
        p["bounty"] += bounty
        self._add_heat(25)
        self._penalise(c, victim, catcher, 40, 15)
        self.s.pop("caught", None)
        return (f"{why} The goods are taken back, {rules.money_str(paid)} is taken from you as a fine, and a few blows leave you {hit} HP lighter."
                + (" The watch writes down your name." if bounty else ""))

    def caught_act(self, act, amount=0):
        c = self.s.get("caught")
        if not c:
            return self._fail("Nobody has hold of you.")
        p, rng = self.p, self.rng
        catcher, victim = self.npc(c["by"]), self.npc(c["victim"])
        name = catcher["name"]
        if act == "return":
            goods = c["goods"] + [t for t in self._owed_goods(c) if t not in c["goods"]]
            c["goods"] = goods
            self._undo_loot(c)
            fine = c["value"] if c.get("reason") in ("watch",) else self._fine(c["value"], c["kind"])
            paid = min(p["money"], fine)
            p["money"] -= paid
            self._deed("sin", -0.5 * c.get("sin", 0))
            self._add_heat(6)
            self._penalise(c, victim, catcher, 10, 5)
            self.s.pop("caught", None)
            return self._finish(True, f"You hand it back, eyes down. {name} takes it, makes you pay {rules.money_str(paid)} for the trouble, and lets you go with a warning.",
                                kind="caught", result="returned")
        if act == "bribe":
            if amount <= 0:
                return self._fail("Say how much: bribe <copper>.")
            if p["money"] < amount:
                return self._fail("You don't have that much.")
            T = max(1, self.loc()["tier"])
            need = c["value"] * 0.6 + 15 * LIVING_SCALE * TIERS[T]["mult"] * 1.8 ** catcher["realm"]
            if c["guards"]:
                need *= 2
            lean = catcher["leanings"]
            venal = 0.35 + max(-100, min(100, lean["greed"] - lean["righteousness"]) + 100) / 400
            chance = min(0.9, amount / need * venal)
            roll = rng.random()
            self.rolls.append(f"Bribe: {amount} against what it would take {need:.0f} × their price ({venal:.2f}) → {chance * 100:.0f}% chance; rolled {roll * 100:.0f}")
            p["money"] -= amount
            if roll < chance:
                self._add_heat(4)
                catcher["memory"].append(f"Day {self.day}: took a bribe from {p['name']}.")
                self.s.pop("caught", None)
                return self._finish(True, f"{name} weighs the coins in his palm, looks at the sky, and lets go. \"I saw nothing.\" You keep what you took.", kind="caught", result="bribed")
            return self._finish(True, self._seized(c, victim, catcher, f"{name} pockets the coins and drags you in anyway."), kind="caught", result="seized")
        if act == "run":
            d = self.pd()
            e = rules.derived(catcher)
            mine, theirs = (d["haste"] + 0.5 * d["will"]) * rng.uniform(0.8, 1.2), (e["haste"] + 0.5 * e["will"]) * rng.uniform(0.8, 1.2) * (1.25 if c["guards"] else 1.0)
            self.rolls.append(f"Break free and run: your Haste + Will×0.5 {mine:.1f} vs {name} {theirs:.1f} (watch ×1.25 if they have called it) → {'away' if mine > theirs else 'caught again'}")
            if mine > theirs:
                self.s.pop("caught", None)
                bounty = int(c["value"] * 1.5 * c.get("bmult", 1.0)) if self.loc()["tier"] >= 2 else 0
                p["bounty"] += bounty
                self._add_heat(20)
                self._penalise(c, victim, catcher, 30, 10)
                if victim:
                    victim["has_blacklisted_player"] = True
                return self._finish(True, f"You wrench free and run, {name}'s shouts ringing behind you. You keep what you took, but your face is known now."
                                          + (" The watch will want a word." if bounty else ""), kind="caught", result="escaped")
            return self._finish(True, self._seized(c, victim, catcher, f"You twist away, but {name} is faster and drags you back."), kind="caught", result="seized")
        if act == "fight":
            self.s.pop("caught", None)
            if not catcher["is_hostile"] and catcher["type"] != "beast":
                self._crime(catcher)
            self._add_heat(20)
            return self._finish(True, self._start_combat(catcher["id"], True, f"You shove {name} away and reach for your weapon. "), kind="combat_start", npc=catcher["id"])
        return self._fail("Return, bribe <copper>, run or fight.")

    # ------------------------------------------------------------ the world reacts (called once per day)
    def _theft_tick(self):
        p = self.p
        if self.dead or self.s["combat"] or p.get("journey"):
            return
        loc = self.loc()
        for t in list(self.w.get("thefts", [])):
            if t["found"] > self.day:
                continue
            if self.s.get("caught"):
                t["found"] = self.day + 1
                continue
            self.w["thefts"].remove(t)
            self._discover(t)
            if self.s.get("caught") or self.s["combat"]:
                return
        T = loc["tier"]
        if T < 2 or self.s.get("caught"):
            return
        rr = self._prng("theft", self.day, p["loc"])
        h = self._heat()
        if h >= 55 and self.day - p.get("last_watch", -99) >= 5 and rr.random() < (h - 50) / 250:
            g = self._guard_here() or next((n for n in self._people() if n["role"] == "magistrate"), None)
            if g:
                p["last_watch"] = self.day
                self._add_heat(-10)
                value = int(30 * FINE_SCALE * TIERS[T]["mult"] * 1.8 ** p["realm"])
                self._note("⚠ " + self._begin_caught(g, [], 0, value, "watch", g, True, reason="watch"))
                return
        if p["money"] >= 10 and rr.random() < CUTPURSE_P.get(T, 0):
            cand = [n for n in self._people() if not n["is_hostile"] and n["leanings"]["righteousness"] < 40 and n["leanings"]["greed"] > 55
                    and n["role"] not in GUARDS and not n.get("exposed_thief")]
            if cand:
                self._cutpurse(rr.choice(cand), rr)

    def _cutpurse(self, n, rr):
        p, d = self.p, self.pd()
        e = rules.derived(n)
        skill = (e["haste"] + 0.5 * e["will"]) * rr.uniform(0.8, 1.2)
        aware = (d["will"] + 0.5 * d["haste"] + 0.3 * p["insight"]) * rr.uniform(0.8, 1.2)
        take = max(1, int(p["money"] * rr.uniform(0.08, 0.22)))
        if skill >= aware:
            p["money"] -= take
            n["memory"].append(f"Day {self.day}: I lifted a purse from the traveller {p['name']}.")
            self._note("⚠ Later, reaching for a coin, you find your purse lighter than it should be.")
            return
        n["exposed_thief"] = True
        n["affinity"] = max(-100, n["affinity"] - 30)
        n["memory"].append(f"Day {self.day}: {p['name']} caught my hand in their belt.")
        back = int(take * 0.5) if aware > skill * 1.3 else 0
        p["money"] += back
        self._note(f"⚠ You catch {n['name']}'s hand at your belt and twist it away" + (f"; coins spill from the thief's sleeve and you scoop up {rules.money_str(back)}." if back else "."))

    def _discover(self, t):
        p, loc = self.p, self.loc()
        victim = self.npc(t["owner"]) if t["owner"] else None
        here = p["loc"] == t["loc"]
        T = max(1, self.w["locations"][t["loc"]]["tier"])
        value = t["value"]
        self._add_heat(5 + min(15, value / (10 * FINE_SCALE * TIERS[T]["mult"])) * (1.3 if t.get("sect") else 1.0), t["loc"])
        if victim and victim["is_alive"]:
            victim["memory"].append(f"Day {t['day']}: something of mine went missing.")
        rr = self._prng("discover", t["day"], t["loc"], value)
        susp = min(0.95, {"shelf": 0.40, "burgle": 0.30, "purse": 0.20}[t["kind"]] + (0.4 if t.get("seen") else 0) + self._heat(t["loc"]) / 250)
        if rr.random() >= susp:
            if here and victim and victim["is_alive"] and victim["location"] == t["loc"]:
                self._note(f"{victim['name']} counts his things twice, frowning, and glances around the room.")
            return
        if victim and victim["is_alive"]:
            victim["suspects"] = True
            victim["affinity"] = max(-100, victim["affinity"] - 25)
            if victim.get("sect"):
                p["sect_aff"][victim["sect"]] = p["sect_aff"].get(victim["sect"], 0) - 8
        if here and victim and victim["is_alive"] and victim["location"] == t["loc"]:
            g = self._guard_here() if (T >= 2 and rr.random() < 0.6) else None
            catcher = g or victim
            self._note("⚠ " + self._begin_caught(catcher, [], 0, value, t["kind"], victim, bool(g), reason="accused"))
            if self.s.get("caught"):
                self.s["caught"]["bmult"] = 1.0
        elif T >= 2:
            p["bounty"] += int(value * 0.8)

    # ------------------------------------------------------------ fencing
    def _fence_ok(self, n):
        return n is not None and (n.get("swindler") or n["allegiance"] == "Demonic" or n["leanings"]["righteousness"] < 35)

    def _fence_mult(self, it):
        if not it.get("stolen"):
            return 1.0
        return 0.75 if self._fence_ok(self._open_owner()) else 0.6

    def _fence_refusal(self, n, it):
        st = it.get("stolen")
        if not st or n is None or self._fence_ok(n):
            return None
        if st["loc"] == self.p["loc"] and self.day - st["day"] <= 60:
            n["affinity"] = max(-100, n["affinity"] - 8)
            self._add_heat(10)
            return f"{n['name']} turns it over, goes cold, and pushes it back across the counter: \"I know whose this is. Get out of my shop.\""
        return None
