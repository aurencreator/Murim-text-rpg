"""Engine core: state, saving, time, lifespan, karma events, death."""
import json
import math
import os
import random
import shutil
import tempfile
from pathlib import Path

from .data import *
from . import rules, gen, events
from .narrator import MockNarrator

SAVE_VERSION = 2


class Core:
    def __init__(self, state, path=None, narrator=None):
        self.s = state
        self.path = Path(path) if path else None
        self.narr = narrator or MockNarrator()
        self.rng = random.Random()
        r = state.get("rng")
        if r:
            self.rng.setstate((r[0], tuple(r[1]), r[2]))
        self.notes = []
        self.rolls = []

    # ------------------------------------------------------------ accessors
    @property
    def p(self): return self.s["player"]
    @property
    def w(self): return self.s["world"]
    @property
    def day(self): return self.s["day"]
    @property
    def dead(self): return self.s["dead"]
    def loc(self): return self.w["locations"][self.p["loc"]]
    def npc(self, nid): return self.w["npcs"].get(nid)
    def item(self, iid): return self.w["items"][iid]
    def age_days(self): return self.day - self.p["birth_day"]
    def age_years(self): return int(self.age_days() // 365)
    def injured(self): return self.day < self.p["injured_until"]
    def _note(self, msg): self.notes.append(msg)

    def sb(self):
        p = self.p
        return {"stats": p["stats"], "realm": p["realm"], "layer": p["layer"], "inner_qi": p["inner_qi"]}

    def weight(self):
        return sum(self.item(i)["weight"] * n for i, n in self.p["inventory"].items())

    def _armor_cls(self):
        a = self.p["equipped"].get("armor")
        it = self.item(a) if a else None
        return ARMOR_CLASSES.get(it.get("armor_class")) if it else None

    def _armor_trait(self, key):
        """A trait of the worn armour, weakened as it wears out. 0 when nothing (or plain armour) is worn."""
        a = self.p["equipped"].get("armor")
        it = self.item(a) if a else None
        if not it:
            return 0.0
        v = (ARMOR_CLASSES.get(it.get("armor_class")) or {}).get(key, 0.0) + (it.get("affix") or {}).get(key, 0.0)
        return v * self._condition(it)

    def _offhand_weapon(self):
        o = self.p["equipped"].get("offhand")
        it = self.item(o) if o else None
        return it if it and it["kind"] == "weapon" else None

    def _my_gear_text(self):
        eq = self.p["equipped"]
        w = self.item(eq["weapon"])["name"] if eq.get("weapon") else "Fists"
        o = self.item(eq["offhand"])["name"] if eq.get("offhand") else None
        ar = self.item(eq["armor"])["name"] if eq.get("armor") else "no armour"
        return f"{w}{' + ' + o if o else ''}/{ar}"

    def _wield_load(self):
        """Weight of what is in your hands: the main weapon, plus the off-hand (a weapon counts heavier until you have mastered dual wielding)."""
        eq = self.p["equipped"]
        load = self.item(eq["weapon"])["weight"] if eq.get("weapon") else 0.0
        o = eq.get("offhand")
        if o:
            it = self.item(o)
            mult = 1.0
            if it["kind"] == "weapon":
                mult = OFFHAND_WEIGHT_MULT - (OFFHAND_WEIGHT_MULT - 1.0) * rules.mastery_frac(self.p["mastery"].get("Dual", 0))
            load += it["weight"] * mult
        return load

    def _weapon_extras(self, slot="weapon"):
        """What the wielded weapon adds to a fight: pierce, crit, a status on plain blows, ignoring guards. Weaker as it wears."""
        w = self.p["equipped"].get(slot)
        it = self.item(w) if w else None
        wt = WEAPON_TRAITS.get(it.get("base")) if it else None
        if not wt:
            return dict(w_pierce=0.0, w_crit=0.0, w_fx=None, w_tier=1, w_name="", ignore_guard=False)
        cond = self._condition(it)
        ax = it.get("affix") or {}
        el = ax.get("element")
        state = self._elem_state(it)
        fxs = [f for f in (wt.get("fx"), ax.get("fx") if (not el or state == "awake") else None) if f]       # a sleeping blade's element adds no status
        fx = max(((f[0], f[1] * cond) for f in fxs), key=lambda f: f[1]) if fxs else None      # the stronger of the weapon's own and its rarity's
        return dict(w_elem=el if state == "awake" else None, w_reject=ELEM_WEAPON_REJECT if state == "rejects" else 1.0, w_pierce=(wt.get("pierce", 0.0) + ax.get("pierce", 0.0)) * cond, w_crit=(wt.get("crit", 0.0) + ax.get("crit", 0.0)) * cond, w_fx=fx,
                    w_tier=it["tier"], w_name=it["name"], ignore_guard=bool(wt.get("ignore_guard")))

    def _elem_state(self, it):
        """A blade with an element: 'awake' if you hold that element (or both parents of a compound), 'rejects' if yours is its opposite, else 'asleep'."""
        el = (it.get("affix") or {}).get("element")
        if not el:
            return None
        aff = self.p["affinity"]
        if rules.is_affine(aff, el):
            return "awake"
        return "rejects" if OPPOSED.get(el) in aff else "asleep"

    def _dagger_in_hand(self):
        """A dagger in the main hand or the off-hand: concealable, quiet, made for the back."""
        eq = self.p["equipped"]
        return any(eq.get(s) and self.item(eq[s])["kind"] == "weapon" and self.item(eq[s])["category"] == "Dagger" for s in ("weapon", "offhand"))

    def _stealth_factor(self):
        c = self._armor_cls()
        return (1 - (c.get("stealth_pen", 0.0) if c else 0.0)) * (DAGGER_STEALTH if self._dagger_in_hand() else 1.0)

    def armor_bonus(self):
        eq = self.p["equipped"]
        tot = 0.0
        for slot in ("armor", "offhand"):
            a = eq.get(slot)
            it = self.item(a) if a else None
            if it and it["kind"] == "armor":                                 # body armour, and a shield's own poise
                tot += it["poise_bonus"] * self._condition(it)
        return tot

    def _shield(self):
        o = self.p["equipped"].get("offhand")
        it = self.item(o) if o else None
        return it if it and it["kind"] == "armor" else None

    def _guard(self):
        """The best guard in your hands: (value, item id, mastery key). A weapon guards by its kind, a shield by its class; worn gear guards less."""
        best = (0.0, None, None)
        eq = self.p["equipped"]
        for slot in ("weapon", "offhand"):
            iid = eq.get(slot)
            it = self.item(iid) if iid else None
            if not it:
                continue
            g = rules.guard_of(it) * self._condition(it)
            if g > best[0]:
                best = (g, iid, "Shield" if it["kind"] == "armor" else it["category"])
        return best

    def pd(self):
        """Player's derived numbers, including the temporary weight penalty and aging."""
        p = self.p
        aging = rules.aging_factor(self.age_days(), p["lifespan_days"], p["realm"])
        base = rules.derived(self.sb(), aging=aging, armor=self.armor_bonus(), injured=self.injured())
        pen = rules.carry_penalty(self.weight(), base["carry"])
        d = rules.derived(self.sb(), haste_penalty=pen, aging=aging, armor=self.armor_bonus(), injured=self.injured())
        d["weight_speed_penalty"] = pen
        cls = self._armor_cls()
        if cls and cls.get("haste_pen"):
            d["haste"] *= 1 - cls["haste_pen"]
        sh = self._shield()
        if sh:
            d["haste"] *= 1 - SHIELD_CLASSES.get(sh.get("armor_class"), {}).get("haste_pen", 0.0)
        d["wield_ratio"], d["wield_over"] = rules.wield_over(self._wield_load(), d["might"])
        if d["wield_over"]:
            d["haste"] *= 1 - WIELD_HASTE_LOSS * d["wield_over"]
        d["aging"] = aging
        return d

    def clamp_vitals(self):
        d = self.pd()
        self.p["hp"] = max(0, min(self.p["hp"], d["max_hp"]))
        self.p["qi"] = max(0, min(self.p["qi"], d["max_qi"]))

    def _species_shift(self, npc):
        """Light prejudice and kinship: an affinity shift, never a lockout. People of your own non-human kind warm to you; some lands do not."""
        mine = rules.species_of(self.p)
        if mine == "human" or npc.get("type") == "beast":
            return 0
        S = SPECIES[mine]
        if rules.species_of(npc) == mine:
            return S["kin"]
        return S["social"].get(npc["allegiance"], 0)

    def attitude(self, npc):
        """Combined attitude toward the player: personal + sect + faction, -100..100."""
        p = self.p
        sect = p["sect_aff"].get(npc.get("sect") or "", 0)
        fac = p["fac_aff"].get(npc["allegiance"], 0)
        score = npc["affinity"] + 0.5 * sect + 0.25 * fac
        score -= self._heat_pen(npc)                        # known as a thief here
        score += self._species_shift(npc)
        if npc["has_blacklisted_player"]:
            score = min(score, -80)
        return max(-100, min(100, score))

    # ------------------------------------------------------------ results / persistence
    def _finish(self, ok, text, **brief):
        if not self.dead and self.s.get("player"):
            self._sweep()
        notes, self.notes = self.notes, []
        if len(notes) > 4:                                    # keep important lines, summarise the rest
            key = ("⚠", "☠", "✦", "✔", "✖", "↑", "BREAKTHROUGH", "MAJOR")
            keep = ([x for x in notes if any(k in x for k in key)] + [x for x in notes if not any(k in x for k in key)])[:4]
            notes = [x for x in notes if x in keep] + [f"(+{len(notes) - 4} more minor events)"]
        offer = self._forge_note() if (not self.dead and self.s.get("player")) else ""
        extra = "\n".join(notes + ([offer] if offer else []))
        rolls, self.rolls = self.rolls, []
        if rolls:
            self.s["last_rolls"] = rolls                       # always remembered, shown only on request
        show = bool(self.s.get("show_rolls")) and rolls
        full = text + (("\n" + extra) if extra else "") + ("\n" + "\n".join("🎲 " + r for r in rolls) if show else "")
        if show:
            brief["rolls"] = rolls
        self.s["log"] = (self.s["log"] + [full])[-40:]
        if not self.dead:
            self.save()
        brief.setdefault("where", self.loc()["name"] if not self.dead else None)
        return {"ok": ok, "text": full, "brief": brief, "day": self.day, "died": self.dead}

    def _fail(self, text):
        return self._finish(False, text)

    def last_rolls(self):
        rolls = self.s.get("last_rolls") or []
        return self._finish(True, "\n".join("🎲 " + r for r in rolls) if rolls else "No dice have been rolled yet.", kind="rolls")

    def set_show_rolls(self, on):
        self.s["show_rolls"] = bool(on)
        return self._finish(True, f"Dice details will be {'shown after every action' if on else 'hidden (ask with the rolls command to see the last ones)'}.", kind="settings")

    def to_dict(self):
        st = self.rng.getstate()
        self.s["rng"] = [st[0], list(st[1]), st[2]]
        return self.s

    def save(self):
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(self.to_dict())
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            f.write(data)
        if self.path.exists():                            # keep the previous save as a backup
            try:
                shutil.copy2(self.path, self.path.with_suffix(".bak"))
            except OSError:
                pass
        os.replace(tmp, self.path)

    # ------------------------------------------------------------ death
    def _deed(self, kind, amount):
        """Hidden record of what this life did; it shapes the next life's constitution odds."""
        d = self.p.setdefault("deeds", {"virtue": 0.0, "sin": 0.0})
        d[kind] = d.get(kind, 0.0) + amount

    def _tally_legacy(self):
        if not self.path:
            return
        lp = Path(self.path).parent / "legacy.json"
        try:
            old = json.loads(lp.read_text()) if lp.exists() else {}
        except Exception:
            old = {}
        d = self.p.get("deeds", {})
        out = {"lives": int(old.get("lives", 0)) + 1}
        for k, per in (("virtue", 5.0), ("sin", 4.0)):
            life = min(100.0, d.get(k, 0.0) * per)
            out[k] = round(max(0.0, min(100.0, 0.6 * float(old.get(k, 0)) + 0.4 * life)), 2)
        lp.write_text(json.dumps(out))

    def _die(self, cause):
        if self.dead:
            return
        p = self.p
        p["hp"] = 0
        self.s["dead"] = True
        self.s["combat"] = None
        rec = {"name": p["name"], "age": self.age_years(), "realm": REALMS[p["realm"]], "layer": LAYERS[p["layer"]],
               "constitution": CONSTITUTIONS[p["con"]]["name"], "cause": cause, "day": self.day,
               "kills": p["kills"], "seed": self.s["seed"]}
        self.s["epitaph"] = rec
        if self.path:
            hall = self.path.parent / "hall_of_the_fallen.json"
            try:
                recs = json.loads(hall.read_text()) if hall.exists() else []
            except Exception:
                recs = []
            recs.append(rec)
            hall.write_text(json.dumps(recs, indent=1))
            self._tally_legacy()
            for f in (self.path, self.path.with_suffix(".bak")):
                if f.exists():
                    f.unlink()                             # true permadeath: the save and its backup are wiped
        self._note(f"☠ {p['name']} has died ({cause}) at age {rec['age']}, {rec['realm']} {rec['layer']}. "
                   f"The Hall of the Fallen remembers.")

    # ------------------------------------------------------------ time
    def _run_days(self, n, per_day=None):
        """Advance up to n days. Stops early on death or when a fight begins. Returns days passed."""
        passed = 0
        for _ in range(int(n)):
            if self.dead or self.s["combat"]:
                break
            self.s["day"] += 1
            passed += 1
            self._daily_upkeep()
            if self.dead:
                break
            if per_day:
                per_day()
                if self.dead:
                    break
            d = self.day
            if d % 365 == 0:
                self._yearly_tick()
            if d % MAJOR_EVENT_DAYS == 0:
                self._karma_event(major=True)
            elif d % MINOR_EVENT_DAYS == 0:
                self._karma_event(major=False)
            self._expire_quests()
            self._visitor_tick()
            self._hunt_tick()
            self._theft_tick()
            self._pet_tick()
            self._pursuit_tick()
        return passed

    def _daily_upkeep(self):
        p = self.p
        if self.age_days() >= p["lifespan_days"]:
            self._die("old age")
            return
        d = self.pd()
        hard = p.get("hard_today", False)
        p["hard_today"] = False
        if p["deviation"] > 0 and not hard:
            p["deviation"] = max(0.0, p["deviation"] - 0.08)
        if p["deviation"] > 50:                            # deviation eats the lifespan
            p["lifespan_days"] -= (p["deviation"] - 50) * 0.05
        self._deviation_check()
        if self.dead:
            return
        p["hp"] = min(d["max_hp"], p["hp"] + max(1, int(d["max_hp"] * 0.04)))
        p["qi"] = min(d["max_qi"], p["qi"] + max(1, int(d["max_qi"] * 0.10)))
        if p.get("fx"):
            self._fx_day()
        left_y = (p["lifespan_days"] - self.age_days()) / 365
        for th, msg in ((20, "You notice the first grey in your hair."), (10, "Your joints ache in the cold; recovery is slower than it was."),
                        (5, "Old injuries whisper. You feel the shape of your remaining years."),
                        (2, "A deep tiredness has settled into you. Time is running short."),
                        (1, "You wake knowing, without knowing how, that this may be your last year.")):
            if left_y <= th and th not in p["hints"]:
                p["hints"].append(th)
                self._note(msg)
        if self.day % 30 == 0:
            self._sect_stipend()
            p["bounty"] = int(p["bounty"] * 0.97)
            for k, v in list(p["sect_aff"].items()):
                p["sect_aff"][k] = v + (1 if v < 0 else -0.5 if v > 0 else 0)
            for l in self.w["locations"].values():
                pass

    def _deviation_check(self):
        p = self.p
        dev = p["deviation"]
        if dev >= 100:
            self._die("Qi deviation: your meridians ruptured")
            return
        warned = p["warned"]
        if dev < 50:
            warned.clear()
        for th, msg in ((95, "⚠ Your meridians are screaming. One more push and they WILL rupture."),
                        (80, "⚠ Qi surges wildly under your skin; you taste blood."),
                        (60, "⚠ Your qi stirs uneasily. Deviation is climbing.")):
            if dev >= th and th not in warned:
                warned.append(th)
                self._note(msg)
                break

    def add_deviation(self, amount):
        self.p["deviation"] = min(100.0, self.p["deviation"] + amount)
        self._deviation_check()

    # ------------------------------------------------------------ world ticks
    def _yearly_tick(self):
        w = self.w
        news = w.setdefault("news", [])
        for sid, sect in list(w["sects"].items()):
            leader = w["npcs"].get(sect["leader"])
            old_age = leader and leader["is_alive"] and (self.day - leader["birth_day"]) >= leader["lifespan_days"]
            if leader is None or not leader["is_alive"] or old_age:
                if leader and leader["is_alive"]:
                    leader["is_alive"] = False
                    news.append(f"Day {self.day}: {leader['name']}, leader of the {sect['name']}, has died of old age.")
                self._succession(sect, cause="age")
            elif self.rng.random() < 0.2 and leader["realm"] < 7:
                leader["layer"] += 1
                if leader["layer"] > 3:
                    leader["layer"], leader["realm"] = 0, leader["realm"] + 1
                    sect["strength"] = max(sect["strength"], leader["realm"])
                    news.append(f"Day {self.day}: {leader['name']} of the {sect['name']} has broken into the {REALMS[leader['realm']]} realm.")
            if self.rng.random() < 0.08:
                other = self.rng.choice([o for o in w["sects"] if o != sid])
                new = self.rng.choice(["ally", "neutral", "rival", "war"])
                if sect["relations"].get(other) != new:
                    sect["relations"][other] = w["sects"][other]["relations"][sid] = new
                    news.append(f"Day {self.day}: the {sect['name']} and the {w['sects'][other]['name']} are now at '{new}'.")
                    if self.p["sect"] in (sid, other):
                        who = w["sects"][other]["name"] if self.p["sect"] == sid else sect["name"]
                        self._note(f"📜 Word reaches your sect: it is now at '{new}' with the {who}." + (" Expect raiders and skirmish missions." if new == "war" else ""))
        for nid in [n for n, v in w["npcs"].items() if v.get("temp") and not v["is_alive"]]:
            del w["npcs"][nid]
        w["news"] = news[-25:]

    def _succession(self, sect, cause):
        hq = self.w["locations"][sect["hq"]]
        realm = max(3, sect["strength"] - 1)
        sect["strength"] = realm
        al = sect["allegiance"]
        nid = gen.gen_npc(self.w, self.rng, "elder", hq["id"], al, sect=sect["id"], realm=realm, layer=self.rng.randint(0, 3),
                          notable=True, now_day=self.day, title="Sect Leader", building="sect_headquarters")
        sect["leader"] = nid
        hq["residents"].append(nid)
        self.w["notables"].append(nid)
        self.w.setdefault("news", []).append(f"Day {self.day}: {self.w['npcs'][nid]['name']} takes the seat of the {sect['name']} ({cause}).")

    # ------------------------------------------------------------ karma events
    def _karma_event(self, major):
        p = self.p
        sev = events.roll_severity(self.rng, major, p["destiny"])
        band, allowed = events.band_of(sev)
        if abs(sev) >= 3 or major:
            self.rolls.append(f"Karma ({'major, every 50 days' if major else 'minor, every 10 days'}): severity roll {sev:+d} on a -10..+10 scale → {band}")
        eid = None
        if allowed:
            eid = self.narr.pick_effect({"band": band, "severity": sev, "realm": REALMS[p["realm"]], "where": self.loc()["name"]},
                                        allowed, self.rng) or self.rng.choice(allowed)
            if eid not in allowed:
                eid = self.rng.choice(allowed)
        facts = self._effect(eid, sev) if eid else []
        self.s.setdefault("event_log", []).append({"day": self.day, "major": major, "sev": sev, "band": band, "effect": eid})
        self.s["event_log"] = self.s["event_log"][-30:]
        if facts or abs(sev) >= 3 or major:                    # nothing the character gains or loses ever happens off-screen
            tag = "MAJOR" if major else "event"
            self._note(f"[Day {self.day} · {tag} · {band}] " + self.narr.event(band, sev, facts, self.rng))

    def _effect(self, eid, sev):
        """Apply one whitelisted effect. All magnitudes are computed here, never by the narrator."""
        p, rng = self.p, self.rng
        d = self.pd()
        sc = 1.6 ** p["realm"]
        mag = max(1, abs(sev))
        f = []
        tier = min(8, p["realm"] + 1)
        if eid == "tribulation":
            self.add_deviation(35)
            p["injured_until"] = self.day + 60
            y = rng.randint(1, 3)
            p["lifespan_days"] -= 365 * y
            p["hp"] = max(1, int(self.pd()["max_hp"] * 0.25))
            f += ["qi deviation +35%", "injured 60 days", f"lifespan shortened by {y} year(s)"]
        elif eid == "bounty_hunter":
            self._spawn_fight("assassin", p["realm"] + (1 if sev <= -8 else 0), "a hired killer", ambush=True)
            f.append("a bounty hunter attacks")
        elif eid == "big_loss":
            loss = int(p["money"] * 0.4); p["money"] -= loss; f.append(f"lost {rules.money_str(loss)} to a swindle or a robbery")
        elif eid == "injury":
            p["injured_until"] = self.day + rng.randint(20, 40); f.append("injured for weeks (max HP -30%)")
        elif eid == "deviation_spike":
            self.add_deviation(12); f.append("qi deviation +12%")
        elif eid == "ambush_bandits":
            self._spawn_fight("bandit", p["realm"], "bandits", ambush=True)
            f.append("bandits ambush you")
        elif eid == "lose_silver":
            loss = int(p["money"] * rng.uniform(0.1, 0.25)); p["money"] -= loss; f.append(f"lost {rules.money_str(loss)} to a cutpurse or a bad bargain")
        elif eid == "deviation_small":
            self.add_deviation(5); f.append("qi deviation +5%")
        elif eid == "lose_silver_small":
            loss = int(p["money"] * 0.05); p["money"] -= loss; f.append(f"lost {rules.money_str(loss)} through a hole in your purse")
        elif eid == "lose_hp_small":
            p["hp"] = max(1, p["hp"] - int(d["max_hp"] * 0.2)); f.append("lost some health")
        elif eid == "lose_item_random":
            held = [i for i in p["inventory"] if i not in p["equipped"].values()]
            if held:
                i = rng.choice(held); nm = self.iname(i); self._remove_item(i, 1); f.append(f"lost {nm} somewhere along the road")
        elif eid == "gain_silver":
            g = int(STASH_BASE * mag * rules.income_scale(p["realm"]) * rng.uniform(0.7, 1.3)); p["money"] += g; f.append(f"found {rules.money_str(g)} lying in the road")
        elif eid == "gain_herb":
            i = gen.gen_item(self.w, rng, tier, kind="herb"); self._give(i, 1); f.append(f"picked up {self.iname(i)} growing by the roadside (it is in your pack)")
        elif eid in ("stat_xp", "stat_xp_big"):
            st = rng.choice(STATS); amt = rules.stat_need(p["stats"][st]) * (0.35 if eid == "stat_xp" else 1.0)
            self._add_stat_xp(st, amt); f.append(f"{st} improved by chance")
        elif eid == "gain_medicine":
            i = gen.gen_item(self.w, rng, tier, kind="medicine"); self._give(i, 1); f.append(f"a grateful stranger pressed {self.iname(i)} into your hand (it is in your pack)")
        elif eid == "gain_qi":
            y = round(0.6 * sc * mag * 0.3, 2); p["inner_qi"] += y; f.append(f"inner qi +{y} years")
        elif eid == "deviation_cure":
            p["deviation"] = max(0.0, p["deviation"] - 12); f.append("qi deviation -12%")
        elif eid == "meter_big":
            p["meter"] = min(100.0, p["meter"] + 40); f.append("breakthrough meter +40%")
        elif eid == "gain_qi_big":
            y = round(3 * sc, 2); p["inner_qi"] += y; f.append(f"inner qi +{y} years")
        elif eid == "gain_rare_item":
            i = gen.gen_item(self.w, rng, tier, rarity="rare"); self._give(i, 1); f.append(f"came across {self.iname(i)} half-buried by a stream (it is in your pack)")
        elif eid == "lifespan_small":
            p["lifespan_days"] += 365 * 2; f.append("a vague sense of more time")
        elif eid == "miracle":
            y = round(8 * sc, 2); p["inner_qi"] += y; p["lifespan_days"] += 365 * 5; p["deviation"] = 0.0
            for st in STATS:
                self._add_stat_xp(st, rules.stat_need(p["stats"][st]) * 0.5)
            f += [f"inner qi +{y} years", "qi deviation cleared", "all stats advanced"]
        self.clamp_vitals()
        return f

    # ------------------------------------------------------------ small shared helpers
    def _give(self, iid, n=1, fresh=False):
        """Gear is one instance per piece (own wear); perishables stack by acquisition day (own age).
        fresh=True (shop purchases) clones the item so the shop's definition is never touched."""
        inv, it = self.p["inventory"], self.item(iid)
        gear, perish = it["kind"] in ("weapon", "armor"), bool(it.get("shelf"))
        tid = iid
        if gear:
            for k in range(n):
                tid = iid if (k == 0 and iid not in inv and not fresh) else self._clone(iid)
                inv[tid] = 1
        elif perish:
            tid = iid if (iid not in inv and not fresh) else self._clone(iid)
            self._stamp(tid)
            inv[tid] = inv.get(tid, 0) + n
        else:
            inv[iid] = inv.get(iid, 0) + n
        if it["rarity"] in ("rare", "legendary") or it["kind"] == "manual":
            self._queue_forge(tid)

    def _remove_item(self, iid, n=1):
        inv = self.p["inventory"]
        inv[iid] = inv.get(iid, 0) - n
        if inv[iid] <= 0:
            del inv[iid]
            if self.item(iid)["kind"] == "container":          # a lost vial frees its pills (they start dispersing again)
                for oid in inv:
                    o = self.item(oid)
                    if o.get("stored_in") == iid:
                        o["since"], o["stored_in"] = self.day, None
            for slot, v in list(self.p["equipped"].items()):
                if v == iid:
                    self.p["equipped"][slot] = None

    def stat_room(self, stat):
        p = self.p
        return rules.stat_room(p["stats"], p["realm"], p["layer"], stat)

    def _add_stat_xp(self, stat, amount, scale=False):
        """Stats only grow while the realm's pool (and the single-stat cap) has room; breakthroughs and deeper layers make room.
        scale=True is for daily effort (training, labour): it is worth less raw xp at higher realms and more right after a breakthrough."""
        p = self.p
        if scale:
            amount *= rules.xp_scale(p["realm"]) * (1.5 if self.day < p.get("surge_until", 0) else 1.0)
        if self.stat_room(stat) <= 0:
            return 0
        p["stat_xp"][stat] = p["stat_xp"].get(stat, 0.0) + amount
        gained = 0
        while p["stat_xp"][stat] >= rules.stat_need(p["stats"][stat]) and self.stat_room(stat) > 0:
            p["stat_xp"][stat] -= rules.stat_need(p["stats"][stat])
            p["stats"][stat] += 1
            gained += 1
        if self.stat_room(stat) <= 0:
            p["stat_xp"][stat] = 0.0
        if gained:
            self._note(f"↑ {stat.title()} rises to {p['stats'][stat]}.")
        return gained
