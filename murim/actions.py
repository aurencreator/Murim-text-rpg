"""Player actions: status, movement, exploration, cultivation, breakthrough."""
import math
from .data import *
from . import rules, gen, events, library

INTENSITY = {"normal": (1.0, 0.0), "hard": (1.8, 0.35), "extreme": (3.0, 1.2)}   # (xp multiplier, deviation per day)


class ActionsMixin:
    # ------------------------------------------------------------ views
    def _status_text(self):
        p, d = self.p, self.pd()
        con = CONSTITUTIONS[p["con"]]
        nxt = f" (next {QI_THRESHOLD[p['realm']]}y)" if p["realm"] < len(REALMS) - 1 else ""
        prof = sorted(((k, rules.mastery_frac(v)) for k, v in p["mastery"].items() if v > 0), key=lambda kv: -kv[1])[:3]
        pool = f"{sum(p['stats'].values())}/{rules.pool_cap(p['realm'], p['layer']):.0f}"

        def stat(k):
            base, now = p["stats"][k], d[k]
            return f"{base}" + (f" ({now:.0f})" if abs(now - base) >= 0.5 else "")

        def gear(slot):
            iid = p["equipped"].get(slot)
            return self.iname(self.item(iid)) if iid else "none"

        elem = "can hold every element" if CONSTITUTIONS[p["con"]].get("cap_all") else f"can hold {rules.elem_cap(p)}"
        names = list(STATS)
        left, right = ["might", "fortitude", "poise"], ["haste", "spirit", "will"]
        rows = [f"{a.title():<10}{stat(a):<9}{b.title():<8}{stat(b)}" for a, b in zip(left, right)]
        head = [(p["name"].upper(), f"Age {self.age_years()} · Day {self.day}"), f"{SPECIES[rules.species_of(p)]['name']} · {con['name']}"]
        sections = [
            (None, [f"{'Realm':<10}{REALMS[p['realm']]} ({LAYERS[p['layer']]})", f"{'Progress':<10}{rules.bar(p['meter'] / 100)}  {p['meter']:.0f}%",
                    f"{'Inner Qi':<10}{p['inner_qi']:.1f} years{nxt}", "",
                    f"{'HP':<10}{rules.bar(p['hp'] / max(1, d['max_hp']))}  {max(0, p['hp'])}/{d['max_hp']}" + ("  INJURED" if self.injured() else ""),
                    f"{'Qi':<10}{rules.bar(p['qi'] / max(1, d['max_qi']))}  {p['qi']}/{d['max_qi']}",
                    f"{'Deviation':<10}{rules.bar(p['deviation'] / 100)}  {p['deviation']:.0f}%"]),
            ("ATTRIBUTES", rows + [f"{'Total poise':<19}{d['poise_total']:.0f}", f"{'Stat limit':<19}{pool}"]),
            ("MASTERY", [f"{k:<10}{rules.bar(v)}  {v * 100:.0f}%" for k, v in prof] + [f"{'Affinity':<10}{' / '.join(p['affinity'])} ({elem})"]),
            ("EQUIPMENT", [f"{'Weapon':<10}{gear('weapon')}", f"{'Armour':<10}{gear('armor')}"] + ([f"{'Off-hand':<10}{gear('offhand')}"] if p["equipped"].get("offhand") else [])),
            (None, [f"{'Purse':<10}{rules.money_str(p['money'])}" + (f" (bank {rules.money_str(self._bank_total())})" if self._bank_total() else ""),
                    f"{'Load':<10}{self.weight():.0f}/{d['carry']:.0f} kg" + (f" · slow -{d['weight_speed_penalty'] * 100:.0f}%" if d["weight_speed_penalty"] else ""),
                    f"{'Location':<10}{self.loc()['name']}"]),
        ]
        extra = []
        if p["sect"]:
            extra.append(f"{'Sect':<10}{self.w['sects'][p['sect']]['name']} · {self._rank_name()} · {p.get('sect_pts', 0)} pts")
        if p["bounty"]:
            extra.append(f"{'Bounty':<10}{rules.money_str(p['bounty'])}")
        if p.get("fx"):
            extra.append(f"{'Afflicted':<10}{self._fx_text(p['fx'])}")
        if p.get("pets"):
            extra.append(f"{'Pets':<10}" + ", ".join(f"{x['name']} ({PET_GRADES[x['grade'] - 1][0]} {x['align']}, "
                                                      f"{'down' if x['downed'] else 'on guard at home' if x.get('post') else 'cub' if x.get('cub') else rules.pet_hunger_word(rules.pet_hunger(x, self.day))})" for x in p["pets"]))
        if extra:
            sections.append(("STATE", extra))
        if self.s.get("show_rolls"):
            P = self._cb_player()
            lo, hi = rules.damage_range(rules.melee_stat(P["d"], P["cat"]) * 2 + P["weapon_power"], P["mw"])
            tl, th = rules.damage_range((P["d"]["spirit"] * 2.5 + rules.tech_power(p["realm"])) * P["elem_bonus"], P["me"])
            sections.append(("ROLLS", [f"Weapon hit  {lo:.0f}-{hi:.0f}", f"Technique   {tl:.0f}-{th:.0f} (cost {rules.qi_cost(p['realm'])} qi)"]))
        return rules.window(head, sections)

    def status(self):
        return self._finish(True, self._status_text(), kind="status")

    def inventory(self):
        return self._finish(True, self._inventory_text(), kind="inventory")

    def _inventory_text(self, width=56):
        p = self.p
        d = self.pd()
        head = [("PACK", f"Purse {rules.money_str(p['money'])}"), f"Load {self.weight():.0f}/{d['carry']:.0f} kg · {len(p['inventory'])} item{'s' if len(p['inventory']) != 1 else ''}"]
        if not p["inventory"]:
            return rules.window(head, [("ITEMS", ["Pack empty."])], width=width)
        lines = []
        for iid, n in p["inventory"].items():
            it = self.item(iid)
            lines.append(f"{iid}  {self.iname(it)} ×{n}" + ("  [worn]" if iid in p["equipped"].values() else ""))
            lines += rules.wrap(self._stat_line(it), width - 4, 4)
        return rules.window(head, [("ITEMS", lines)], width=width)

    def recap(self):
        if self.dead:
            return self._fail("Dead.")
        c = self.s["combat"]
        parts = [self._status_text(), self._look_text(), "Quests: " + (self._quest_log_text() or "none")]
        if c:
            n = self.npc(c["enemy"])
            parts.append(f"IN A FIGHT with {n['name']} (round {c['round']}, enemy HP {max(0, n['hp'])}).")
        if self.s["log"]:
            parts.append("Last: " + self.s["log"][-1].split("\n")[0][:200])
        return self._finish(True, "\n".join(parts), kind="recap")

    def _threat_tag(self, n):
        try:
            return self._threat(n)
        except Exception:
            return "?"

    def _look_text(self):
        loc, p = self.loc(), self.p
        j = p.get("journey")
        if j:
            return f"On the road to {self.w['locations'][j['dest']]['name']} (day {j['done']} of {j['days']}). `continue` to go on."
        T = loc["tier"]
        temp = [n for n in self.w["npcs"].values() if n.get("temp") and n["location"] == p["loc"] and n["is_alive"]]
        if T == 0:
            foes = [self.npc(i) for i in loc["residents"] if self.npc(i) and self.npc(i)["is_alive"]] + temp
            quiet = [n for n in foes if n.get("hidden") and not n.get("revealed")]
            band = {}
            for n in foes:
                if n.get("group") and n in foes:
                    band.setdefault(n["group"], []).append(n)
            band = {k: v for k, v in band.items() if len(v) >= 2 or True}
            banded = [n for v in band.values() for n in v]
            foes = [n for n in foes if n not in quiet and n not in banded]
            out = f"{loc['name']} ({loc['kind']}, danger {loc['danger']}/10)" + (f"\n{loc['description']}" if loc.get("description") else "") + ("".join(f"\nFoe: {n['name']} ({n['role']}) — {self._threat_tag(n)}" for n in foes))
            for gid, mem in band.items():
                g = self.w["groups"][gid]
                fm = g.get("formation")
                lead = self.npc(g["leader"])
                out += (f"\n{g['name']}: {len(mem)} fighters" + (f", led by {lead['name']}" if lead["is_alive"] else "")
                        + (f", formation {fm['name']}" if fm and len(mem) >= fm["min"] else "") + f" — {self._raid_tag(g)}. (raid, or attack <name>)")
            out += "".join(f"\nA lone {n['cover']} lives here: {n['name']}{' [something is off]' if n.get('sensed') else ''}" for n in quiet)
            return out
        people = [self.npc(i) for i in loc["residents"] if self.npc(i) and self.npc(i)["is_alive"]]
        staff = [n for n in people if n["building"] in loc["buildings"]]
        shown = (staff + [x for x in people if x not in staff])[:6]

        def tag(n):
            st = rules.attitude_state(self.attitude(n))
            return f"{n['name']} ({n['building'] or self._role_shown(n)}){'' if st == 'Neutral' else ' [' + st + ']'}{' [something is off]' if n.get('sensed') and not n.get('revealed') else ''}{' [known thief]' if n.get('exposed_thief') else ''}"
        out = f"{loc['name']} ({TIERS[T]['name']}, {loc['allegiance']}) — {', '.join(loc['buildings'])}" + (f"\n{loc['description']}" if loc.get("description") else "") + f"\n{len(people)} people: " + ", ".join(tag(n) for n in shown)
        out += "".join(f"\nHostile nearby: {n['name']} ({n['role']})" for n in temp)
        vis = [self.npc(i) for v in loc.get("visitors", []) for i in v["ids"][:1]]
        out += "".join(f"\nVisiting: {n['name']} ({n['title']})" for n in vis if n and n["is_alive"])
        if p["bounty"] and T >= 2:
            out += f"\nWanted here: {rules.money_str(p['bounty'])}"
        return out + self._heat_line()

    def look(self):
        self._ensure_handler(self.loc())
        home = self._home_line()
        return self._finish(True, self._look_text() + (("\n" + home) if home else ""), kind="look", location=self.p["loc"])

    def map(self):
        from .mapview import render
        return self._finish(True, render(self), kind="map")

    # ------------------------------------------------------------ time sinks
    def wait(self, days=1):
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        days = max(1, min(3650, int(days)))
        n = self._run_days(days)
        return self._finish(True, f"{n} day(s) pass.", kind="wait", days=n)

    def rest(self, days=1):
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        days = max(1, min(365, int(days)))
        loc, p = self.loc(), self.p
        home = p["loc"] == p.get("start_loc")
        inn = "inn" in loc["buildings"] and not home
        cost = int(10 * LIVING_SCALE * TIERS[max(1, loc["tier"])]["mult"] * 1.4 ** p["realm"]) if inn else 0
        total = 0

        def day():
            nonlocal total
            d = self.pd()
            if home:                                                    # your own bed: free, and full recovery like a good inn
                p["hp"], p["qi"] = d["max_hp"], d["max_qi"]
                p["deviation"] = max(0.0, p["deviation"] - HOME_REST_DEVIATION)
                return
            if inn and p["money"] >= cost:
                p["money"] -= cost
                total += cost
                p["hp"], p["qi"] = d["max_hp"], d["max_qi"]
            else:
                p["hp"] = min(d["max_hp"], p["hp"] + int(d["max_hp"] * 0.04))
                p["qi"] = min(d["max_qi"], p["qi"] + int(d["max_qi"] * 0.1))
            p["deviation"] = max(0.0, p["deviation"] - 0.3)

        n = self._run_days(days, day)
        where = "in your own bed at home" if home else "at the inn" if inn else "in the open"
        return self._finish(True, f"You rest {n} day(s) {where}." + (f" It costs {rules.money_str(total)}." if total else ""), kind="rest", days=n)

    def _xp_session(self, days, per_day_fn, imult_dev):
        """Shared loop for training-like activities."""
        return self._run_days(days, per_day_fn)

    def train(self, stat, days=10, intensity="normal"):
        stat = str(stat).lower()
        if stat not in STATS:
            return self._fail(f"Unknown stat. Choose from: {', '.join(STATS)}.")
        if intensity not in INTENSITY:
            return self._fail("Intensity must be normal, hard or extreme.")
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        days = max(1, min(400, int(days)))
        xm, dev = INTENSITY[intensity]
        p = self.p
        before = p["stats"][stat]
        if self.stat_room(stat) <= 0:
            return self._fail(self._limit_text(stat))
        sfac = 5 ** 0.5 / max(5, p["stats"]["spirit"]) ** 0.5

        def day():
            xp = 1.0 * xm * (0.6 if self.injured() else 1.0)
            self._add_stat_xp(stat, xp, scale=True)
            if dev:
                p["hard_today"] = True
                self.add_deviation(dev * 0.8 * sfac * CONSTITUTIONS[p["con"]].get("dev", 1.0) * (1 - self._body_dev_cut()))

        n = self._run_days(days, day)
        extra = f" {self._limit_text(stat)}" if self.stat_room(stat) <= 0 else ""
        return self._finish(True, f"You train {stat} ({intensity}) for {n} day(s). {stat.title()}: {before} → {p['stats'][stat]}.{extra}", kind="train", stat=stat, days=n)

    def _limit_text(self, stat):
        p = self.p
        tot, cap = sum(p["stats"].values()), rules.pool_cap(p["realm"], p["layer"])
        if tot >= cap:
            more = "break through" if p["layer"] == 3 else "advance a layer by meditating"
            return f"Your body has reached its limit for this stage (stats {tot}/{cap:.0f}). To grow further, {more}."
        return f"{stat.title()} cannot go beyond {rules.stat_cap(p['realm'], p['layer'])} at this stage; train another stat or advance."

    def labor(self, days=5):
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        loc, p = self.loc(), self.p
        if loc["tier"] < 1:
            return self._fail("There is no work in the wilderness.")
        pay = int(WAGE_BASE * TIERS[loc["tier"]]["mult"] * 1.7 ** p["realm"])
        earned = 0

        def day():
            nonlocal earned
            p["money"] += pay
            earned += pay
            self._add_stat_xp(self.rng.choice(["might", "fortitude", "poise"]), 0.8, scale=True)

        n = self._run_days(max(1, min(200, int(days))), day)
        return self._finish(True, f"You haul, dig and carry for {n} day(s) and earn {rules.money_str(earned)}.", kind="labor", days=n)

    def practice(self, target, days=10):
        """Drill a weapon, an element, an art, or a kind of art (qingong, body, strike, support). Builds mastery, and a little of the
        stats that kind of practice trains."""
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        p = self.p
        raw = str(target).strip()
        low = raw.lower()
        art = self._known_tech(low)
        kind = PRACTICE_ALIASES.get(low)
        if kind and not art:                                         # "qingong", "body", ...: the first art of that kind you know (slotted first)
            ids = list(p["slots"]) + [i for i in p["techniques"] if i not in p["slots"]]
            art = next((self._tech(i) for i in ids if self._tech(i) and self._tech(i)["ttype"] == kind), None)
            if not art:
                return self._fail(f"You know no {kind} art to practise yet.")
        t = raw.title()
        if art:
            t = art["id"]
            rate = 3 * (1 + p["insight"] / 80) * (1.2 if art["element"] in p["affinity"] else 0.85 if art["element"] else 1.0)
            profile = art["weapon"] if art["ttype"] == "weapon" else art["ttype"]
        elif t not in WEAPONS and t not in ELEMENTS:
            return self._fail(f"Practise one of: {', '.join(WEAPONS + ELEMENTS)}, an art id, or qingong / body / strike / support.")
        else:
            con = CONSTITUTIONS[p["con"]]
            rate = 4 * con["prof"].get(t, 1.0) * (1 + p["insight"] / 80)
            profile = t if t in WEAPONS else "element"
        weights = PRACTICE_STATS[profile]
        before = dict(p["stats"])

        def day():
            hurt = 0.6 if self.injured() else 1.0
            p["mastery"][t] = p["mastery"].get(t, 0) + rate * hurt
            for st, wt in weights.items():
                self._add_stat_xp(st, PRACTICE_XP * wt / 100 * hurt, scale=True)

        n = self._run_days(max(1, min(400, int(days))), day)
        name = art["name"] if art else t
        trained = [st for st in weights if self.stat_room(st) > 0 or p["stats"][st] > before[st]]
        capped = [st for st in weights if st not in trained]
        rose = [st for st in weights if p["stats"][st] > before[st]]
        txt = f"You drill {name} for {n} day(s). Mastery: {rules.mastery_frac(p['mastery'].get(t, 0)) * 100:.1f}%."
        if rose:
            txt += " " + ", ".join(f"{st.title()} {before[st]}→{p['stats'][st]}" for st in rose) + "."
        elif trained:
            txt += f" {' and '.join(st.title() for st in trained[:2])} gained a little."
        if capped:
            txt += f" ({', '.join(st.title() for st in capped)} cannot grow further at this stage.)"
        return self._finish(True, txt, kind="practice", target=t, days=n)

    def meditate(self, days=10, intensity="normal"):
        if intensity not in INTENSITY:
            return self._fail("Intensity must be normal, hard or extreme.")
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        p = self.p
        con = CONSTITUTIONS[p["con"]]
        cult = con["cult"] * SPECIES[rules.species_of(p)]["cult"]
        xm, dev = INTENSITY[intensity]
        start_q, start_l = p["inner_qi"], (p["realm"], p["layer"])
        sfac = 5 ** 0.5 / max(5, p["stats"]["spirit"]) ** 0.5

        def day():
            r = p["realm"]
            hurt = 0.6 if self.injured() else 1.0
            for st, xp in MEDITATE_XP.items():
                self._add_stat_xp(st, xp * xm * hurt, scale=True)
            p["inner_qi"] += 0.012 * (1 + p["insight"] / 20) * cult * 1.6 ** r * xm * (0.6 if self.injured() else 1.0)
            if not (p["layer"] == 3 and p["meter"] >= 100):
                p["meter"] += 100 / (45 * 1.7 ** r) * (1 + p["insight"] / 40) * xm
                if p["meter"] >= 100:
                    if p["layer"] < 3:
                        p["layer"] += 1
                        p["meter"] = 0.0
                        self._note(f"✦ Your cultivation advances: {REALMS[r]} · {LAYERS[p['layer']]}. Your body can hold more (stat pool {rules.pool_cap(r, p['layer']):.0f}).")
                    else:
                        p["meter"] = 100.0
                        self._note("✦ Your meter is full at the Peak. You are ready to attempt a breakthrough.")
            if dev:
                p["hard_today"] = True
                self.add_deviation(dev * sfac * con.get("dev", 1.0) * (1 - self._body_dev_cut()))

        n = self._run_days(max(1, min(400, int(days))), day)
        txt = f"You meditate ({intensity}) for {n} day(s). Inner qi +{p['inner_qi'] - start_q:.2f} years (now {p['inner_qi']:.1f})."
        return self._finish(True, txt, kind="meditate", days=n)

    # ------------------------------------------------------------ breakthrough
    def breakthrough(self):
        p, r = self.p, self.p["realm"]
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        if r >= len(REALMS) - 1:
            return self._fail("There is nowhere higher to go.")
        if p["layer"] < 3 or p["meter"] < 100:
            return self._fail("You must be at the Peak layer with a full breakthrough meter. Keep meditating.")
        if p["inner_qi"] < QI_THRESHOLD[r]:
            return self._fail(f"Your inner qi is too thin: {p['inner_qi']:.1f} of {QI_THRESHOLD[r]} years required.")
        pill = next((i for i in p["inventory"] if self.item(i)["kind"] == "breakthrough" and self.item(i)["for_realm"] == r), None)
        if r < PILL_REQUIRED_BELOW and not pill:
            return self._fail(f"Leaving the {REALMS[r]} realm requires a breakthrough pill for it. Seek an herbalist or alchemist.")
        chance = 0.55 + p["destiny"] * 0.01 + p["insight"] * 0.004 - p["deviation"] * 0.004
        if pill:
            chance += 0.15 * self._fresh(self.item(pill))
            self._remove_item(pill, 1)
        if "breakthrough_chamber" in self.loc()["buildings"]:
            chance += 0.10
        if r >= PILL_REQUIRED_BELOW:
            chance -= events.tribulation_chance_modifier(r)
        chance = max(0.05, min(0.95, chance))
        self._run_days(7)
        if self.dead:
            return self._finish(False, "You did not survive the attempt.", kind="breakthrough")
        br = self.rng.random()
        self.rolls.append(f"Breakthrough: {chance * 100:.0f}% chance (base 55 + Destiny×1 + Insight×0.4 − deviation×0.4 + pill/chamber bonuses); rolled {br * 100:.0f}")
        if br < chance:
            p["realm"], p["layer"], p["meter"] = r + 1, 0, 0.0
            gain = LIFESPAN_BONUS[r + 1] - LIFESPAN_BONUS[r]
            p["lifespan_days"] += gain * 365
            d = self.pd()
            p["hp"], p["qi"] = d["max_hp"], d["max_qi"]
            p["surge_until"] = self.day + SURGE_DAYS
            self._expose(10 if self.loc()["tier"] >= 1 else 2, witnesses=3)
            trib = f" {self.narr.event('fortune', 6, [], self.rng)}" if r >= PILL_REQUIRED_BELOW else ""
            self._check_quests()
            return self._finish(True, f"BREAKTHROUGH! You enter the {REALMS[r + 1]} realm. Every stat surges by {int((REALM_BOOST - 1) * 100)}% and your body can hold far more; "
                                      f"for {SURGE_DAYS} days your training bears extra fruit, and you feel your lifespan stretch.{trib}", kind="breakthrough", success=True, realm=REALMS[r + 1])
        p["meter"] = 50.0
        p["injured_until"] = self.day + 40
        self.add_deviation(self.rng.uniform(15, 30))
        p["hp"] = max(1, int(self.pd()["max_hp"] * 0.3))
        if self.rng.random() < 0.3:
            p["lifespan_days"] -= 365
        return self._finish(False, f"The breakthrough FAILS (chance was {chance * 100:.0f}%). Qi rebounds through your meridians. "
                                   f"You are injured and your qi deviation climbs.", kind="breakthrough", success=False)

    # ------------------------------------------------------------ movement
    def _speed_ratio(self):
        return self.pd()["haste"] / 5.0 * (1 + self._passives()[0])

    def _arrive(self, lid):
        p = self.p
        loc = self.w["locations"][lid]
        first = loc["first_visit_day"] is None
        if not loc["generated"]:
            gen.gen_location_detail(self.w, self.rng, lid, self.day)
            away = ""
        else:
            away = self._catch_up(loc) or ""
        loc["first_visit_day"] = loc["first_visit_day"] if loc["first_visit_day"] is not None else self.day
        loc["last_visit_day"] = self.day
        self._ensure_handler(loc)
        p["loc"] = lid
        for lst in ("known", "visited"):
            if lid not in p[lst]:
                p[lst].append(lid)
        for q in self.s["quests"].values():
            for o in q["objectives"]:
                if o["kind"] == "visit" and o["target"] == lid and q["state"] == "accepted":
                    o["done"] = True
        self._check_quests()
        self._queue_forge(lid)
        notes = [f"You arrive at {loc['name']} ({TIERS[loc['tier']]['name'] if loc['tier'] else loc['kind']})."]
        if away:
            notes.append(away)
        if loc["tier"] == 0 and loc.get("cache"):
            g = next((self.npc(i) for i in loc["residents"] if self.npc(i) and self.npc(i)["is_alive"]), None)
            if g:
                notes.append(f"[treasure site] This is the place from the rumours. A {g['role']} ({g['name']}) guards the ground, and something valuable lies behind it.")
        elif first and loc["tier"] == 0:
            notes.append(self._wild_find(loc))
        notes.append(self._arrival_hostility(loc))
        notes.append(self._try_notice(loc))
        notes.append(self._overheard(loc))
        self._outskirts_beast(loc)
        return " ".join(x for x in notes if x)

    def _wild_find(self, loc):
        r, tier = self.rng.random(), min(8, self.p["realm"] + 1)
        if loc["kind"] in ("ruined temple", "hidden cave") and self.rng.random() < 0.2:
            name = self._catalog_manual("temple" if loc["kind"] == "ruined temple" else "cave", tier)
            if name:
                return f"Behind a collapsed shrine you find {name}."
            i = gen.gen_item(self.w, self.rng, tier, kind="manual")
            self._give(i, 1)
            return f"Behind a collapsed shrine you find {self.iname(i)}."
        if loc["kind"] in ("ruined temple", "hidden cave", "ancient spring") and self._prng("wild_el", loc["id"], self.day).random() < 0.06:
            i = library.gen_element_item(self.w, self._prng("wild_el2", loc["id"], self.day))
            self._give(i, 1)
            return f"Something hums in the stone: you find {self.iname(i)}. (Its power is unknown to you.)"
        if r < 0.45:
            i = gen.gen_item(self.w, self.rng, tier, kind="herb")
            n = self.rng.randint(1, 3)
            self._give(i, n)
            return f"You gather {n}x {self.iname(i)}."
        if r < 0.58:
            i = gen.gen_item(self.w, self.rng, tier, kind="medicine")
            self._give(i, 1)
            return f"Hidden in a crevice you find {self.iname(i)}."
        if r < 0.78:
            g = int(STASH_BASE * rules.income_scale(self.p["realm"]) * self.rng.uniform(0.5, 1.5))
            self.p["money"] += g
            return f"You find a forgotten stash worth {rules.money_str(g)}."
        if r < 0.92 + 0.01 * loc["danger"] * 0.5:
            self._spawn_ambusher(self.rng.randint(0, self.p["realm"]))
        return ""

    def _arrival_hostility(self, loc):
        p = self.p
        if self.s["combat"] or loc["tier"] < 1:
            return ""
        for rid in loc["residents"]:
            n = self.npc(rid)
            if n and n["is_alive"] and n["has_blacklisted_player"] and self.rng.random() < 0.7:
                self.s["combat"] = None
                return f"{n['name']} spots you and attacks! " + self._start_combat(n["id"])
        sid = loc.get("sect_influence")
        if sid and p["sect_aff"].get(sid, 0) <= -60 and self.rng.random() < 0.5:
            cand = [self.npc(i) for i in loc["residents"] if self.npc(i) and self.npc(i)["is_alive"] and self.npc(i).get("sect") == sid]
            if cand:
                n = self.rng.choice(cand)
                n["is_hostile"] = True
                return f"A {n['role']} of the {self.w['sects'][sid]['name']} recognises you as an enemy. " + self._start_combat(n["id"])
        if p["bounty"] >= 200 and loc["tier"] >= 3 and self.rng.random() < 0.5:
            g = [self.npc(i) for i in loc["residents"] if self.npc(i) and self.npc(i)["is_alive"] and self.npc(i)["role"] in ("guard", "guard captain")]
            if g:
                n = self.rng.choice(g)
                n["is_hostile"] = True
                return "The town watch moves to arrest you. " + self._start_combat(n["id"])
        return ""

    def _catch_up(self, loc):
        """Lazy simulation: world changes while you were away, computed in one step."""
        last = loc.get("last_visit_day")
        if last is None:
            return
        gone = self.day - last
        if gone < 20:
            return
        news = self._away_news(loc, gone)
        residents = loc["residents"]
        if loc["tier"] == 0 and gone >= 40:                       # the wilds repopulate
            for i, rid in enumerate(list(residents)):
                b = self.npc(rid)
                if b and not b["is_alive"] and b["type"] == "beast" and not b.get("king"):
                    residents[i] = gen.gen_beast(self.w, self.rng, gen.pick_beast(self.rng, b["realm"], loc["kind"]), loc["id"], loc["allegiance"],
                                                 realm=b["realm"], layer=self.rng.randint(0, 2), now_day=self.day)
        for i, rid in enumerate(list(residents)):
            n = self.npc(rid)
            if not n or n.get("notable"):
                continue
            if n["is_alive"]:
                n["hp"] = rules.derived(n)["max_hp"]
                n["affinity"] = int(n["affinity"] + (-1 if n["affinity"] > 0 else 1) * min(abs(n["affinity"]), gone // 60))
                if n["has_blacklisted_player"] and n["affinity"] > -30:
                    n["has_blacklisted_player"] = False
                    n["is_hostile"] = False
                if self.day - n["birth_day"] >= n["lifespan_days"]:
                    n["is_alive"] = False
            if not n["is_alive"] and n["role"] in [BUILDINGS[b][1] for b in loc["buildings"] if BUILDINGS[b][1]]:
                new = gen.gen_npc(self.w, self.rng, n["role"], loc["id"], loc["allegiance"], sect=n.get("sect"),
                                  realm=n["realm"], building=n["building"], now_day=self.day)
                residents[i] = new
                shop = self.w["shops"].get(loc["id"], {}).get(n["building"])
                if shop:
                    shop["owner"] = new
        if gone >= 30:
            for b, shop in list(self.w["shops"].get(loc["id"], {}).items()):
                if b in BUILDINGS:
                    shop["stock"] = gen.gen_stock(self.w, self.rng, b, loc["tier"])
        loc.pop("board", None)
        return news

    def _away_news(self, loc, gone):
        """People you know go on living while you are away: they age, cultivate, sometimes die. Seeded per (person, day),
        so the same absence always plays out the same way, and the main dice are untouched. Returns up to three lines."""
        leaders = {s["leader"] for s in self.w["sects"].values()}
        lines = []
        for rid in loc["residents"]:
            n = self.npc(rid)
            if not n or not n["is_alive"] or n["type"] == "beast" or n["id"] in leaders or n.get("temp"):
                continue
            known = n.get("notable") or n.get("memory") or n["affinity"] != 0
            if not known:
                continue
            r = self._prng("away", rid, self.day)
            if self.day - n["birth_day"] >= n["lifespan_days"]:
                n["is_alive"] = False
                lines.append(f"{n['name']} ({n['title']}) died of old age while you were away.")
                continue
            years = gone / 365
            if n["realm"] < 7 and r.random() < min(0.6, years * (0.25 if n.get("notable") else 0.1)):
                n["layer"] += 1
                if n["layer"] > 3:
                    n["layer"], n["realm"] = 0, n["realm"] + 1
                    lines.append(f"{n['name']} ({n['title']}) has broken into the {REALMS[n['realm']]} realm.")
                else:
                    lines.append(f"{n['name']} ({n['title']}) seems to have deepened their cultivation ({LAYERS[n['layer']]} {REALMS[n['realm']]}).")
        return ("[while you were away] " + " ".join(lines[:3])) if lines else ""

    def _road_encounter(self, days, dest):
        p, loc = self.p, self.w["locations"][dest]
        start = self.w["locations"][p["start_loc"]]
        if self.day < p["tutorial_until"] and math.hypot(loc["x"] - start["x"], loc["y"] - start["y"]) < 25:
            return ""
        danger = loc["danger"] if loc["tier"] == 0 else 1 + (loc["allegiance"] == "Demonic")
        ech, er = min(0.7, 0.05 * days * (1 + 0.15 * danger)), self.rng.random()
        self.rolls.append(f"Road encounter: {ech * 100:.0f}% chance ({days} day(s), danger {danger}); rolled {er * 100:.0f}")
        if er < ech:
            r = self.rng.random()
            tier = min(8, p["realm"] + 1)
            if r < 0.45:
                self._spawn_ambusher(self.rng.randint(max(0, p["realm"] - 1), p["realm"]), "bandits on the road")
                return ""
            if r < 0.75:
                i = gen.gen_item(self.w, self.rng, tier, kind="herb")
                self._give(i, 2)
                return f"Along the road you pick up 2x {self.iname(i)}."
            return "A merchant caravan passes; nothing comes of it."
        return ""

    def travel(self, place):
        if self.s["combat"]:
            return self._fail("You can't travel while fighting.")
        q = str(place).strip().lower()
        cands = [self.w["locations"][i] for i in self.p["known"] if q == i or q in self.w["locations"][i]["name"].lower()]
        if not cands:
            return self._fail("You don't know of such a place. Ask for rumours or explore.")
        dest = cands[0]
        if dest["id"] == self.p["loc"]:
            return self._fail("You are already here.")
        return self._go(dest["id"], gen.dist(self.loc(), dest))

    def explore(self, direction):
        if self.s["combat"]:
            return self._fail("You can't wander off while fighting.")
        d = str(direction).strip().lower()
        if d not in DIRECTIONS:
            return self._fail(f"Direction must be one of {', '.join(DIRECTIONS)}.")
        dx, dy = DIRECTIONS[d]
        norm = math.hypot(dx, dy)
        dist = self.rng.uniform(12, 30)
        here = self.loc()
        site = gen.find_or_make_site(self.w, self.rng, here["x"] + dx / norm * dist, here["y"] + dy / norm * dist)
        if site == self.p["loc"]:
            return self._fail("The way that direction leads nowhere new. Try another direction.")
        return self._go(site, max(5.0, gen.dist(here, self.w["locations"][site])))

    def search(self):
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        loc = self.loc()
        if loc["tier"] != 0:
            return self._fail("Search the wilds, not a town.")
        tier = min(8, self.p["realm"] + 1)
        found = []

        def day():
            if self.rng.random() < 0.5:
                i = gen.gen_item(self.w, self.rng, tier, kind="herb")
                self._give(i, 1)
                found.append(self.iname(i))
            if self.rng.random() < 0.04 + 0.02 * loc["danger"]:
                self._spawn_ambusher(self.rng.randint(0, self.p["realm"]))

        n = self._run_days(2, day)
        return self._finish(True, f"You search for {n} day(s)." + (f" Found: {', '.join(found)}." if found else " Nothing."), kind="search")
