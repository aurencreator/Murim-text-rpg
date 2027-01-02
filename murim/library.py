"""The art library: a fixed catalog of art cards (catalog.json) the engine, not the narrator, draws from.
Loot sites offer a few matching arts, the narrator picks one (the engine validates it), rituals and element items give
the routes that no manual can. Everything here uses private dice so seeded worlds are unchanged."""
import json
import random
from pathlib import Path

from .data import *
from . import rules, gen

_CATALOG = None


def catalog():
    global _CATALOG
    if _CATALOG is None:
        cards = json.loads((Path(__file__).parent / "catalog.json").read_text())
        _CATALOG = {c["id"]: c for c in cards}
    return _CATALOG


def instantiate(w, cid):
    """The one sheet for a catalog art in this world (made once, with fixed numbers, then reused)."""
    made = w.setdefault("catalog_made", {})
    if cid in made and made[cid] in w.get("techniques", {}):
        return made[cid]
    c = catalog()[cid]
    r = random.Random(cid)                                  # the same card gets the same numbers in every world
    tid = gen.gen_technique(w, r, c["tier"], c["rarity"], ttype=c["ttype"], element=c["element"], weapon=c["weapon"], forbidden=c["forbidden"], formation=c.get("formation"))
    t = w["techniques"][tid]
    t["name"], t["description"], t["align"], t["catalog_id"] = c["name"], c["desc"], c["align"], cid
    made[cid] = tid
    return tid


def pick_for(rng, tier, site, *, element=None, known=(), n=OFFER_SIZE, exclude_ritual=True, cap=False, lean_elemental=1.0):
    """Up to n distinct cards that fit a site at about this tier. The first is the engine's default."""
    pool = []
    for c in catalog().values():
        if c["id"] in known or site not in c["sites"]:
            continue
        how = c["acquire"]["how"]
        if exclude_ritual and how == "ritual":
            continue
        if how == "inheritance" and site not in ("tomb", "vault"):
            continue
        if not (tier - 1 <= c["tier"] <= (tier if cap else tier + 1)):
            continue
        w = {"common": 5, "uncommon": 4, "rare": 2, "legendary": 1}[c["rarity"]] * (3 if element and c["element"] == element else 1) * (lean_elemental if c["element"] else 1.0)
        pool.append((c, w))
    out = []
    while pool and len(out) < n:
        i = rng.choices(range(len(pool)), [w for _, w in pool])[0]
        out.append(pool.pop(i)[0])
    return out


