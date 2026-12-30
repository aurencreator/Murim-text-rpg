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
        D["d"]["max_hp"] = max(1, int(D["d"]["max_hp"] * m))
        D["d"]["melee_mult"] = m
        D["weapon_power"] *= m
        D["name"] = pet["name"]
        return D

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
            return self._finish(True, f"You have no companions. You can lead {rules.pet_slots(p['realm'])} at your realm; beat a wild beast down to half its health and use 'tame' in the fight.", kind="pets")
        rows = []
        for i, x in enumerate(pets, 1):
            d = rules.pet_hunger(x, self.day)
            rows.append([i, x["name"], PET_GRADES[x["grade"] - 1][0], x["align"], x["level"], x["bond"],
                         "down" if x["downed"] else f"{max(0, x['hp'])}/{self._cb_pet(x)['d']['max_hp']}", rules.pet_hunger_word(d) + (", on guard at home" if x.get("post") else "")])
        text = rules.table(["#", "Companion", "Grade", "Kind", "Lv", "Bond", "HP", "Hunger"], rows, right=(0, 4, 5, 6))
        return self._finish(True, f"{text}\nYou can lead {rules.pet_slots(p['realm'])} at your realm. feed <#> <item>, release <#>, stay <#> (guard the house), call <#>.", kind="pets")

    def feed(self, ref, item_id):
        p = self.p
        x = self._find_pet(ref)
        if not x:
            return self._fail("Feed whom? (feed <#> <item id>; see 'pets')")
        if x.get("post") and p["loc"] != p.get("start_loc"):
            return self._fail(f"{x['name']} is back at your house.")
        if not item_id or item_id not in p["inventory"]:
            return self._fail("You are not carrying that.")
        it = self.item(item_id)
        if not self._pet_food_ok(x, it):
            return self._fail(f"{x['name']} will not eat that. It needs {self._pet_food_text(x)}.")
        self._remove_item(item_id)
        extra = it["tier"] - self._pet_food_need(x)
        x["fed"] = self.day
        x["bond"] = min(100, x["bond"] + 2 + extra)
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
        if len([y for y in p["pets"] if not y.get("post")]) >= rules.pet_slots(p["realm"]):
            return self._fail(f"You cannot lead another beast (you can lead {rules.pet_slots(p['realm'])}).")
        x.pop("post")
        return self._finish(True, f"{x['name']} falls in at your heel.", kind="call")

    def tame_info(self):
        return self._fail("Taming happens in a fight: beat a wild beast down to half its health, then use 'tame' (or 'tame <item>' to offer it something proper to eat).")

    # ------------------------------------------------------------------ taming (a fight action)
    def _tame_check(self, n):
        p = self.p
        if n["type"] != "beast":
            return "Only wild beasts can be tamed."
        if n.get("king"):
            return "The lord of the wild will not be leashed by the likes of you."
        if n["realm"] > p["realm"]:
            return "It stands too far above you to bend to your will."
        pets = p.setdefault("pets", [])
        if len([x for x in pets if not x.get("post")]) >= rules.pet_slots(p["realm"]) or len(pets) >= rules.pet_slots(p["realm"]) + PET_HOME_EXTRA:
            return f"You cannot lead another beast (you can lead {rules.pet_slots(p['realm'])}). Release one or leave it on guard at home."
        if n["hp"] > PET_TAME_HP * rules.derived(n, armor=n["gear"]["armor"])["max_hp"]:
            return "It still has too much fight in it. Beat it down to half its health first."
        return ""

    def _tame_try(self, n, P, E, item, lines):
        """One attempt, using up the round. Returns True when the beast is yours."""
        p = self.p
        pet = self._pet_from(n)
        fed = False
        if item and item in p["inventory"]:
            it = self.item(item)
            fed = self._pet_food_ok(pet, it)
            self._remove_item(item)
            lines.append(f"You toss {self.iname(it)} to the {n['name']}" + (" and it sniffs, interested." if fed else "; it ignores it."))
        frac = max(0.0, n["hp"]) / max(1, E["d"]["max_hp"])
        ch = rules.tame_chance(P["d"]["will"], P["d"]["spirit"], E["d"]["will"], frac, p["destiny"], fed)
        r = self.rng.random()
        self.rolls.append(f"Tame: Will×0.6+Spirit×0.4 {P['d']['will'] * 0.6 + P['d']['spirit'] * 0.4:.1f} vs its Will {E['d']['will']:.1f}, "
                          f"its health {frac * 100:.0f}%{', proper food' if fed else ''}, luck → {ch * 100:.0f}%; rolled {r * 100:.0f} → {'TAMED' if r < ch else 'it resists'}")
        if r >= ch:
            lines.append(f"You press your will on the {n['name']}, but it snarls and fights the bond.")
            return False
        pet["bond"] = 3 if fed else 0
        p["pets"].append(pet)
        self._deed("virtue" if pet["align"] == "sacred" else "sin", 0.3)
        n["is_alive"], n["tamed"] = False, True
        loc = self.w["locations"].get(n["location"])
        if loc and n["id"] in loc["residents"]:
            loc["residents"].remove(n["id"])
        lines.append(f"The {n['name']} goes still, then lowers its head. It is yours: a {PET_GRADES[pet['grade'] - 1][0]} {pet['align']} {pet['species']}. "
                     f"It needs {self._pet_food_text(pet)} every {PET_FEED_EVERY} days.")
        return True

    # ------------------------------------------------------------------ in a fight
    def _pet_target(self, c, n):
        """Now and then an enemy's blow goes for a companion instead of you (private dice)."""
        live = [x for x in self.p.get("pets", []) if not x["downed"] and not x.get("post")]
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
        """Each companion still standing takes its turn. Returns True when the enemy has fallen."""
        rng = self.rng
        for pt in self.p.get("pets", []):
            if pt["downed"] or pt.get("post") or n["hp"] <= 0:
                continue
            PD = self._cb_pet(pt)
            pt["hp"] = min(pt["hp"], PD["d"]["max_hp"])
            kind = "technique" if (PD.get("elem") and rng.random() < 0.35) else "attack"
            dmg, crit, info = self._hit(PD, E, kind, defending=(e_act == "defend"))
            dealt = max(1, int(dmg / hp_mult)) if hp_mult > 1 else dmg
            n["hp"] -= dealt
            self.rolls.append(self._fmt_hit(pt["name"], info, dmg, crit) + (f" (band synergy: ÷{hp_mult:.2f} → {dealt})" if hp_mult > 1 else ""))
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
            d = rules.pet_hunger(pt, self.day)
            if d == PET_FEED_EVERY + 1:
                self._note(f"Your {pt['name']} is hungry.")
            elif d == PET_STARVE_AT:
                self._note(f"⚠ Your {pt['name']} is starving and growing weak.")
            if d >= PET_LEAVE_AT:
                p["pets"].remove(pt)
                self._note(f"✖ Your {pt['name']}, left to starve, turns and vanishes into the wild.")
                continue
            C = self._cb_pet(pt)
            if pt["hp"] < C["d"]["max_hp"] and d < PET_STARVE_AT:
                pt["hp"] = min(C["d"]["max_hp"], pt["hp"] + max(1, int(C["d"]["max_hp"] * PET_HEAL_DAILY)))
            if pt["downed"] and pt["hp"] >= 0.3 * C["d"]["max_hp"]:
                pt["downed"] = False
            if pt["craves"] and d >= PET_CRAVE_AFTER:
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
