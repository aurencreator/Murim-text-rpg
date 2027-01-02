"""Techniques: manuals, teachers, slots, passives, fusion. Every number is engine-owned."""
from .data import *
from . import gen, rules
from .social import GOOD


class TechMixin:
    # ------------------------------------------------------------ helpers
    def _tech(self, tid):
        return self.w.get("techniques", {}).get(tid)

    def _known_tech(self, tid):
        return self._tech(tid) if tid in self.p.get("techniques", {}) else None

    def _tech_tag(self, t):
        e = t["element"]
        if not e:
            return t["ttype"] + (f" ({t['weapon']})" if t["weapon"] else "")
        return f"{t['ttype']} {e} x{AFF_DMG if e in self.p['affinity'] else NONAFF_DMG}"

    def _art_fit(self, t):
        """Share of an art's power you can use: your stat against what it asks for (soft limit, never below the floor)."""
        needs = (t or {}).get("needs") or {}
        if not needs:
            return 1.0
        d = self.pd()
        return max(FIT_FLOOR, min(1.0, min(d[s] / v for s, v in needs.items())))

    def _tech_meta_text(self, t):
        parts = []
        for s, v in (t.get("needs") or {}).items():
            fit = self._art_fit(t)
            parts.append(f"needs {s.title()} {v}" + (f" (power x{fit:.2f} for now)" if fit < 1.0 else ""))
        if t.get("formation"):
            parts.append(f"{FIELD_TEXT[t['formation']]} for {FIELD_ROUNDS} rounds")
        if t.get("area") == "sweep":
            parts.append(f"sweep: whole band at full force, one foe x{SWEEP_SINGLE}")
        if t["element"] in ELEMENTS and t["element"] not in self.p["affinity"] and OPPOSED.get(t["element"]) in self.p["affinity"]:
            parts.append("OPPOSED to your body")
        if t.get("windup"):
            parts.append(f"wind-up {t['windup']} (x{1 + WINDUP_MULT * t['windup']:.1f} when it lands)")
        return ", ".join(parts)

    def _tech_fx_text(self, t):
        fx = ", ".join(f"{e['status']} {e['chance'] * 100:.0f}%" for e in t.get("effects", []))
        return (fx or "") + (f" · cooldown {t['cooldown']}" if t.get("cooldown") else "")

    def _tech_mastery(self, t):
        return rules.mastery_frac(self.p["mastery"].get(t["id"], 0))

    def _tech_price(self, t, mult=1.0):
        return max(1, int(TEACH_BASE * PRICE_TIER_STEP ** (t["tier"] - 1) * RARITY_PRICE_GOODS[t["rarity"]] * (1.6 if t["forbidden"] else 1.0) * mult))

    def _learn_days(self, t):
        d = t["learn_days"] * (1 - min(0.5, self.p["insight"] / 60))
        if t["element"]:
            d *= 0.7 if t["element"] in self.p["affinity"] else 1.3
        return max(2, int(d))

    def _slot_limit(self):
        return 3 + self.p["realm"] + CONSTITUTIONS[self.p["con"]].get("slots", 0)

    def _passives(self):
        """Haste/Will multiplier and flat poise from slotted movement and body arts."""
        mv, body = 0.0, 0.0
        for tid in self.p.get("slots", []):
            t = self._tech(tid)
            if not t:
                continue
            f = TECH_RARITY_F[t["rarity"]] * (1 + 0.5 * self._tech_mastery(t)) * self._art_fit(t)
            if t["ttype"] == "movement":
                mv += (0.04 + 0.01 * t["tier"]) * f
            elif t["ttype"] == "body":
                body += 0.5 * TIER_SCALE[t["tier"] - 1] * f
        return mv, body

    def _body_dev_cut(self):
        """Slotted body arts toughen the meridians: up to 25% less deviation from hard training."""
        cut = 0.0
        for tid in self.p.get("slots", []):
            t = self._tech(tid)
            if t and t["ttype"] == "body":
                cut += (0.03 + 0.01 * t["tier"]) * TECH_RARITY_F[t["rarity"]] * (1 + 0.5 * self._tech_mastery(t))
        return min(0.25, cut)

    def _default_tech(self):
        for tid in self.p.get("slots", []):
            t = self._tech(tid)
            if t and t["ttype"] in ACTIVE_TYPES:
                return t
        return None

    def _tech_qi(self, t):
        if not t:
            return self._tech_cost()
        base = rules.qi_cost(t["tier"] - 1) * t["cost_mult"] * (OVER_REALM_QI if self._art_over(t) else 1.0) * (SWEEP_QI if t.get("area") == "sweep" else 1.0)
        if t["ttype"] == "strike" and not t["element"]:
            base *= 0.9                                       # plain qi arts are a little cheaper
        return max(1, int(base * rules.affinity_cost(self.p["affinity"], t["element"]) * (1 - self._armor_trait("qi_save"))))

    def _teach_stock(self, n):
        """A teacher's own arts, generated once from their style, weapon and element."""
        if "teaches" not in n:
            rng = self.rng
            ids = []
            for _ in range(rng.randint(1, 3)):
                ttype = rng.choices(TECH_TYPES, [30, 40, 10, 10, 10])[0]
                tier = max(1, min(8, n["realm"] + rng.choice([0, 1, 1])))
                ids.append(gen.gen_technique(self.w, rng, tier, rng.choices(RARITIES, [50, 32, 14, 4])[0], ttype=ttype,
                                             element=n["element"],
                                             weapon=n["weapon"], origin_sect=n.get("sect")))
            if n.get("element") and rng.random() < TEACHER_BASIC_ART_P and not any(self.w["techniques"][i]["tier"] == 1 and self.w["techniques"][i].get("element") == n["element"] for i in ids):
                ids.insert(0, gen.gen_technique(self.w, rng, 1, "common", ttype="strike", element=n["element"],
                                                weapon=n["weapon"], origin_sect=n.get("sect")))       # the first thing anyone learns: a basic art of their own element
            from . import library
            extra = library.catalog_item(self.w, rng, max(1, n["realm"] + 1), "sect", element=n["element"], known=self._held_arts()) if rng.random() < 0.5 else None
            if extra:                                          # a teacher may know a fixed, named art from the library
                ids.append(self.item(extra)["technique"])
            n["teaches"] = ids
        return [self._tech(i) for i in n["teaches"]]

    # ------------------------------------------------------------ commands
    def techniques(self, tid=None):
        p = self.p
        if tid:
            t = self._tech(tid) or None
            if not t:
                return self._fail("No such art.")
            return self._finish(True, f"{t['id']} {t['name']}: T{t['tier']} {t['rarity']} {self._tech_tag(t)}, power x{t['power_mult']}, qi x{t['cost_mult']}"
                                      f"{', ' + t['effect'] if t['effect'] else ''}{', inflicts ' + self._tech_fx_text(t) if self._tech_fx_text(t) else ''}"
                                      f"{', ' + self._tech_meta_text(t) if self._tech_meta_text(t) else ''}"
                                      f"{', runs at half power until you reach the ' + REALMS[t['tier'] - 1] + ' realm' if self._art_over(t) else ''}"
                                      f"{', FORBIDDEN (x1.35, deviation each use)' if t['forbidden'] else ''}"
                                      f", {t['align']}{', of the ' + self.w['sects'][t['origin_sect']]['name'] if t.get('origin_sect') else ''}.", kind="techniques")
        known = p.get("techniques", {})
        if not known:
            return self._finish(True, rules.window([("ARTS", f"Slots 0/{self._slot_limit()}")], [("KNOWN", ["No arts yet, only your basic palm.", "Find manuals, or a teacher (teach <npc>)."])], width=56), kind="techniques")
        rows = []
        for tid, _ in known.items():
            t = self._tech(tid)
            extra = [x for x in (t["effect"], self._tech_fx_text(t), self._tech_meta_text(t),
                                 "HALF POWER (above your realm)" if self._art_over(t) else "", "FORBIDDEN" if t["forbidden"] else "") if x]
            rows.append([tid, t["name"], f"T{t['tier']}", self._tech_tag(t), f"x{t['power_mult']}", self._tech_qi(t),
                         f"{self._tech_mastery(t) * 100:.0f}%", p["slots"].index(tid) + 1 if tid in p["slots"] else "", " · ".join(extra)])
        lines = []
        for r in rows:
            lines.append(f"{r[0]}  {r[1]}  {r[2]} {r[3]}" + (f"  [slot {r[7]}]" if r[7] != "" else ""))
            lines += rules.wrap(f"power {r[4]} · {r[5]} qi · mastery {r[6]}" + (f" · {r[8]}" if r[8] else ""), 52, 4)
        return self._finish(True, rules.window([("ARTS", f"Slots {len(p['slots'])}/{self._slot_limit()}")], [("KNOWN", lines)], width=56), kind="techniques")

    def slot(self, tid):
        p = self.p
        t = self._known_tech(tid)
        if not t:
            return self._fail("You don't know that art.")
        if tid in p["slots"]:
            return self._fail("Already slotted.")
        if len(p["slots"]) >= self._slot_limit():
            return self._fail(f"All {self._slot_limit()} slots are full (unslot one; more slots come with each realm).")
        p["slots"].append(tid)
        return self._finish(True, f"{t['name']} slotted ({len(p['slots'])}/{self._slot_limit()}).", kind="slot")

    def unslot(self, tid):
        if tid not in self.p["slots"]:
            return self._fail("That art is not slotted.")
        self.p["slots"].remove(tid)
        return self._finish(True, "Unslotted.", kind="slot")

    def _learn(self, t, source_text, days_free=False):
        p = self.p
        if t["id"] in p["techniques"]:
            return False, f"You already know the {t['name']}."
        if p["realm"] < t["tier"] - 2:
            return False, f"The {t['name']} is too far above you (it needs at least the {REALMS[t['tier'] - 2]} realm to even begin)."
        days = self._learn_days(t)
        n = self._run_days(days)
        if self.dead:
            return False, "You died while studying."
        p["techniques"][t["id"]] = self.day
        if t["id"] not in p["slots"] and len(p["slots"]) < self._slot_limit():
            p["slots"].append(t["id"])
        extra = ""
        sid = t.get("origin_sect")
        if sid and p["sect"] != sid and p["sect_aff"].get(sid, 0) < 20:
            p["sect_aff"][sid] = p["sect_aff"].get(sid, 0) - 15
            extra = f" (The {self.w['sects'][sid]['name']} guards this art; word may travel.)"
        if t["forbidden"]:
            extra += " It is a forbidden art: every use gnaws at your meridians."
        if self._art_over(t):
            extra += f" It is a realm above you, so it will run at half power until you reach the {REALMS[t['tier'] - 1]} realm."
        return True, f"After {n} day(s) you have learned the {t['name']} ({self._tech_tag(t)}).{extra}"

    def learn(self, item_id):
        p = self.p
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        if item_id not in p["inventory"] or self.item(item_id)["kind"] != "manual":
            return self._fail("You don't have that manual.")
        t = self._tech(self.item(item_id)["technique"])
        ok, text = self._learn(t, "")
        if ok:
            self._remove_item(item_id, 1)
        return self._finish(ok, text, kind="learn")

    def teach(self, target, n=None):
        p = self.p
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        npc = self._find_npc(target) if target else None
        if not npc or npc["type"] == "beast":
            return self._fail("Nobody like that here.")
        if npc["role"] not in TEACH_ROLES or (npc.get("hidden") and not (npc.get("sensed") or npc.get("revealed"))):
            return self._fail(f"{npc['name']} has nothing to teach.")
        att = self.attitude(npc)
        if att < 15:
            return self._fail(f"{npc['name']} does not trust you enough to teach ({rules.attitude_state(att)}).")
        stock = self._teach_stock(npc)
        mult = GOOD.get(rules.attitude_state(att), 1.0)
        sid = npc.get("sect")
        sect_ok = (not sid) or p["sect"] == sid or p["sect_aff"].get(sid, 0) >= 20
        if n is None:
            rows = [f"{i + 1}) {t['name']} T{t['tier']} {self._tech_tag(t)}{' [half power until ' + REALMS[t['tier'] - 1] + ']' if p['realm'] < t['tier'] - 1 else ''}{' [too advanced]' if p['realm'] < t['tier'] - 2 else ''} — "
                    f"{rules.money_str(self._tech_price(t, mult))}, {self._learn_days(t)} days" for i, t in enumerate(stock) if t["id"] not in p["techniques"]]
            return self._finish(True, f"{npc['name']} can teach:\n" + ("\n".join(rows) if rows else "nothing you don't know.")
                                + ("" if sect_ok else "\n(Their sect arts are closed to outsiders.)"), kind="teach")
        if not (1 <= n <= len(stock)):
            return self._fail("Pick a number from the list.")
        t = stock[n - 1]
        if not sect_ok:
            return self._fail(f"{npc['name']} only teaches the arts of their sect to its own.")
        price = self._tech_price(t, mult)
        if p["money"] < price:
            return self._fail(f"The fee is {rules.money_str(price)}.")
        ok, text = self._learn(t, "")
        if ok:
            p["money"] -= price
            npc["affinity"] = min(100, npc["affinity"] + 2)
        return self._finish(ok, text, kind="teach")

    def fuse(self, a, b):
        p, rng = self.p, self.rng
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        ta, tb = self._known_tech(a), self._known_tech(b)
        if not ta or not tb or a == b:
            return self._fail("Name two different arts you know.")
        if p["realm"] < 2 or p["insight"] < 10:
            return self._fail("Fusing arts needs the Spirit Refinement realm and a sharp mind (high insight).")
        if ta["ttype"] != tb["ttype"] or ta["ttype"] not in ("strike", "weapon"):
            return self._fail("Only two strikes, or two weapon arts of the same weapon, can be fused.")
        if ta["ttype"] == "weapon" and ta["weapon"] != tb["weapon"]:
            return self._fail("Weapon arts must share a weapon.")
        ma, mb = self._tech_mastery(ta), self._tech_mastery(tb)
        if min(ma, mb) < 0.6:
            return self._fail("Both arts need 60% mastery before they can be merged.")
        n = self._run_days(30)
        if self.dead or self.s["combat"]:
            return self._finish(False, "Your meditation was interrupted.", kind="fuse")
        chance = max(0.2, min(0.85, 0.30 + p["insight"] / 60 + (ma + mb) / 2 * 0.3))
        r = rng.random()
        self.rolls.append(f"Fusion: 30% + Insight {p['insight']}/60 + mastery {(ma + mb) / 2 * 30:.0f}% = {chance * 100:.0f}% chance; rolled {r * 100:.0f}")
        if r >= chance:
            self.add_deviation(20)
            return self._finish(False, f"The fusion collapses; the arts clash inside you. You lose {n} days and gain deviation (+20).", kind="fuse")
        hi = ta if ta["power_mult"] >= tb["power_mult"] else tb
        rar = max(ta["rarity"], tb["rarity"], key=RARITIES.index)
        t = dict(hi)
        t.update(id=gen.new_id(self.w, "tec"), name=(f"{ta['name'].split()[-1]} {tb['name'].split()[-1]} Fusion")[:40], rarity=rar,
                 tier=max(ta["tier"], tb["tier"]), power_mult=round((ta["power_mult"] + tb["power_mult"]) / 2 * 1.2, 2),
                 cost_mult=round((ta["cost_mult"] + tb["cost_mult"]) / 2 * 1.1, 2), effect=ta["effect"] or tb["effect"],
                 forbidden=ta["forbidden"] or tb["forbidden"], origin_sect=None, learn_days=0)
        t["align"] = "demonic" if t["forbidden"] else ta["align"]
        merged = {}
        for e in ta.get("effects", []) + tb.get("effects", []):
            merged[e["status"]] = max(merged.get(e["status"], 0), e["chance"])
        t["effects"] = [{"status": s, "chance": c} for s, c in sorted(merged.items(), key=lambda kv: -kv[1])[:2]]
        t["area"] = "sweep" if "sweep" in (ta.get("area"), tb.get("area")) else "single"
        t["windup"] = max(ta.get("windup", 0), tb.get("windup", 0))
        t["cooldown"] = max(ta.get("cooldown", 0), tb.get("cooldown", 0), gen.tech_cooldown(t["tier"], t["rarity"], t["area"]))
        t["needs"] = gen.tech_needs(t["ttype"], t["scales"], t["tier"], t["rarity"])
        gen.require_valid("technique", t)
        self.w["techniques"][t["id"]] = t
        p["mastery"][t["id"]] = (p["mastery"].get(a, 0) + p["mastery"].get(b, 0)) * 0.15
        for x in (a, b):
            p["techniques"].pop(x, None)
            if x in p["slots"]:
                p["slots"].remove(x)
        p["techniques"][t["id"]] = self.day
        p["slots"].append(t["id"])
        return self._finish(True, f"After {n} days the two arts become one: {t['name']} ({self._tech_tag(t)}, power x{t['power_mult']}).", kind="fuse")

    def _manual_drop(self, n, boss_chance=0.35):
        """Bosses, elders and beast kings may carry a manual."""
        king = n.get("king")
        if not (king or (n.get("notable") or n["role"] in ("elder", "hidden master", "guard captain", "magistrate"))):
            return None
        if not king and self.rng.random() >= boss_chance:
            return None
        rng = self.rng
        name = self._catalog_manual("beast" if king else "master", min(8, n["realm"] + 1), element=n.get("element"), tag=n["id"])
        if name:
            return name
        forbidden = (not king) and n["allegiance"] == "Unorthodox" and rng.random() < 0.3
        rarity = rng.choices(RARITIES, [10, 35, 40, 15] if king else [30, 40, 25, 5])[0]
        tier = min(8, n["realm"] + 1)
        kw = dict(ttype=rng.choice(["strike", "movement", "body"]), element=n["element"]) if king else {}
        i = gen.gen_item(self.w, rng, tier, kind="manual", rarity=rarity, forbidden=forbidden, origin_sect=n.get("sect"), **kw)
        self._give(i, 1)
        return self.item(i)["name"]