class LibraryMixin:
    # ------------------------------------------------------------ loot: the engine offers, the narrator picks
    def _held_arts(self):
        p = self.p
        have = {self.w["techniques"][tid].get("catalog_id") for tid in p.get("techniques", {}) if tid in self.w.get("techniques", {})}
        for iid in p["inventory"]:
            it = self.item(iid)
            if it and it["kind"] == "manual":
                have.add(self.w["techniques"].get(it["technique"], {}).get("catalog_id"))
        return have - {None}

    def _catalog_manual(self, site, tier, element=None, tag=""):
        """Give a manual drawn from the library; returns its name, or None if the library has nothing for this site and tier."""
        r = self._prng("loot", site, self.day, self.p.get("kills", 0), len(self.p["inventory"]), tag)
        cards = pick_for(r, tier, site, element=element, known=self._held_arts())
        if not cards:
            return None
        iid = gen.gen_item(self.w, self.rng, cards[0]["tier"], kind="manual", catalog=cards[0]["id"])
        self._give(iid, 1)
        alts = [c["id"] for c in cards[1:]]
        self.p["offer"] = {"item": iid, "alts": alts, "swapped": False, "site": site}
        if alts:
            self._note("[loot choice] You may swap that manual once for: " + "; ".join(
                f"{a} {catalog()[a]['name']} (T{catalog()[a]['tier']} {catalog()[a]['rarity']} {self._card_tag(catalog()[a])})" for a in alts)
                + ". Tell the player it was a lucky find; they answer `pick <id>` if they want another.")
        self._maybe_recipe(site)
        return self.item(iid)["name"]

    def _beast_core(self, n):
        """A beast that lived on one element's ground may carry a core of it (kings far more often)."""
        el = n.get("element")
        if el not in ELEMENT_ITEMS or n["role"] not in BEASTS:
            return None
        if self._prng("core", n["id"]).random() >= (0.4 if n.get("king") else 0.06 + 0.02 * n["realm"]):
            return None
        iid = gen_element_item(self.w, self._prng("core2", n["id"]), el)
        self.w["items"][iid]["name"] = f"{n['role'].title()} Core ({el})"
        return iid

    @staticmethod
    def _card_tag(c):
        if c["ttype"] == "strike":
            return f"{c['element'] or 'qi'} strike"
        if c.get("formation"):
            return f"{c['element'] + ' ' if c['element'] else ''}{c['formation']} formation"
        return f"{c['weapon']} art" if c["ttype"] == "weapon" else (f"{c['element']} support" if c["element"] else "support") if c["ttype"] == "support" else c["ttype"]

    def pick(self, art_id=""):
        p = self.p
        o = p.get("offer")
        if not o or o["swapped"]:
            return self._fail("There is no loot choice open.")
        if art_id not in o["alts"]:
            return self._fail("Pick one of: " + ", ".join(o["alts"]))
        if o["item"] not in p["inventory"]:
            return self._fail("You no longer hold the manual you found, so the choice has passed.")
        self._remove_item(o["item"], 1)
        iid = gen.gen_item(self.w, self.rng, catalog()[art_id]["tier"], kind="manual", catalog=art_id)
        self._give(iid, 1)
        o["swapped"], o["item"] = True, iid
        return self._finish(True, f"You take {self.item(iid)['name']} instead.", kind="pick")

    def library(self, a="", b=""):
        """Narrator reference: a few catalog arts by element or kind (never read out ones the character has not found)."""
        els = {e.lower(): e for e in ELEMENTS}
        want_e = els.get(a.lower()) if a else None
        kinds = {"strike", "weapon", "support", "movement", "body"}
        want_k = a.lower() if a.lower() in kinds else None
        tier = int(next((x for x in (a, b) if str(x).isdigit()), 0))
        rows = []
        for c in catalog().values():
            if (want_e and c["element"] != want_e) or (want_k and c["ttype"] != want_k) or (tier and c["tier"] != tier):
                continue
            rows.append(f"{c['id']} {c['name']} T{c['tier']} {c['rarity']} {self._card_tag(c)} [{c['acquire']['how']}]")
        if not rows:
            return self._fail("Nothing like that in the library.")
        return self._finish(True, f"Library ({len(rows)} match; showing 8; for the narrator's reference only):\n" + "\n".join(rows[:8]), kind="library")

    # ------------------------------------------------------------ rites: every ritual art and every signature art of tier 3+ has its own rite
    def rites(self, target=""):
        """Ask a demonic or unorthodox master about dark rites: a stranger gets nothing, an acquaintance a rumour, a friend the rite itself (for a price)."""
        p = self.p
        n = self._find_npc(target) if target else None
        if not n or n["type"] == "beast":
            return self._fail("Name someone here to ask (rites <name>).")
        att = self.attitude(n)
        if not n.get("rites"):
            return self._finish(True, f"{n['name']} gives you a blank look; whatever they know, it is not that.", kind="rites", npc=n["id"])
        if att < RITE_RUMOUR_ATT:
            return self._finish(True, f"{n['name']} studies you and says nothing. Not to a stranger.", kind="rites", npc=n["id"])
        cid = n["rites"][0]
        c = catalog()[cid]
        if cid in p.get("recipes", []):
            return self._finish(True, f"{n['name']} nods: you already know the {c['rite']['name']}.", kind="rites", npc=n["id"])
        if att < RITE_TEACH_ATT:
            rumours = p.setdefault("rumours", [])
            if cid not in rumours:
                rumours.append(cid)
            k = next(iter(c["rite"]["needs"]))
            return self._finish(True, f"{n['name']} lowers their voice. A rumour, only: there is a rite for the {c['name']}, and it begins with {self._need_phrase(k, c['rite']['needs'][k])}. Earn their trust if you want the whole of it.", kind="rites", npc=n["id"])
        price = int(200 * PRICE_TIER_STEP ** c["tier"])
        if p["money"] < price:
            return self._fail(f"{n['name']} will teach you the {c['rite']['name']} for {rules.money_str(price)}; you cannot pay it.")
        p["money"] -= price
        p.setdefault("recipes", []).append(cid)
        self._deed("sin", 1.0)
        return self._finish(True, f"For {rules.money_str(price)}, {n['name']} teaches you the {c['rite']['name']} ({cid}). Use `ritual {cid}` to see what it demands.", kind="rites", npc=n["id"])

    def _maybe_recipe(self, site):
        if site not in ("tomb", "vault", "master"):
            return
        r = self._prng("recipe", site, self.day, self.p.get("kills", 0))
        if r.random() >= RECIPE_FIND_P:
            return
        known = self.p.setdefault("recipes", [])
        top = self.p["realm"] + 2
        left = [c for c in catalog().values() if "rite" in c and c["id"] not in known and c["tier"] <= top and c["id"] not in self._held_arts()]
        if left:
            c = r.choice(left)
            known.append(c["id"])
            self._note(f"✦ Among the papers you find the {c['rite']['name']} ({c['id']}). (Use `ritual {c['id']}` to see what it demands.)")

    @staticmethod
    def _need_phrase(k, v):
        n = v["n"] if isinstance(v, dict) else v
        if k == "herb":
            grade = f" of {['common', 'uncommon', 'rare', 'legendary'][v['rarity']]} grade or better" if v["rarity"] else ""
            return f"{n} herbs{grade}"
        if k == "core":
            return f"{n} {(v['element'] or 'element').lower()} core{'s' if n > 1 else ''}"
        if k == "higher_kills":
            return f"{n} foes of {REALMS[v['realm']]} or higher killed"
        if k == "silver":
            return f"{rules.money_str(n)} burned as offering"
        if k == "hp_cost":
            return f"{int(n * 100)}% of your life poured out"
        if k == "weapon":
            return f"a weapon of tier {n}+ broken as sacrifice"
        if k == "place":
            return f"a {v}"
        return {"human_kills": "people killed", "beast_kills": "beasts killed", "essence": "measures of drained blood", "poisoned": "poisonings survived"}[k].join([f"{n} ", ""])

    def _rite_have(self, k, v):
        """How much of a rite's requirement you have: (have, need, met)."""
        p = self.p
        if k == "human_kills":
            return p.get("kills_by", {}).get("human", 0), v, p.get("kills_by", {}).get("human", 0) >= v
        if k == "beast_kills":
            return p.get("kills_by", {}).get("beast", 0), v, p.get("kills_by", {}).get("beast", 0) >= v
        if k == "essence":
            return p.get("essence", 0), v, p.get("essence", 0) >= v
        if k == "poisoned":
            return p.get("poisoned", 0), v, p.get("poisoned", 0) >= v
        if k == "silver":
            return p["money"], v, p["money"] >= v
        if k == "hp_cost":
            return p["hp"], int(self.pd()["max_hp"] * v) + 1, p["hp"] > int(self.pd()["max_hp"] * v) + 1
        if k == "place":
            return 1 if self.loc()["kind"] == v else 0, 1, self.loc()["kind"] == v
        if k == "weapon":
            have = sum(1 for i in p["inventory"] if self.item(i)["kind"] == "weapon" and self.item(i)["tier"] >= v and i not in p["equipped"].values())
            return have, 1, have >= 1
        if k == "herb":
            have = sum(n for i, n in p["inventory"].items() if self.item(i)["kind"] == "herb" and RARITIES.index(self.item(i)["rarity"]) >= v["rarity"])
            return have, v["n"], have >= v["n"]
        if k == "core":
            have = sum(n for i, n in p["inventory"].items() if self.item(i).get("effect") == "grant_element" and (not v["element"] or self.item(i)["element"] == v["element"]))
            return have, v["n"], have >= v["n"]
        if k == "higher_kills":
            have = sum(n for r_, n in p.get("kills_realm", {}).items() if int(r_) >= v["realm"])
            return have, v["n"], have >= v["n"]
        return 0, 1, False

    def _rite_consume(self, k, v):
        p = self.p
        if k == "essence":
            p["essence"] -= v
        elif k == "silver":
            p["money"] -= v
        elif k == "hp_cost":
            p["hp"] -= int(self.pd()["max_hp"] * v)
        elif k == "weapon":
            i = next(i for i in p["inventory"] if self.item(i)["kind"] == "weapon" and self.item(i)["tier"] >= v and i not in p["equipped"].values())
            self._remove_item(i, 1)
        elif k in ("herb", "core"):
            left = v["n"]
            for i in list(p["inventory"]):
                it = self.item(i)
                if k == "herb" and not (it["kind"] == "herb" and RARITIES.index(it["rarity"]) >= v["rarity"]):
                    continue
                if k == "core" and not (it.get("effect") == "grant_element" and (not v["element"] or it["element"] == v["element"])):
                    continue
                take = min(left, p["inventory"][i])
                self._remove_item(i, take)
                left -= take
                if not left:
                    break

    def _needs_essence(self):
        return any("essence" in catalog()[c]["rite"]["needs"] for c in self.p.get("recipes", []) if c in catalog() and "rite" in catalog()[c])

    def drain(self):
        p = self.p
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        if not self._needs_essence():
            return self._fail("You know no rite that would use a corpse's blood.")
        if not self._corpses():
            return self._fail("There is no fresh corpse here to drain.")
        p["corpses"]["n"] -= 1
        p["essence"] = p.get("essence", 0) + 1
        self._deed("sin", 0.8)
        p["fac_aff"]["Orthodox"] = p["fac_aff"].get("Orthodox", 0) - 0.5
        self._expose(4, witnesses=1)
        return self._finish(True, f"You drain the blood and keep it ({p['essence']} measures).", kind="drain")

    def _corpses(self):
        c = self.p.get("corpses") or {}
        return c.get("n", 0) if c.get("day", -9) >= self.day - 1 and c.get("loc") == self.p["loc"] else 0

    def _count_kill(self, n):
        p = self.p
        kb = p.setdefault("kills_by", {"human": 0, "beast": 0})
        kr = p.setdefault("kills_realm", {})
        kr[str(n["realm"])] = kr.get(str(n["realm"]), 0) + 1
        if n["type"] == "beast":
            kb["beast"] += 1
            return
        kb["human"] += 1
        c = p.get("corpses") or {}
        fresh = c.get("n", 0) if (c.get("day", -9) >= self.day - 1 and c.get("loc") == p["loc"]) else 0
        p["corpses"] = {"n": fresh + 1, "day": self.day, "loc": p["loc"]}

    def ritual(self, art_id=""):
        """No argument: the rites you know and how far along each is. With an art id: attempt that art's rite."""
        p = self.p
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        cat = catalog()
        known = [c for c in p.get("recipes", []) if c in cat and "rite" in cat[c]]
        if not art_id:
            if not known:
                return self._finish(True, "You know no rites.", kind="ritual")
            rows = []
            for cid in known[:6]:
                c = cat[cid]
                st = [self._rite_have(k, v) for k, v in c["rite"]["needs"].items()]
                rows.append(f"{cid}: {c['rite']['name']} (T{c['tier']}, {int(c['rite']['fail'] * 100)}% base failure): {sum(1 for x in st if x[2])}/{len(st)} demands met")
            return self._finish(True, "\n".join(rows) + ("\n(more known; name one)" if len(known) > 6 else ""), kind="ritual")
        if art_id not in known:
            return self._fail("You know no such rite.")
        c = cat[art_id]
        R = c["rite"]
        if art_id in self._held_arts():
            return self._fail("You already know that art.")
        if c["tier"] > p["realm"] + 1:
            return self._fail("The art is beyond your realm.")
        rows, short = [], []
        for k, v in R["needs"].items():
            have, need, ok = self._rite_have(k, v)
            rows.append(f"{self._need_phrase(k, v)}: {'ready' if ok else f'{min(have, need)}/{need}' if k not in ('place', 'silver') else 'not met'}")
            if not ok:
                short.append(self._need_phrase(k, v))
        if short:
            return self._fail(f"The {R['name']} is not ready. It demands: " + "; ".join(rows) + ".")
        for k, v in R["needs"].items():
            self._rite_consume(k, v)
        n = self._run_days(R["days"])
        if self.dead:
            return self._finish(False, "You died during the rite.", kind="ritual")
        d = self.pd()
        fail = max(0.02, R["fail"] - min(0.15, 0.004 * p["insight"] + 0.003 * p["destiny"]))
        roll = self._prng("rite", art_id, self.day, p.get("pills_taken", 0), p["kills"]).random()
        self.rolls.append(f"Rite: base failure {R['fail'] * 100:.0f}% − Insight/Destiny → {fail * 100:.0f}%; rolled {roll * 100:.0f}")
        if R["sin"]:
            self._deed("sin", R["sin"])
        if R["bounty"]:
            p["bounty"] = p.get("bounty", 0) + int(60 * FINE_SCALE * PRICE_TIER_STEP ** c["tier"])
            p["fac_aff"]["Orthodox"] = p["fac_aff"].get("Orthodox", 0) - 20
            p["fac_aff"]["Imperial"] = p["fac_aff"].get("Imperial", 0) - 10
            self._expose(15, witnesses=3)
        if roll < fail:
            p["hp"] = max(1, p["hp"] - int(d["max_hp"] * 0.3))
            self.add_deviation(10 + 4 * c["tier"])
            return self._finish(False, f"After {n} days the {R['name']} collapses; what you gathered is lost and the qi lashes back (HP lost, deviation up).", kind="ritual")
        grant = c["element"] if c["element"] in ("Blood", "Venom") else None
        kind = "Blood Pearl" if c["element"] == "Blood" else "Venom Gall" if c["element"] == "Venom" else "Rite Scroll"
        iid = gen.gen_item(self.w, self.rng, c["tier"], kind="medicine", rarity=c["rarity"], effect="heal_hp")
        it = self.w["items"][iid]
        it.update(effect="teach_art", art=art_id, grant=grant, name=f"{kind} of the {c['name']}",
                  description=f"Made in the {R['name']}. Whoever takes it learns the {c['name']}" + (f" and the qi of {grant}." if grant else "."))
        it.pop("shelf", None)
        it["req_realm"] = max(0, c["tier"] - 2)
        self._give(iid, 1)
        return self._finish(True, f"After {n} days of the {R['name']} you hold {it['name']} ({iid}). Taking it (`use {iid}`) teaches the art.", kind="ritual")

    # ------------------------------------------------------------ acquired elements
    def _gain_element(self, el, bridge=False):
        """(ok, text, consumed) for taking a new element into your qi."""
        p = self.p
        held = p["affinity"]
        if el in held:
            return False, f"Your qi already carries {el}.", False
        cap = rules.elem_cap(p)
        if len(held) >= cap:
            return False, f"Your body can hold only {cap} elements and already holds them; there is no room for {el}.", False
        clash = [h for h in held if OPPOSED.get(h) == el]
        if clash and not bridge and not CONSTITUTIONS[p["con"]].get("cap_all"):
            return False, f"Your {clash[0]} qi would tear itself apart against {el}. Only something that bridges opposites could make room.", False
        return True, "", True

    def _grant_element(self, it):
        p, d = self.p, self.pd()
        el = it["element"]
        ok, text, consumed = self._gain_element(el, bool(it.get("bridge")))
        if not ok:
            return None, text
        ch = max(0.1, min(0.95, GRANT_BASE - GRANT_PER_HELD * (len(p["affinity"]) - 1) + 0.005 * p["insight"]))
        r = self._prng("grant", it["id"], self.day).random()
        self.rolls.append(f"Element: {GRANT_BASE:.0%} − {GRANT_PER_HELD:.0%}×held + insight → {ch:.0%}; rolled {r * 100:.0f}")
        if r >= ch:
            p["hp"] = max(1, p["hp"] - int(d["max_hp"] * 0.3))
            self.add_deviation(20)
            return True, f"the {el.lower()} qi rejects you and tears through your meridians (HP lost, +20% deviation)"
        return True, self._add_element(el)

    def _add_element(self, el):
        p = self.p
        before = {c for c in COMPOUNDS if rules.is_affine(p["affinity"], c)}
        p["affinity"].append(el)
        after = {c for c in COMPOUNDS if rules.is_affine(p["affinity"], c)}
        extra = "".join(f" You can now wield {c} arts as your own." for c in after - before)
        return f"{el.lower()} qi settles into your meridians and becomes yours.{extra}"

    def _teach_art_pill(self, it):
        p = self.p
        ok, text = False, ""
        if it.get("grant"):
            ok, text, _ = self._gain_element(it["grant"], False)
            if not ok and "already" not in text:
                return None, text
        tid = instantiate(self.w, it["art"])
        t = self.w["techniques"][tid]
        ok2, ltext = self._learn(t, "")
        if not ok2:
            return None, ltext
        extra = ""
        if ok and it.get("grant") and it["grant"] not in p["affinity"]:
            extra = " " + self._add_element(it["grant"])
        return True, ltext + extra


