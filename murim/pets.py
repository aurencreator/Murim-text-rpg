"""Pets: tamed beasts that follow you, fight beside you and need real food.

A beast beaten down in a fight can be tamed (Will and Spirit against its own will, never above your realm). Its bloodline
purity decides its grade (Mongrel to Primordial): the purer, the stronger, and the dearer its meals. Sacred beasts eat herbs
and pills; demonic ones eat beast meat and parts, and some of them, left hungry, want more than meat. All dice here are
private streams, so a seeded world is never disturbed.
"""
import random

from . import rules, gen
from .data import *


class PetMixin:
    # ------------------------------------------------------------------ making one
    def _pet_roll(self, n):
        """Everything about a beast's blood is fixed by the world seed and the beast itself, so asking twice gives the same answer."""
        rr = self._prng("pet", n["id"])
        purity = rules.pet_purity(rr, n["realm"], n["layer"], n.get("species", n["role"]))
        sp = n.get("species", n["role"])
        demonic = rr.random() < PET_DEMONIC_P.get(sp, 0.2)
        craves = demonic and rr.random() < PET_CRAVE_P
        return purity, rules.pet_grade_of(purity), ("demonic" if demonic else "sacred"), craves

    def _pet_from(self, n):
        purity, grade, align, craves = self._pet_roll(n)
        keep = ("name", "type", "role", "stats", "realm", "layer", "inner_qi", "style", "element", "weapon", "destiny", "gear", "species")
        base = {k: n[k] for k in keep if k in n}
        base["id"] = "pb_" + n["id"]
        base["hp"] = 1
        pet = {"id": "pet_" + n["id"], "name": n["name"], "species": n.get("species", n["role"]), "grade": grade, "purity": purity, "align": align,
               "craves": craves, "level": 1, "xp": 0, "bond": 0, "fed": self.day, "downed": False, "base": base, "tamed_day": self.day, "stained": 0}
        pet["hp"] = max(1, min(int(n["hp"]), self._cb_pet(pet)["d"]["max_hp"]))
        return pet

    def _cb_pet(self, pet):
        """A pet as a combat body, scaled by grade, level, bond and hunger."""
        D = self._cb_npc(pet["base"])
        m = rules.pet_power(pet, self.day)
        D["d"] = dict(D["d"])
        for k in ("might", "spirit", "poise_total"):
            D["d"][k] *= m
        m *= 1 + TAMER_POWER * self._tamer_frac()
        for k in ("might", "spirit", "poise_total"):
            D["d"][k] *= 1 + TAMER_POWER * self._tamer_frac()
        D["d"]["max_hp"] = max(1, int(D["d"]["max_hp"] * m))
        D["d"]["melee_mult"] = m
        D["weapon_power"] *= m
        D["name"] = pet["name"]
        return D

    def _tamer_frac(self):
        return rules.mastery_frac(self.p["mastery"].get("Taming", 0))

    def _pet_slots(self):
        return rules.pet_slots(self.p["realm"], self._tamer_frac())

    def _find_pet(self, ref):
        pets = self.p.get("pets", [])
        ref = (ref or "").strip().lower()
        if not ref:
            return pets[0] if len(pets) == 1 else None
        if ref.isdigit() and 1 <= int(ref) <= len(pets):
            return pets[int(ref) - 1]
        return next((x for x in pets if x["id"] == ref or ref in x["name"].lower() or ref == x["species"]), None)

    def _pet_food_need(self, pet):
        return PET_GRADES[pet["grade"] - 1][2]

    def _pet_food_ok(self, pet, it):
        """Sacred pets eat herbs and pills, demonic pets eat beast meat and parts; either way the tier must reach the grade's need."""
        if it["tier"] < self._pet_food_need(pet):
            return False
        if pet["align"] == "sacred":
            return it["kind"] in ("herb", "medicine")
        return it["kind"] == "material" and bool(it.get("species")) and it.get("part") in ("meat", "bone", "fang", "gall")

    def _pet_food_text(self, pet):
        need = self._pet_food_need(pet)
        return (f"herbs or pills of tier {need} or better" if pet["align"] == "sacred" else f"beast meat or parts (meat, bone, fang, gall) of tier {need} or better")

    # ------------------------------------------------------------------ commands
    def pets(self, ref=None):
        p = self.p
        pets = p.setdefault("pets", [])
        if ref:
            x = self._find_pet(ref)
            if not x:
                return self._fail("You have no such companion.")
            d = rules.pet_hunger(x, self.day)
            C = self._cb_pet(x)
            lines = [f"{x['name']}: a {PET_GRADES[x['grade'] - 1][0]} {x['align']} {x['species']}, level {x['level']}{', evolved x' + str(x['evo']) if x.get('evo') else ''}, bond {x['bond']}{', on guard at your house' if x.get('post') else ''}.",
                     f"Health {max(0, x['hp'])}/{C['d']['max_hp']}{' (down, resting)' if x['downed'] else ''}. It is {rules.pet_hunger_word(d)}"
                     f" (last fed {d} day{'s' if d != 1 else ''} ago, a meal lasts {PET_FEED_EVERY}).",
                     f"It needs {self._pet_food_text(x)}."]
            if x["craves"] and d >= PET_FEED_EVERY:
                lines.append("It watches the people around you with too much interest.")
            if x["stained"]:
                lines.append("There is something about it that makes honest folk step aside.")
            return self._finish(True, " ".join(lines), kind="pet")
        if not pets:
            return self._finish(True, rules.window([("COMPANIONS", f"Lead 0/{self._pet_slots()}")], [("PETS", ["None yet. Beat a wild beast down to half health and tame it,", "or adopt a cub from a beast handler."])], width=56), kind="pets")
        rows = []
        for i, x in enumerate(pets, 1):
            d = rules.pet_hunger(x, self.day)
            rows.append([i, x["name"], PET_GRADES[x["grade"] - 1][0], x["align"], x["level"], x["bond"],
                         "egg" if x.get("egg") else "down" if x["downed"] else f"{max(0, x['hp'])}/{self._cb_pet(x)['d']['max_hp']}", ("egg" if x.get("egg") else rules.pet_hunger_word(d)) + (", on guard at home" if x.get("post") else "") + (", cub" if x.get("cub") else "") + (f", {x['role']}" if x.get("role", "fighter") != "fighter" else "")])
        lines = []
        for r in rows:
            lines.append(f"{r[0]}  {r[1]}  {r[2]} {r[3]} · level {r[4]} · bond {r[5]}")
            lines += rules.wrap(f"HP {r[6]} · {r[7]}", 52, 4)
        return self._finish(True, rules.window([("COMPANIONS", f"Lead {len([x for x in pets if not x.get('post')])}/{self._pet_slots()}")], [("PETS", lines)], width=56)
                            + "\nfeed <#> <item>, release <#>, stay/call <#>, role <#> fighter|scout|mount", kind="pets")

    def feed(self, ref, item_id):
        p = self.p
        x = self._find_pet(ref)
        if not x:
            return self._fail("Feed whom? (feed <#> <item id>; see 'pets')")
        if x.get("post") and p["loc"] != p.get("start_loc"):
            return self._fail(f"{x['name']} is back at your house.")
        if x.get("egg"):
            return self._fail(f"{x['name']} is an egg and needs no food.")
        if not item_id or item_id not in p["inventory"]:
            return self._fail("You are not carrying that.")
        it = self.item(item_id)
        if not self._pet_food_ok(x, it):
            return self._fail(f"{x['name']} will not eat that. It needs {self._pet_food_text(x)}.")
        self._remove_item(item_id)
        extra = it["tier"] - self._pet_food_need(x)
        x["fed"] = self.day
        x["bond"] = min(100, x["bond"] + 2 + extra)
        p["mastery"]["Taming"] = p["mastery"].get("Taming", 0) + 6
        x["craving_noted"] = False
        return self._finish(True, f"{x['name']} wolfs down {self.iname(it)}. It will not be hungry for {PET_FEED_EVERY} days.", kind="feed")

    def release(self, ref):
        x = self._find_pet(ref)
        if not x:
            return self._fail("Release whom? (release <#>)")
        if x.get("post") and self.p["loc"] != self.p.get("start_loc"):
            return self._fail(f"{x['name']} is back at your house.")
        self.p["pets"].remove(x)
        return self._finish(True, f"You loose {x['name']} and it slinks off into the wild.", kind="release")

    def role(self, ref, which):
        x = self._find_pet(ref)
        if not x:
            return self._fail("Which companion? (role <#> fighter|scout|mount)")
        which = (which or "").lower()
        if which not in PET_ROLES:
            return self._fail("Roles: fighter (strikes in every fight), scout (helps you avoid road ambushes), mount (cuts travel time). A scout or mount stays out of fights.")
        if x.get("egg") or x.get("cub"):
            return self._fail(f"{x['name']} is still too young.")
        if which == "scout" and x["species"] not in PET_SCOUTS:
            return self._fail(f"A {x['species']} makes a poor scout.")
        if which == "mount" and (x["species"] not in PET_MOUNTS or x["grade"] < 2):
            return self._fail(f"{x['name']} cannot carry you" + (" (a Mongrel is too weak)." if x["species"] in PET_MOUNTS else "."))
        x["role"] = which
        return self._finish(True, f"{x['name']} will {'fight beside you' if which == 'fighter' else 'scout ahead of you' if which == 'scout' else 'carry you on the road'}.", kind="role")

    def _mount(self):
        return next((x for x in self.p.get("pets", []) if x.get("role") == "mount" and rules.pet_ready(x, self.day)), None)

    def _scout(self):
        return next((x for x in self.p.get("pets", []) if x.get("role") == "scout" and rules.pet_ready(x, self.day)), None)

    # ------------------------------------------------------------------ the beast handler
    def _ensure_handler(self, loc):
        """Larger places may have a beast handler. Decided once, on first sight, by private dice (so generated worlds never shift)."""
        if loc["tier"] < 3 or not loc.get("generated") or loc.get("handler_rolled"):
            return
        loc["handler_rolled"] = True
        rr = self._prng("handler", loc["id"])
        if rr.random() >= PET_HANDLER_P.get(loc["tier"], 0.5):
            return
        nid = gen.gen_npc(self.w, rr, "merchant", loc["id"], loc["allegiance"], realm=min(2, loc["tier"] // 3), building="beast_handler", now_day=self.day, kin=loc.get("species"))
        self.w["npcs"][nid]["title"] = "beast handler"
        loc["residents"].append(nid)
        loc["buildings"].append("beast_handler")

    def _cub_stock(self, loc):
        win = self.day // PET_CUB_WINDOW
        st = loc.get("cubs")
        if not st or st["win"] != win:
            rr = self._prng("cubs", loc["id"], win)
            top = min(6, loc["tier"])
            stock = []
            for _ in range(PET_CUB_STOCK):
                g = rr.choices(range(1, top + 1), [top + 1 - i for i in range(1, top + 1)])[0]
                sp = rr.choice(list(BEASTS))
                purity = rr.randint(*PET_PURITY_BAND[g - 1])
                demonic = rr.random() < PET_DEMONIC_P.get(sp, 0.2)
                egg = rr.random() < PET_EGG_P
                stock.append({"species": sp, "grade": g, "purity": purity, "align": "demonic" if demonic else "sacred",
                              "craves": bool(demonic and rr.random() < PET_CRAVE_P), "egg": egg,
                              "price": int(rules.pet_price(g) * (PET_EGG_PRICE if egg else 1.0))})
            st = loc["cubs"] = {"win": win, "stock": stock}
        return st["stock"]

    def _handler_here(self):
        loc = self.loc()
        self._ensure_handler(loc)
        return loc if "beast_handler" in loc["buildings"] else None

    def cubs(self):
        loc = self._handler_here()
        if not loc:
            return self._fail("There is no beast handler here.")
        stock = self._cub_stock(loc)
        if not stock:
            return self._finish(True, "The handler's pens are empty for now; try again in a few days.", kind="cubs")
        lines = []
        for i, x in enumerate(stock, 1):
            lines.append(f"{i}  {x['species'].title()} {'egg' if x.get('egg') else 'cub'} · {PET_GRADES[x['grade'] - 1][0]} {x['align']} · {rules.money_str(x['price'])}")
            lines.append(f"    eats tier {PET_GRADES[x['grade'] - 1][2]}+ " + ("herbs, pills" if x["align"] == "sacred" else "beast meat, parts") + (f"; hatches in {PET_EGG_DAYS} days" if x.get("egg") else ""))
        win = rules.window([("BEAST HANDLER", f"Purse {rules.money_str(self.p['money'])}")], [("CUBS", lines)], width=56)
        return self._finish(True, win + f"\nEggs hatch in {PET_EGG_DAYS} days; a cub needs {PET_CUB_DAYS} fed days to grow up and cannot fight until then. adopt <#>, sellpet <#>.", kind="cubs")

    def adopt(self, num):
        p = self.p
        loc = self._handler_here()
        if not loc:
            return self._fail("There is no beast handler here.")
        stock = self._cub_stock(loc)
        if not str(num).isdigit() or not 1 <= int(num) <= len(stock):
            return self._fail("Adopt which cub? (cubs, then adopt <#>)")
        spec = stock[int(num) - 1]
        if len([x for x in p.setdefault("pets", []) if not x.get("post")]) >= self._pet_slots() or len(p["pets"]) >= self._pet_slots() + PET_HOME_EXTRA:
            return self._fail(f"You cannot lead another beast (you can lead {self._pet_slots()}). Release one or leave it on guard at home.")
        if p["money"] < spec["price"]:
            return self._fail(f"The handler wants {rules.money_str(spec['price'])}; you have {rules.money_str(p['money'])}.")
        sp = spec["species"]
        lo, hi = BEASTS[sp]["realm"]
        realm = max(lo, min(hi, (spec["grade"] - 1) // 2))
        rr = self._prng("cubnpc", loc["id"], self.day, int(num), spec["purity"])
        nid = gen.gen_beast(self.w, rr, sp, loc["id"], loc["allegiance"], realm=realm, layer=0, now_day=self.day)
        n = self.w["npcs"].pop(nid)                                       # only its body is wanted; it was never a wild beast
        pet = self._pet_from(n)
        pet.update(grade=spec["grade"], purity=spec["purity"], align=spec["align"], craves=spec["craves"], cub=True, growth=0, bond=2)
        pet["name"] = n["name"] + " Cub"
        if spec.get("egg"):
            pet.update(egg=True, cub=False, hatch=self.day + PET_EGG_DAYS, bond=0, name=n["name"] + " Egg")
        pet["hp"] = self._cb_pet(pet)["d"]["max_hp"]
        p["money"] -= spec["price"]
        p["pets"].append(pet)
        stock.pop(int(num) - 1)
        if pet.get("egg"):
            return self._finish(True, f"You pay {rules.money_str(spec['price'])} and carry off {pet['name']}: a {PET_GRADES[pet['grade'] - 1][0]} {pet['align']} {sp}, due to hatch in {PET_EGG_DAYS} days.", kind="adopt")
        return self._finish(True, f"You pay {rules.money_str(spec['price'])} and the handler hands over {pet['name']}: a {PET_GRADES[pet['grade'] - 1][0]} {pet['align']} {sp}. "
                                  f"It needs {self._pet_food_text(pet)} every {PET_FEED_EVERY} days and {PET_CUB_DAYS} fed days to grow up.", kind="adopt")

    def sellpet(self, ref):
        p = self.p
        loc = self._handler_here()
        if not loc:
            return self._fail("There is no beast handler here.")
        x = self._find_pet(ref)
        if not x:
            return self._fail("Sell which companion? (sellpet <#>)")
        if x.get("post"):
            return self._fail(f"{x['name']} is on guard at your house.")
        if x.get("stained"):
            return self._fail("The handler looks at the beast, then at you, and shakes his head: he will not take a creature that has tasted people.")
        price = rules.pet_sale_price(x)
        p["pets"].remove(x)
        p["money"] += price
        return self._finish(True, f"The handler looks {x['name']} over, runs a hand along its flank and counts out {rules.money_str(price)}.", kind="sellpet")

    def instruct(self, ref, art_id):
        """Teach a bonded, high-grade pet one of your arts that carries an affliction; it uses that in place of its species' art."""
        p = self.p
        x = self._find_pet(ref)
        if not x:
            return self._fail("Teach which companion? (instruct <#> <art id>)")
        t = self._known_tech(art_id) if art_id else None
        if not t:
            return self._fail("You do not know that art.")
        if x["grade"] < PET_ART_GRADE or x.get("egg") or x.get("cub"):
            return self._fail(f"{x['name']} is not ready to learn an art (a grown pet of grade {PET_ART_GRADE} or better).")
        if x["bond"] < PET_TEACH_BOND:
            return self._fail(f"{x['name']} does not trust you enough yet (bond {x['bond']}/{PET_TEACH_BOND}).")
        fx = t.get("effects") or []
        if not fx:
            return self._fail(f"The {t['name']} has no affliction a beast could carry.")
        if t["tier"] > x["grade"] + 1:
            return self._fail(f"The {t['name']} is beyond what {x['name']} can grasp.")
        x["taught"] = {"id": t["id"], "name": t["name"], "status": fx[0]["status"]}
        p["mastery"]["Taming"] = p["mastery"].get("Taming", 0) + 20
        self._run_days(1)
        return self._finish(True, f"A day of patient drilling, and {x['name']} learns to unleash its own version of the {t['name']} ({fx[0]['status']}).", kind="instruct")

    def stay(self, ref):
        p = self.p
        x = self._find_pet(ref)
        if not x:
            return self._fail("Leave whom on guard? (stay <#>)")
        if p["loc"] != p.get("start_loc"):
            return self._fail("A beast can only be left on guard at your own house.")
        if x.get("post"):
            return self._fail(f"{x['name']} is already on guard.")
        x["post"] = "home"
        return self._finish(True, f"{x['name']} settles by your door. Burglars will think twice, as long as it is fed (feed it when you are home).", kind="stay")

    def call(self, ref):
        p = self.p
        x = self._find_pet(ref)
        if not x or not x.get("post"):
            return self._fail("Call whom? (call <#>; only pets on guard at home)")
        if p["loc"] != p.get("start_loc"):
            return self._fail(f"{x['name']} is back at your house.")
        if len([y for y in p["pets"] if not y.get("post")]) >= self._pet_slots():
            return self._fail(f"You cannot lead another beast (you can lead {self._pet_slots()}).")
        x.pop("post")
        return self._finish(True, f"{x['name']} falls in at your heel.", kind="call")

    def tame_info(self):
        return self._fail("Name the beast: 'tame <beast> [food id]' (harder when it is unhurt, and a failure starts a fight), or in a fight beat it to half health and use 'tame'.")

    def tame_wild(self, name, item=None):
        """Try to win over a beast that is not yet beaten down; a failure starts the fight."""
        p = self.p
        if self.s["combat"]:
            return self._fail("You are in a fight: use 'tame' as a fight action.")
        n = self._find_npc(name) if name else None
        if not n or n["type"] != "beast":
            return self._fail("There is no such beast here.")
        err = self._tame_check(n, wild=True)
        if err:
            return self._fail(err)
        if item and item not in p["inventory"]:
            return self._fail("You are not carrying that.")
        lines = []
        P, E = self._cb_player(), self._cb_npc(n)
        if self._tame_try(n, P, E, item, lines, penalty=PET_WILD_PENALTY):
            return self._finish(True, " ".join(lines), kind="tame")
        lines.append(self._start_combat(n["id"]))
        return self._finish(True, " ".join(lines), kind="tame_failed")

    # ------------------------------------------------------------------ taming (a fight action)
    def _tame_check(self, n, wild=False):
        p = self.p
        if n["type"] != "beast":
            return "Only wild beasts can be tamed."
        if n.get("king"):
            return "The lord of the wild will not be leashed by the likes of you."
        if n["realm"] > p["realm"]:
            return "It stands too far above you to bend to your will."
        pets = p.setdefault("pets", [])
        if len([x for x in pets if not x.get("post")]) >= self._pet_slots() or len(pets) >= self._pet_slots() + PET_HOME_EXTRA:
            return f"You cannot lead another beast (you can lead {self._pet_slots()}). Release one or leave it on guard at home."
        if not wild and n["hp"] > PET_TAME_HP * rules.derived(n, armor=n["gear"]["armor"])["max_hp"]:
            return "It still has too much fight in it. Beat it down to half its health first."
        return ""

    def _tame_try(self, n, P, E, item, lines, penalty=1.0):
        """One attempt, using up the round. Returns True when the beast is yours."""
        p = self.p
        pet = self._pet_from(n)
        fed = False
        if item and item in p["inventory"]:
            it = self.item(item)
            fed = self._pet_food_ok(pet, it)
            self._remove_item(item)
            lines.append(f"You toss {self.iname(it)} to the {n['name']}" + (" and it sniffs, interested." if fed else "; it ignores it."))
        frac = min(1.0, max(0.0, n["hp"]) / max(1, E["d"]["max_hp"]))
        bonus = TAMER_TAME_BONUS * self._tamer_frac() + (BEASTKIN_TAME_BONUS if rules.species_of(p) == "beastkin" else 0.0)
        ch = min(0.95, rules.tame_chance(P["d"]["will"], P["d"]["spirit"], E["d"]["will"], frac, p["destiny"], fed) + bonus) * penalty
        r = self.rng.random()
        self.rolls.append(f"Tame: Will×0.6+Spirit×0.4 {P['d']['will'] * 0.6 + P['d']['spirit'] * 0.4:.1f} vs its Will {E['d']['will']:.1f}, "
                          f"its health {frac * 100:.0f}%{', proper food' if fed else ''}, luck → {ch * 100:.0f}%; rolled {r * 100:.0f} → {'TAMED' if r < ch else 'it resists'}")
        if r >= ch:
            lines.append(f"You press your will on the {n['name']}, but it snarls and fights the bond.")
            return False
        pet["bond"] = 3 if fed else 0
        p["pets"].append(pet)
        p["mastery"]["Taming"] = p["mastery"].get("Taming", 0) + 50
        self._deed("virtue" if pet["align"] == "sacred" else "sin", 0.3)
        n["is_alive"], n["tamed"] = False, True
        loc = self.w["locations"].get(n["location"])
        if loc and n["id"] in loc["residents"]:
            loc["residents"].remove(n["id"])
        lines.append(f"The {n['name']} goes still, then lowers its head. It is yours: a {PET_GRADES[pet['grade'] - 1][0]} {pet['align']} {pet['species']}. "
                     f"It needs {self._pet_food_text(pet)} every {PET_FEED_EVERY} days.")
        return True

    # ------------------------------------------------------------------ in a fight
    def _fighter(self, pt):
        """Grown, on its feet, travelling with you and not set to scout or carry."""
        return not (pt["downed"] or pt.get("post") or pt.get("cub") or pt.get("egg")) and pt.get("role", "fighter") == "fighter"

    def _pet_target(self, c, n):
        """Now and then an enemy's blow goes for a companion instead of you (private dice)."""
        live = [x for x in self.p.get("pets", []) if self._fighter(x)]
        if not live:
            return None
        rr = random.Random(f"{self.s['seed']}:pt:{self.day}:{n['id']}:{c['round']}:{self.p['hp']}:{n['hp']}:{len(self.rolls)}")
        if rr.random() >= PET_TARGET_P:
            return None
        return rr.choice(live)

    def _pet_fall(self, pt, n, crit):
        """A companion at zero health is down and must rest; only a crushing critical from a far stronger enemy kills it."""
        pt["hp"] = 0
        if crit and n["realm"] >= pt["base"]["realm"] + 2:
            self.p["pets"].remove(pt)
            return f"The blow is too much: {pt['name']} dies."
        pt["downed"] = True
        return f"{pt['name']} goes down and cannot fight on."

    def _pets_strike(self, c, n, E, e_act, hp_mult, lines):
        """Each fighting companion takes its turn; grade-3 and better pets use their species' art every few rounds. Returns True when the enemy has fallen."""
        rng = self.rng
        cds = c.setdefault("pet_cd", {})
        for pt in self.p.get("pets", []):
            if not self._fighter(pt) or n["hp"] <= 0:
                continue
            PD = self._cb_pet(pt)
            pt["hp"] = min(pt["hp"], PD["d"]["max_hp"])
            art = PET_ARTS.get(pt["species"]) if pt["grade"] >= PET_ART_GRADE else None
            if art and pt.get("taught"):
                art = (pt["taught"]["name"], pt["taught"]["status"])
            cds[pt["id"]] = cds.get(pt["id"], 0) - 1
            use_art = bool(art) and cds[pt["id"]] <= 0
            kind = "technique" if (not use_art and PD.get("elem") and rng.random() < 0.35) else "attack"
            if use_art:
                PD["gmul"] = PET_ART_MULT
                cds[pt["id"]] = PET_ART_EVERY
            dmg, crit, info = self._hit(PD, E, kind, defending=(e_act == "defend"))
            dealt = max(1, int(dmg / hp_mult)) if hp_mult > 1 else dmg
            dealt = max(1, int(dealt * self._field_focus(c)))
            n["hp"] -= dealt
            self.rolls.append(self._fmt_hit(pt["name"], info, dmg, crit) + (f" (band synergy: ÷{hp_mult:.2f} → {dealt})" if hp_mult > 1 else ""))
            if use_art:
                lines.append(f"Your {pt['name']} unleashes {art[0]} on {n['name']} for {dealt}{' (CRIT)' if crit else ''}.")
                if n["hp"] > 0:
                    tier = min(8, pt["grade"])
                    txt = self._fx_apply(c["fx_e"], art[1], tier, 0.5 + 0.05 * (pt["grade"] - PET_ART_GRADE), dealt, rules.tech_power(tier - 1),
                                         E["d"][STATUS_LIB[art[1]]["res"]], n["name"], art[0])
                    if txt:
                        lines.append(txt)
            else:
                lines.append(f"Your {pt['name']} {'unleashes its ' + PD['elem'].lower() + ' on' if kind == 'technique' else 'tears into'} {n['name']} for {dealt}{' (CRIT)' if crit else ''}.")
            c.setdefault("pets_in", [])
            if pt["id"] not in c["pets_in"]:
                c["pets_in"].append(pt["id"])
        return n["hp"] <= 0

    def _pets_reward(self, c):
        for pt in self.p.get("pets", []):
            if pt["id"] in c.get("pets_in", []):
                pt["xp"] += 3
                pt["bond"] = min(100, pt["bond"] + 1)
                self.p["mastery"]["Taming"] = self.p["mastery"].get("Taming", 0) + 8
                while pt["level"] < PET_LEVEL_CAP and pt["xp"] >= rules.pet_level_xp(pt["level"]):
                    pt["xp"] -= rules.pet_level_xp(pt["level"])
                    pt["level"] += 1
                    self._note(f"↑ {pt['name']} grows stronger (level {pt['level']}).")
                    if pt["level"] in PET_EVO_LEVELS:
                        pt["evo"] = pt.get("evo", 0) + 1
                        self._note(f"✦ {pt['name']} changes: its coat, its eyes, its bearing. It has evolved (stage {pt['evo']}).")

    def _beast_meat(self, n):
        """Fresh meat from a kill, by private dice so seeded drops stay as they were. Dearer beasts give richer meat."""
        rr = self._prng("meat", n["id"])
        if rr.random() >= 0.65:
            return None
        return gen.gen_material(self.w, rr, n.get("species", n["role"]), "meat", min(8, n["realm"] + 1), rarity="common")

    # ------------------------------------------------------------------ every day
    def _pet_tick(self):
        p = self.p
        if self.dead or not p.get("pets"):
            return
        for pt in list(p["pets"]):
            if pt.get("egg"):
                pt["fed"] = self.day
                if self.day >= pt["hatch"]:
                    pt.update(egg=False, cub=True, growth=0, bond=1)
                    pt["name"] = pt["name"].removesuffix(" Egg") + " Cub"
                    pt["hp"] = self._cb_pet(pt)["d"]["max_hp"]
                    self._note(f"✦ The egg hatches: {pt['name']} blinks up at you.")
                continue
            d = rules.pet_hunger(pt, self.day)
            if d == PET_FEED_EVERY + 1:
                self._note(f"Your {pt['name']} is hungry.")
            elif d == PET_STARVE_AT:
                self._note(f"⚠ Your {pt['name']} is starving and growing weak.")
            if d >= PET_LEAVE_AT:
                p["pets"].remove(pt)
                self._note(f"✖ Your {pt['name']}, left to starve, turns and vanishes into the wild.")
                continue
            if pt.get("cub") and d <= PET_FEED_EVERY:
                pt["growth"] = pt.get("growth", 0) + 1
                if pt["growth"] >= PET_CUB_DAYS:
                    pt["cub"] = False
                    pt["name"] = pt["name"].removesuffix(" Cub")
                    self._note(f"✦ Your {pt['name']} is fully grown.")
            C = self._cb_pet(pt)
            if pt["hp"] < C["d"]["max_hp"] and d < PET_STARVE_AT:
                pt["hp"] = min(C["d"]["max_hp"], pt["hp"] + max(1, int(C["d"]["max_hp"] * PET_HEAL_DAILY)))
            if pt["downed"] and pt["hp"] >= 0.3 * C["d"]["max_hp"]:
                pt["downed"] = False
            if pt["craves"] and not pt.get("cub") and d >= PET_CRAVE_AFTER:
                self._pet_hunt(pt, d)

    def _pet_hunt(self, pt, d):
        """A hungry demonic beast with a taste for people may take one from the village you are in. Off-screen, and never the first thing it tries."""
        p = self.p
        if p.get("journey") or self.s["combat"]:
            return
        prey = [x for x in self._people() if not x["is_hostile"] and not x.get("notable") and x["realm"] <= pt["base"]["realm"]]
        if not prey:
            if not pt.get("craving_noted"):
                pt["craving_noted"] = True
                self._note(f"Your {pt['name']} paces and watches the road, restless.")
            return
        rr = self._prng("crave", self.day, pt["id"])
        if rr.random() >= PET_CRAVE_DAILY:
            return
        victim = rr.choice(prey)
        victim["is_alive"] = False
        victim["hp"] = 0
        victim["cause"] = "taken by a beast"
        loc = self.loc()
        if victim["id"] in loc["residents"]:
            loc["residents"].remove(victim["id"])
        pt["fed"] = self.day
        pt["stained"] += 1
        pt["bond"] = min(100, pt["bond"] + 1)
        p["pet_crimes"] = p.get("pet_crimes", 0) + 1
        self._deed("sin", 4.0)
        self._add_heat(30)
        for x in self._people():
            x["affinity"] = x.get("affinity", 0) - 15
        self._note(f"⚠ {victim['name']} of {loc['name']} is found gone in the night. The signs point to your {pt['name']}, and the villagers look at you.")
