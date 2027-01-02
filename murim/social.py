"""Talking, requests, rumours, shops, items, services, quests, sects."""
import math
from .data import *
from . import rules, gen

GOOD = {"Friendly": 0.95, "Trusted": 0.9, "Sworn": 0.85, "Wary": 1.15}


class SocialMixin:
    # ------------------------------------------------------------ people
    def talk(self, target, topic=""):
        n = self._find_npc(target)
        if not n:
            return self._fail("There is nobody like that here.")
        if n["type"] == "beast":
            return self._fail(f"The {n['role']} cannot speak; it only growls.")
        att = self.attitude(n)
        state = rules.attitude_state(att)
        L = n["leanings"]
        if n.get("hidden") and not n.get("revealed"):
            return self._finish(True, f"{n['name']} — {n['cover']}; attitude {state}. Ordinary talk"
                                      + (", yet there is a stillness to them. They might teach if you press (request training)." if n.get("sensed") else ".")
                                      + "", kind="talk", npc=n["id"])
        opts = (["services: " + n["building"]] if n["building"] and not self._locked(n) else []) + ["can be asked for: rumor/work/lodging/training/audience"]
        brief = {"kind": "talk", "npc": n["id"]}
        n["memory"] = n["memory"][-8:]
        mem = (" Remembers: " + n["memory"][-1]) if n["memory"] else ""
        self._queue_forge(n["id"])
        return self._finish(True, f"{n['name']} — {self._sp_tag(n)}{n['role']}, {REALMS[n['realm']]}, {STYLES[n['style']]['name']}; attitude {state}. "
                                  f"Demeanour: {self._demeanour(n)}.{(' Looks: ' + n['blurb'] + '.') if n.get('blurb') else ''}{mem} " + "; ".join(opts) + ".", **brief)

    @staticmethod
    def _demeanour(n):
        L = n["leanings"]
        words = []
        for key, hi, lo in (("righteousness", "upright", "unscrupulous"), ("greed", "avaricious", "open-handed"), ("courage", "bold", "timid"),
                            ("pride", "proud", "humble"), ("loyalty", "loyal", "fickle")):
            v = L[key]
            if v >= 65:
                words.append(hi)
            elif v <= 32:
                words.append(lo)
        return ", ".join(words) or "unremarkable"

    def _locked(self, n):
        return (not n["is_alive"]) or n["is_hostile"] or n["has_blacklisted_player"] or self.attitude(n) < -60

    def request(self, target, what, bribe=0):
        n = self._find_npc(target)
        if not n:
            return self._fail("There is nobody like that here.")
        p = self.p
        what = what.lower()
        need = {"rumor": -10, "work": 0, "lodging": 25, "training": 35, "audience": 50}
        if what not in need:
            return self._fail(f"You can ask for: {', '.join(need)}.")
        bribe = max(0, min(int(bribe), p["money"]))
        att = self.attitude(n) + min(40, 10 * bribe / (50 * LIVING_SCALE * TIERS[max(1, self.loc()['tier'])]["mult"] * 1.8 ** p["realm"]) * n["leanings"]["greed"] / 50)
        p["money"] -= bribe
        if n["is_hostile"] or n["has_blacklisted_player"]:
            return self._finish(False, f"{n['name']} will not deal with you.", kind="request", granted=False)
        if att < need[what]:
            return self._finish(False, f"{n['name']} declines. (Attitude {rules.attitude_state(att)}; this needs more trust"
                                       f"{' or a bribe' if n['leanings']['greed'] > 50 else ''}.)", kind="request", granted=False, what=what)
        if what == "rumor":
            return self.rumor(_via=n)
        if what == "work":
            q = self._make_quest(n)
            return self._finish(True, f"{n['name']} has a task for you:\n{self._quest_line(q)}", kind="request", granted=True, quest=q["id"])
        if what == "lodging":
            d = self.pd()
            p["hp"], p["qi"] = d["max_hp"], d["max_qi"]
            self._run_days(1)
            return self._finish(True, f"{n['name']} offers you a bed for the night, free of charge. You wake restored.", kind="request", granted=True)
        if what == "training":
            if n["role"] not in ("instructor", "elder", "disciple", "wandering swordsman", "mercenary", "hidden master") or (n.get("hidden") and not (n.get("sensed") or n.get("revealed"))) or self.day - n.get("trained_day", -999) < 30:
                return self._finish(False, f"{n['name']} has nothing to teach you right now.", kind="request", granted=False)
            n["trained_day"] = self.day
            st = STYLES[n["style"]]
            stat = max(st["bias"], key=lambda k: st["bias"][k]) if st["bias"] else "might"
            self._add_stat_xp(stat, rules.stat_need(p["stats"][stat]) * 1.2)
            p["mastery"][n["weapon"]] = p["mastery"].get(n["weapon"], 0) + 80
            self._run_days(3)
            return self._finish(True, f"{n['name']} drills you for three days in the {STYLES[n['style']]['name']} manner. Your {stat} and {n['weapon']} mastery improve.",
                                kind="request", granted=True)
        # audience
        if n["role"] not in ("elder", "magistrate") and not n["notable"]:
            return self._finish(False, "That is not someone who grants audiences.", kind="request", granted=False)
        unseen = [l for l in self.w["locations"].values() if l["tier"] >= 5 and l["id"] not in p["known"]]
        extra = ""
        if unseen:
            l = self.rng.choice(unseen)
            p["known"].append(l["id"])
            extra = f" They tell you of {l['name']} ({TIERS[l['tier']]['name']})."
        return self._finish(True, f"{n['name']} grants you a brief audience.{extra}", kind="request", granted=True)

    def rumor(self, _via=None):
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        p, loc = self.p, self.loc()
        cost = int(8 * LIVING_SCALE * TIERS[max(1, loc["tier"])]["mult"])
        if _via is None:
            if not ({"inn", "tavern"} & set(loc["buildings"])):
                return self._fail("You need an inn or tavern to hear rumours (or ask someone friendly).")
            if p["money"] < cost:
                return self._fail("You can't afford a round of drinks.")
            p["money"] -= cost
        self._run_days(1)
        if self.rng.random() < 0.3:
            lead = self._make_lead(_via["name"] if _via else "a talkative regular")
            return self._finish(True, "[lead] " + self._lead_text(lead), kind="rumor", lead=lead["id"])
        news = self.w.get("news", [])
        if news and self.rng.random() < 0.4:
            return self._finish(True, "Gossip: " + self.rng.choice(news[-8:]), kind="rumor")
        lid = gen.make_stub_rumor(self.w, self.rng, loc["x"], loc["y"], set(p["known"]))
        if lid not in p["known"]:
            p["known"].append(lid)
        l = self.w["locations"][lid]
        sid = l.get("sect_seat")
        extra = f" It is the seat of the {self.w['sects'][sid]['name']}." if sid else ""
        return self._finish(True, f"You hear of {l['name']}, a {TIERS[l['tier']]['name'] if l['tier'] else l['kind']} "
                                  f"{gen.dist(loc, l):.0f} km away.{extra} It is marked on your map.", kind="rumor", place=lid)

    # ------------------------------------------------------------ shops
    def _shops_here(self):
        return self.w["shops"].get(self.p["loc"], {})

    def shop(self, building=None):
        shops = self._shops_here()
        if not shops:
            return self._fail("There are no shops here.")
        out = []
        for b, sh in shops.items():
            if building and b != building:
                continue
            owner = self.npc(sh["owner"])
            head = [(b.replace("_", " ").upper(), f"Purse {rules.money_str(self.p['money'])}"), owner["name"]]
            if self._locked(owner):
                out.append(rules.window(head, [(None, [f"Closed: {owner['name']} wants nothing to do with you."])], width=56))
                continue
            lines = []
            for e in sh["stock"]:
                if e["qty"] <= 0:
                    continue
                it = self.item(e["item"])
                need = f"; needs realm {it['req_realm']}" if it["req_realm"] > self.p["realm"] else ""
                lines.append(f"{e['item']}  {self.iname(it)} ×{e['qty']}  {rules.money_str(self._current_ask(owner, it, e))}")
                lines += rules.wrap(f"{self._stat_line(it)}{self._shop_desc(it)}{need}", 52, 4)
            out.append(rules.window(head, [("WARES", lines or ["Nothing on the shelves."])], width=56))
        return self._finish(True, "\n".join(out), kind="shop")

    def buy(self, item_id, qty=1):
        qty = max(1, int(qty))
        for b, sh in self._shops_here().items():
            for e in sh["stock"]:
                if e["item"] == item_id and e["qty"] > 0:
                    owner = self.npc(sh["owner"])
                    if self._locked(owner):
                        return self._fail("The shop is shut to you.")
                    qty = min(qty, e["qty"])
                    it = self.item(item_id)
                    price = self._current_ask(owner, it, e) * qty
                    if self.p["money"] < price:
                        return self._fail(f"Too expensive: {rules.money_str(price)}.")
                    if self.weight() + it["weight"] * qty > self.pd()["carry"]:
                        return self._fail("You can't carry that much.")
                    self.p["money"] -= price
                    e["qty"] -= qty
                    self._give(item_id, qty, fresh=True)
                    return self._finish(True, f"You buy {qty}x {self.iname(it)} for {rules.money_str(price)}.", kind="buy", item=item_id)
        return self._fail("Nobody here sells that.")

    def sell(self, item_id, qty=1):
        p = self.p
        shops = {b for b, s in self._shops_here().items() if not self._locked(self.npc(s["owner"]))}
        if not shops:
            return self._fail("No open shop here will buy from you.")
        if item_id not in p["inventory"]:
            return self._fail("You don't have that.")
        it = self.item(item_id)
        if it["kind"] == "package" or item_id in p["equipped"].values():
            return self._fail("You can't sell that (unequip it first).")
        qty = max(1, min(int(qty), p["inventory"][item_id]))
        if it["kind"] == "container" and any(self.item(i).get("stored_in") == item_id for i in p["inventory"]):
            return self._fail("Take the pills out of that vial first.")
        owner = self._open_owner()
        refusal = self._fence_refusal(owner, it)
        if refusal:
            return self._finish(False, refusal, kind="sell", result="refused")
        gain = self._current_bid(owner, it) * qty
        self._remove_item(item_id, qty)
        p["money"] += gain
        return self._finish(True, f"You sell {qty}x {self.iname(it)} for {rules.money_str(gain)}.", kind="sell")

    # ------------------------------------------------------------ items
    def equip(self, item_id, hand=None):
        p = self.p
        if item_id not in p["inventory"]:
            return self._fail("You don't have that.")
        it = self.item(item_id)
        if it["kind"] not in ("weapon", "armor"):
            return self._fail("That cannot be equipped.")
        if p["realm"] < it["req_realm"]:
            return self._fail(f"Too powerful for you: requires the {REALMS[it['req_realm']]} realm.")
        for k, v in it["req_stats"].items():
            if p["stats"][k] < v:
                return self._fail(f"You lack the strength: requires {k.title()} {v} (you have {p['stats'][k]}).")
        want_off = str(hand or "").lower() in OFFHAND_WORDS
        if it["kind"] == "armor":
            if want_off and it.get("slot") != "offhand":
                return self._fail("Only a shield goes in the off-hand.")
            slot = "offhand" if it.get("slot") == "offhand" else "armor"
        else:
            slot = "offhand" if want_off else "weapon"
        eq = p["equipped"]
        before = dict(eq)
        notes = []
        main = self.item(eq["weapon"]) if eq.get("weapon") else None
        if slot == "offhand":
            if item_id == eq.get("weapon"):
                return self._fail("That is already in your main hand.")
            if main and rules.hands_of(main) == 2:
                return self._fail(f"Your {main['name']} takes both hands.")
            if it["kind"] == "weapon":
                if rules.hands_of(it) == 2:
                    return self._fail(f"{it['name']} is too big for one hand.")
                if not main:
                    return self._fail("Wield a main weapon first; the off-hand is for a second blade or a shield.")
                for k, v in OFFHAND_REQ.items():
                    if p["stats"][k] < v:
                        return self._fail(f"Fighting with two weapons asks for {k.title()} {v} (you have {p['stats'][k]}).")
        elif slot == "weapon":
            if eq.get("offhand") == item_id:
                eq["offhand"] = None
            if rules.hands_of(it) == 2 and eq.get("offhand"):
                notes.append(f"You sheathe {self.item(eq['offhand'])['name']} to take {it['name']} in both hands.")
                eq["offhand"] = None
            elif eq.get("offhand") and self._offhand_weapon() is not None and item_id == eq.get("offhand"):
                eq["offhand"] = None
        eq[slot] = item_id
        ratio = 0.0
        if slot in ("weapon", "offhand"):
            load, might = self._wield_load(), self.pd()["might"]
            ratio = rules.wield_over(load, might)[0]
            if ratio > WIELD_HARD_LIMIT:
                eq.clear()
                eq.update(before)
                return self._fail(f"{it['name']} is too heavy for you to swing: you can handle about {WIELD_CAP_PER_MIGHT * might:.1f} kg of steel in your hands "
                                  f"and this makes {load:.1f}.")
        text = f"You equip {it['name']}" + (" in your off-hand" if slot == "offhand" else "") + "."
        if notes:
            text += " " + " ".join(notes)
        if ratio > 1.0:
            text += " It is heavier than is comfortable; you will swing clumsily."
        return self._finish(True, text, kind="equip")

    def unequip(self, slot):
        slot = {"off": "offhand", "off-hand": "offhand", "left": "offhand", "shield": "offhand"}.get(str(slot).lower(), str(slot).lower())
        if slot not in ("weapon", "armor", "offhand"):
            return self._fail("Slot is weapon, offhand or armor.")
        eq = self.p["equipped"]
        eq[slot] = None
        extra = ""
        if slot == "weapon" and self._offhand_weapon() is not None:
            eq["offhand"] = None                                       # a second blade is no use without a main one
            extra = " Your off-hand weapon goes with it."
        return self._finish(True, f"You put away your {'off-hand' if slot == 'offhand' else slot}.{extra}", kind="equip")

    def _apply_item(self, iid):
        p, d = self.p, self.pd()
        it = self.item(iid)
        if p["realm"] < it["req_realm"]:
            return None, f"{self.iname(it)} is too potent for you (requires {REALMS[it['req_realm']]})."
        self._learn_lore(it, 2)                                   # you feel what it does
        if it["effect"] == "grant_element":
            ok, msg = self._grant_element(it)
            return (ok, f"You take {it['name']}: {msg}." if ok else msg)
        if it["effect"] == "teach_art":
            ok, msg = self._teach_art_pill(it)
            return (ok, f"You take {it['name']}. {msg}" if ok else msg)
        pot = it["potency"] * self._fresh(it)                     # dispersed pills are weaker
        ratio = max(0.1, min(3.0, pot / TIER_SCALE[p["realm"]]))
        dose, dose_txt = (1.0, "")
        if it["effect"] in DOSE_EFFECTS:
            dose, dose_txt = self._dose(it)
            ratio *= dose
        recent = [x for x in p["recent_pills"] if self.day - x <= 3]
        over = len(recent) >= 2
        p["recent_pills"] = recent + [self.day]
        e = it["effect"]
        if e == "heal_hp":
            p["hp"] = min(d["max_hp"], p["hp"] + int(ratio * 0.4 * d["max_hp"])); msg = "warmth knits your wounds"
        elif e == "restore_qi":
            p["qi"] = min(d["max_qi"], p["qi"] + int(ratio * 0.4 * d["max_qi"])); msg = "your dantian refills"
        elif e == "boost_meter":
            p["meter"] = min(100.0, p["meter"] + max(5, 20 * ratio)); msg = "your meridians open"
        elif e == "cure_deviation":
            p["deviation"] = max(0.0, p["deviation"] - max(3, 10 * ratio)); msg = "your qi calms"
        elif e == "extend_lifespan":
            p["lifespan_days"] += int(LONGEVITY_DAYS * pot); msg = "a quiet vitality settles in your bones"
        elif e == "cure_status":
            k = self._fx_clear(p["fx"], it["tier"])
            msg = f"{k} affliction{'s' if k != 1 else ''} ebb{'' if k != 1 else 's'} away" if k else "it finds nothing in you to cure and is wasted"
        elif e == "conceal":
            days = int(20 + 10 * pot)
            p["conceal_until"] = max(p.get("conceal_until", -1), self.day) + days
            msg = "your breath and pulse fall still and ordinary"
        else:
            st = it.get("stat", "might")
            self._add_stat_xp(st, rules.stat_need(p["stats"][st]) * 0.6 * ratio); msg = f"your {st} is tempered"
        msg += self._hidden_effect(it)
        if over:
            self.add_deviation(4)
            msg += " — but taking pills so close together strains your meridians (+4% deviation)"
        return True, f"You take {it['name']}: {msg}{dose_txt}."

    def _dose_boost(self):
        """(Spirit/Will reading, total boost) from your stats and body."""
        p = self.p
        s = max(0.0, min(1.0, (0.6 * p["stats"]["spirit"] + 0.4 * p["stats"]["will"]) / max(1.0, rules.stat_cap(p["realm"], p["layer"]))))
        return s, min(DOSE_CAP, (1 + DOSE_BOOST * s) * CONSTITUTIONS[p["con"]].get("pill", 1.0))

    def _dose(self, it):
        """How much of a pill your body takes up: a range by rarity (about 80% of nominal at the same tier), lifted by Spirit and Will and by your body."""
        p = self.p
        lo, hi = RARITY_DOSE[it["rarity"]]
        n = p["pills_taken"] = p.get("pills_taken", 0) + 1
        roll = self._prng("dose", it["id"], self.day, n).uniform(lo, hi)
        s, boost = self._dose_boost()
        dose = roll * boost
        self.rolls.append(f"Dose: {it['rarity']} range {lo:.0%}–{hi:.0%}, rolled {roll:.0%}; Spirit/Will reading {s:.2f} and body → ×{boost:.2f} = {dose:.0%} of nominal")
        return dose, (" (a weak dose)" if dose < DOSE_WEAK else " (a strong dose)" if dose > DOSE_STRONG else "")

    def _use_item_text(self, iid):
        ok, text = self._apply_item(iid)
        if ok:
            self._remove_item(iid, 1)
        return text

    def use(self, item_id):
        p = self.p
        if item_id not in p["inventory"]:
            return self._fail("You don't have that.")
        it = self.item(item_id)
        if it["kind"] == "breakthrough":
            return self._fail("That pill is consumed during a breakthrough attempt.")
        if it["kind"] == "manual":
            return self._fail(f"That is a manual: learn {item_id}.")
        if it["kind"] != "medicine":
            return self._fail("You can't use that.")
        ok, text = self._apply_item(item_id)
        if ok:
            self._remove_item(item_id, 1)
        self.clamp_vitals()
        return self._finish(bool(ok), text, kind="use")

    # ------------------------------------------------------------ services
    def _need_building(self, b):
        loc = self.loc()
        if b not in loc["buildings"]:
            return None
        for rid in loc["residents"]:
            n = self.npc(rid)
            if n and n["building"] == b and n["is_alive"]:
                return n
        return True

    def healer(self, service="heal"):
        who = self._need_building("healer")
        if not who:
            return self._fail("There is no healer here.")
        if who is not True and self._locked(who):
            return self._fail("The healer refuses to treat you.")
        p, d = self.p, self.pd()
        scale = 1.8 ** p["realm"] * TIERS[self.loc()["tier"]]["mult"]
        costs = {"heal": 60 * LIVING_SCALE * scale, "pulse": 40 * LIVING_SCALE * scale, "calm": 200 * LIVING_SCALE * scale}
        if service not in costs:
            return self._fail("Services: heal, pulse, calm.")
        cost = int(costs[service])
        if p["money"] < cost:
            return self._fail(f"That costs {rules.money_str(cost)}.")
        p["money"] -= cost
        if service == "heal":
            p["hp"], p["injured_until"] = d["max_hp"], -1
            p["fx"] = []
            return self._finish(True, f"The healer restores you and clears your injuries and afflictions ({rules.money_str(cost)}).", kind="heal")
        if service == "calm":
            p["deviation"] = max(0.0, p["deviation"] - 25)
            return self._finish(True, f"Needles and herbs calm your qi. Deviation falls by 25% ({rules.money_str(cost)}).", kind="calm")
        left = (p["lifespan_days"] - self.age_days()) / 365
        read = ("Decades of life remain in you." if left > 40 else "You have some decades left." if left > 20 else
                "A decade or two, perhaps." if left > 10 else "Years, not decades." if left > 4 else "Your time grows short.")
        dev = " Your qi runs dangerously unstable." if p["deviation"] > 60 else ""
        if self._special() and not self._concealed():
            self._expose(15, witness=None if who is True else who)
            dev += " The healer's eyes widen for an instant before the mask of calm returns."
        return self._finish(True, f"The healer reads your pulse gravely. \"{read}{dev}\" ({rules.money_str(cost)})", kind="pulse")

    def pay_bounty(self):
        if not self._need_building("magistrate_office"):
            return self._fail("Only a magistrate's office can clear your name.")
        p = self.p
        if p["bounty"] <= 0:
            return self._fail("You have no bounty.")
        if p["money"] < p["bounty"]:
            return self._fail(f"The fine is {rules.money_str(p['bounty'])}; you cannot pay.")
        p["money"] -= p["bounty"]
        paid, p["bounty"] = p["bounty"], 0
        self._deed("virtue", 3)
        return self._finish(True, f"You pay the fine of {rules.money_str(paid)}. Your record is clean.", kind="bounty")

    def pray(self):
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        if "shrine" not in self.loc()["buildings"]:
            return self._fail("There is no shrine here.")
        p = self.p
        if self.day - p["last_prayer_day"] < 30:
            return self._fail("The shrine is quiet; you prayed recently.")
        p["last_prayer_day"] = self.day
        self._run_days(1)
        p["deviation"] = max(0.0, p["deviation"] - 3)
        return self._finish(True, "You light incense and sit in silence. Your mind settles (deviation -3%).", kind="pray")

    def study(self):
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        loc = self.loc()
        b = "grand_library" if "grand_library" in loc["buildings"] else "library" if "library" in loc["buildings"] else None
        if not b:
            return self._fail("There is no library here.")
        cost = int(40 * LIVING_SCALE * TIERS[loc["tier"]]["mult"] * (2 if b == "grand_library" else 1) * 1.8 ** self.p["realm"])
        if self.p["money"] < cost:
            return self._fail(f"Access costs {rules.money_str(cost)}.")
        self.p["money"] -= cost
        mult = 2.5 if b == "grand_library" else 1.5
        self._add_stat_xp("spirit", mult * 5)
        self._add_stat_xp("will", mult * 3)
        n = self._run_days(5)
        return self._finish(True, f"{n} days among scrolls sharpen your spirit and will ({rules.money_str(cost)}).", kind="study")

    def arena(self, target=None):
        if "arena" not in self.loc()["buildings"]:
            return self._fail("There is no arena here.")
        cand = [self.npc(i) for i in self.loc()["residents"] if self.npc(i) and self.npc(i)["is_alive"] and self.npc(i)["type"] == "martial"]
        if target:
            return self.duel(target)
        if not cand:
            return self._fail("No fighters are looking for a bout.")
        return self.duel(self.rng.choice(cand)["id"])

    def join_sect(self):
        loc, p = self.loc(), self.p
        sid = loc.get("sect_influence")
        if not ({"sect_branch", "sect_headquarters"} & set(loc["buildings"])) or not sid:
            return self._fail("There is no sect hall here to petition.")
        if p["sect"]:
            return self._fail("You already belong to a sect.")
        if p["sect_aff"].get(sid, 0) < 0:
            return self._fail("They do not trust you.")
        p["sect"] = sid
        p["sect_rank"], p["sect_pts"] = 0, 0
        self._expose(8, witnesses=2)
        p["sect_aff"][sid] = p["sect_aff"].get(sid, 0) + 20
        sect = self.w["sects"][sid]
        for oid, rel in sect["relations"].items():
            if rel in ("war", "rival"):
                p["sect_aff"][oid] = p["sect_aff"].get(oid, 0) - 15
        return self._finish(True, f"You are accepted into the {sect['name']} as an outer disciple.", kind="join_sect", sect=sid)

    def leave_sect(self):
        p = self.p
        if not p["sect"]:
            return self._fail("You belong to no sect.")
        sid, p["sect"] = p["sect"], None
        p["sect_rank"], p["sect_pts"] = 0, 0
        p["sect_aff"][sid] = p["sect_aff"].get(sid, 0) - 30
        self._deed("sin", 4)
        return self._finish(True, "You leave your sect and with it your rank and standing. Many will not forget it.", kind="leave_sect")

    # ------------------------------------------------------------ quests
    def _quest_line(self, q):
        objs = "; ".join(o["label"] + (" ✔" if self._obj_done(o) else "") for o in q["objectives"])
        r = q["reward"]
        return f"[{q['id']}] {q['story']} Objective: {objs}. Reward: {rules.money_str(r.get('money', 0))}{', ' + str(r['pts']) + ' sect points' if r.get('pts') else ''}. Due: day {q['deadline_day']}."

    def _obj_done(self, o):
        if o["kind"] == "group_dead":
            g = self.w["groups"][o["target"]]
            return all((not self.w["npcs"][i]["is_alive"]) or self.w["npcs"][i].get("fled") for i in g["members"])
        if o["kind"] == "npc_dead":
            return not self.w["npcs"][o["target"]]["is_alive"]
        if o["kind"] == "has_item":
            return sum(n for i, n in self.p["inventory"].items() if self.item(i)["kind"] == o["item_kind"]) >= o["n"]
        if o["kind"] == "has_part":
            return sum(n for i, n in self.p["inventory"].items() if self._is_part(self.item(i), o)) >= o["n"]
        return bool(o.get("done"))

    @staticmethod
    def _is_part(it, o):
        return it["kind"] == "material" and it.get("species") == o["species"] and it.get("part") == o["part"]

    def _make_quest(self, giver, kinds=None):
        rng, p, w = self.rng, self.p, self.w
        loc = self.loc()
        kind = rng.choice(kinds or ["hunt", "fetch", "deliver", "pelts", "camp"])
        scale = rules.income_scale(p["realm"])
        q = {"id": gen.new_id(w, "qst"), "kind": kind, "giver": giver["id"], "giver_loc": loc["id"], "objectives": [], "reward": {},
             "deadline_day": self.day + rng.randint(25, 60), "on_fail": {"affinity": -10}, "state": "offered", "story": ""}
        if kind == "hunt":
            ang = rng.uniform(0, 6.283)
            r = rng.uniform(15, 50)
            site = gen.make_location(w, rng, max(3, min(WORLD_SIZE - 3, loc["x"] + r * math.cos(ang))),
                                     max(3, min(WORLD_SIZE - 3, loc["y"] + r * math.sin(ang))), 0, kind=rng.choice(WILD_KINDS))
            sl = w["locations"][site]
            sl["generated"] = True
            nid = gen.gen_npc(w, rng, "bandit", site, sl["allegiance"], realm=rng.randint(0, p["realm"]), layer=rng.randint(0, 2), hostile=True, now_day=self.day, title="outlaw")
            sl["residents"].append(nid)
            q["site"] = site
            q["objectives"] = [{"kind": "npc_dead", "target": nid, "label": f"Slay the outlaw {w['npcs'][nid]['name']} at {sl['name']}"}]
            q["reward"] = {"money": int(QUEST_PAY["hunt"] * scale * rng.uniform(0.8, 1.3))}
            q["story"] = f"{giver['name']} wants an outlaw dealt with."
        elif kind == "camp":
            ang, r = rng.uniform(0, 6.283), rng.uniform(15, 50)
            site = gen.make_location(w, rng, max(3, min(WORLD_SIZE - 3, loc["x"] + r * math.cos(ang))),
                                     max(3, min(WORLD_SIZE - 3, loc["y"] + r * math.sin(ang))), 0, kind="bandit camp")
            sl = w["locations"][site]
            sl["generated"] = True
            size = rng.randint(3, 5)
            gid = gen.gen_group(w, rng, site, sl["allegiance"], size, rng.randint(0, p["realm"]), kind="camp", home=True, now_day=self.day)
            sl["residents"] = list(w["groups"][gid]["members"])
            q["site"] = site
            q["objectives"] = [{"kind": "group_dead", "target": gid, "label": f"Clear out the {w['groups'][gid]['name']} at {sl['name']}"}]
            q["reward"] = {"money": int(QUEST_PAY["camp"] * scale * size / 3 * rng.uniform(0.9, 1.3))}
            q["story"] = f"{giver['name']} wants a bandit camp cleared."
        elif kind == "pelts":
            sp = gen.pick_beast(rng, p["realm"])
            part = rng.choice([x for x in BEASTS[sp]["parts"] if x != "core"])
            n = rng.randint(1, 3)
            q["objectives"] = [{"kind": "has_part", "species": sp, "part": part, "n": n, "label": f"Bring {n} {sp.title()} {PART_NAME[part]}"}]
            q["reward"] = {"money": int(QUEST_PAY["pelts"] * scale * n * rng.uniform(0.8, 1.3))}
            q["story"] = f"{giver['name']} needs beast materials."
        elif kind == "fetch":
            ik = rng.choice(["herb", "medicine"])
            n = rng.randint(2, 4) if ik == "herb" else 1
            q["objectives"] = [{"kind": "has_item", "item_kind": ik, "n": n, "label": f"Bring {n} {ik}{'s' if n > 1 else ''}"}]
            q["reward"] = {"money": int(QUEST_PAY["fetch" if ik == "medicine" else "fetch_herb"] * scale * n * rng.uniform(0.8, 1.3))}
            q["story"] = f"{giver['name']} needs supplies."
        else:
            near = sorted((l for l in w["locations"].values() if l["id"] != loc["id"] and math.hypot(l["x"] - loc["x"], l["y"] - loc["y"]) <= SHORT_ERRAND),
                          key=lambda l: math.hypot(l["x"] - loc["x"], l["y"] - loc["y"]))
            lid = None
            if near and self._prng("errand", giver["id"], self.day).random() < 0.4:
                lid = near[0]["id"]                                   # a short walk to the next place: the cheapest work there is
            if lid is None:
                lid = gen.make_stub_rumor(w, rng, loc["x"], loc["y"], set(p["known"]))
            if lid == loc["id"]:
                lid = gen.make_location(w, rng, min(WORLD_SIZE - 3, loc["x"] + 30), loc["y"], pick := gen.pick_tier(w, rng, loc["x"] + 30, loc["y"]))
            dest = w["locations"][lid]
            dist = math.hypot(dest["x"] - loc["x"], dest["y"] - loc["y"])
            q["target"] = lid
            q["objectives"] = [{"kind": "visit", "target": lid, "done": False, "label": f"Deliver the parcel to {dest['name']}"}]
            q["reward"] = {"money": int((QUEST_PAY["deliver"] + DELIVER_PER_UNIT * dist) * scale * rng.uniform(0.85, 1.2))}
            q["story"] = f"{giver['name']} needs a parcel carried" + (" a short way." if dist <= SHORT_ERRAND else ".")
        w.setdefault("quests", {})
        self.s["quests"][q["id"]] = q
        return q

    def board(self):
        loc = self.loc()
        if "job_board" not in loc["buildings"] and "mercenary_guild" not in loc["buildings"] and "sect_branch" not in loc["buildings"]:
            return self._fail("There is no job board here.")
        b = loc.get("board")
        if not b or self.day - b["day"] > 30:
            givers = [self.npc(i) for i in loc["residents"] if self.npc(i) and self.npc(i)["is_alive"] and not self._locked(self.npc(i)) and self.npc(i)["role"] in ("merchant", "elder", "magistrate", "innkeeper", "scholar", "farmer")]
            b = loc["board"] = {"day": self.day, "quests": []}
            for _ in range(3 if givers else 0):
                b["quests"].append(self._make_quest(self.rng.choice(givers))["id"])
        offers = [self.s["quests"][i] for i in b["quests"] if self.s["quests"][i]["state"] == "offered"]
        head = [("JOB BOARD", loc["name"])]
        return self._finish(True, rules.window(head, [("OFFERS", self._quest_lines(offers) or ["The board is bare."])], width=56), kind="board")

    def quest_accept(self, qid):
        q = self.s["quests"].get(qid)
        p = self.p
        if not q or q["state"] != "offered":
            return self._fail("No such open quest.")
        if sum(1 for x in self.s["quests"].values() if x["state"] == "accepted") >= 3:
            return self._fail("You are already carrying three tasks.")
        q["state"] = "accepted"
        extra = ""
        if q["kind"] in ("hunt", "camp"):
            p["known"].append(q["site"]) if q["site"] not in p["known"] else None
            extra = f" The lair ({self.w['locations'][q['site']]['name']}) is marked on your map."
        elif q["kind"] == "deliver":
            i = gen.gen_item(self.w, self.rng, 1, kind="package")
            q["package"] = i
            self._give(i, 1)
            if q["target"] not in p["known"]:
                p["known"].append(q["target"])
            extra = f" You are given a parcel; {self.w['locations'][q['target']]['name']} is marked on your map."
        return self._finish(True, f"Quest accepted: {self._quest_line(q)}{extra}", kind="quest_accept")

    def _quest_table(self, qs):
        rows = []
        for q in qs:
            r = q["reward"]
            objs = "; ".join(o["label"] + (" ✔" if self._obj_done(o) else "") for o in q["objectives"])
            rows.append([q["id"], rules.money_str(r.get("money", 0)) + (f" +{r['pts']} pts" if r.get("pts") else ""), q["deadline_day"], objs, q["story"]])
        return rules.table(["ID", "Reward", "Due", "Task", "From"], rows, right=(2,)) if rows else ""

    def _quest_log_text(self):
        return self._quest_table([q for q in self.s["quests"].values() if q["state"] == "accepted"])

    def _quest_lines(self, qs, wrap=52):
        lines = []
        for q in qs:
            r = q["reward"]
            lines.append(f"{q['id']}  {rules.money_str(r.get('money', 0))}" + (f" +{r['pts']} pts" if r.get("pts") else "") + f" · due day {q['deadline_day']}")
            for o in q["objectives"]:
                lines += rules.wrap(o["label"] + (" ✔" if self._obj_done(o) else ""), wrap, 4)
            lines += rules.wrap("From: " + q["story"], wrap, 4)
        return lines

    def quest_log(self):
        return self._finish(True, self._quest_window_text(), kind="quest_log")

    def _quest_window_text(self, width=56):
        qs = [q for q in self.s["quests"].values() if q["state"] == "accepted"]
        return rules.window([("QUEST LOG", f"{len(qs)} active")], [("ACTIVE", self._quest_lines(qs, width - 4) or ["No active quests."])], width=width)

    def _check_quests(self):
        for q in self.s["quests"].values():
            if q["state"] == "accepted" and all(self._obj_done(o) for o in q["objectives"]) and not q.get("notified"):
                q["notified"] = True
                self._note(f"✔ Quest objectives complete ({q['id']}): return to the giver to claim the reward.")

    def quest_turn_in(self, qid):
        q = self.s["quests"].get(qid)
        p = self.p
        if not q or q["state"] != "accepted":
            return self._fail("No such active quest.")
        if p["loc"] != q["giver_loc"]:
            return self._fail(f"Return to {self.w['locations'][q['giver_loc']]['name']} to turn it in.")
        if not all(self._obj_done(o) for o in q["objectives"]):
            return self._fail("The objectives are not done yet.")
        for o in q["objectives"]:
            if o["kind"] == "has_item":
                left = o["n"]
                for i in [i for i in list(p["inventory"]) if self.item(i)["kind"] == o["item_kind"]]:
                    take = min(left, p["inventory"].get(i, 0))
                    self._remove_item(i, take)
                    left -= take
                    if left <= 0:
                        break
            if o["kind"] == "has_part":
                left = o["n"]
                for i in [i for i in list(p["inventory"]) if self._is_part(self.item(i), o)]:
                    take = min(left, p["inventory"].get(i, 0))
                    self._remove_item(i, take)
                    left -= take
                    if left <= 0:
                        break
        if q.get("package") and q["package"] in p["inventory"]:
            self._remove_item(q["package"], 1)
        p["money"] += q["reward"]["money"]
        g = self.npc(q["giver"])
        if g and g["is_alive"]:
            g["affinity"] = min(100, g["affinity"] + 10)
            if g.get("sect"):
                p["sect_aff"][g["sect"]] = p["sect_aff"].get(g["sect"], 0) + 5
        q["state"] = "done"
        self._deed("virtue", 2 + (2 if q["kind"] in ("camp", "hunt") else 0))
        extra = self._sect_credit(q) if q.get("sect") and p["sect"] == q["sect"] else ""
        return self._finish(True, f"Quest complete! You receive {rules.money_str(q['reward']['money'])}." + extra, kind="quest_done")

    def _expire_quests(self):
        for q in self.s["quests"].values():
            if q["state"] == "accepted" and self.day > q["deadline_day"]:
                q["state"] = "failed"
                g = self.npc(q["giver"])
                if g and g["is_alive"]:
                    g["affinity"] -= 10
                if q.get("package") and q["package"] in self.p["inventory"]:
                    self._remove_item(q["package"], 1)
                if q.get("sect") and self.p["sect"] == q["sect"]:
                    self.p["sect_pts"] = max(0, self.p.get("sect_pts", 0) - q["reward"].get("pts", 0) // 2)
                    self.p["sect_aff"][q["sect"]] = self.p["sect_aff"].get(q["sect"], 0) + q.get("on_fail", {}).get("sect", -5)
                self._note(f"✖ Quest {q['id']} has expired; your reputation suffers.")
            elif q["state"] == "offered" and self.day > q["deadline_day"]:
                q["state"] = "expired"