def catalog_item(w, rng, tier, site, *, element=None, known=(), cap=False, lean_elemental=1.0):
    """A manual item drawn from the library for a site (used where there is no player to ask, e.g. shop stock and treasure caches)."""
    cards = pick_for(rng, tier, site, element=element, known=known, n=1, cap=cap, lean_elemental=lean_elemental)
    return gen.gen_item(w, rng, cards[0]["tier"], kind="manual", catalog=cards[0]["id"]) if cards else None


def gen_element_item(w, rng, element=None, *, bridge=False):
    """An item that gives its element to whoever takes it: a spirit flame, an ancient spring's water, a beast's core..."""
    if bridge:
        name, tier = BRIDGE_ITEM
        element = element or rng.choice(ELEMENTS[:4])
    else:
        element = element or rng.choice(list(ELEMENT_ITEMS))
        name, tier = ELEMENT_ITEMS[element]
    iid = gen.gen_item(w, rng, tier, kind="medicine", rarity="legendary" if bridge else "rare", effect="heal_hp")
    it = w["items"][iid]
    it.update(effect="grant_element", element=element, name=name if not bridge else f"{name} ({element})", bridge=bridge,
              description=("A lotus that lets opposites share one body. " if bridge else "") + f"Whoever takes it may bind {element.lower()} to their qi, at a risk.")
    it.pop("shelf", None)
    it["req_realm"] = max(0, tier - 3)
    return iid
