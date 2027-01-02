"""Combat, ambush, crimes and their consequences."""
import random

from .data import *
from . import rules, gen


class CombatMixin:
    # ------------------------------------------------------------ lookup
    def _find_npc(self, query, here=True):
        q = str(query).strip().lower()
        if q in self.w["npcs"]:
            return self.w["npcs"][q]
        pool = [self.npc(i) for i in self.loc()["residents"]] + [n for n in self.w["npcs"].values() if n.get("temp") and n["location"] == self.p["loc"]]
        pool = [n for n in pool if n and n["is_alive"]]
        hits = [n for n in pool if q in n["name"].lower() or q == self._role_shown(n) or q in self._role_shown(n)]
        return hits[0] if hits else None

    # ------------------------------------------------------------ combatants
    def _cb_player(self):
        p = self.p
        d = dict(self.pd())
        mv, body = self._passives()
        if mv or body:
            d["haste"] *= 1 + mv
            d["will"] *= 1 + mv * 0.5
            d["poise_total"] = d["poise_total"] + body
        wid = p["equipped"].get("weapon")
        cat, power = ("Fists", 0.0) if not wid else (self.item(wid)["category"], self.item(wid)["power"] * self._condition(self.item(wid)))
        con = CONSTITUTIONS[p["con"]]
        return dict(name=p["name"], d=d, weapon_power=power, cat=cat, mw=rules.mastery_frac(p["mastery"].get(cat, 0)),
                    elem=p["element"], me=rules.mastery_frac(p["mastery"].get(p["element"], 0)), realm=p["realm"],
                    elem_bonus=self._tech_bonus(), aff=p["affinity"], tech=None, tm=0.0,
                    crit_guard=self._armor_trait("crit_guard"), duck_bonus=self._armor_trait("duck"), stun_guard=self._armor_trait("stun_guard"), clumsy=WIELD_DAMAGE_LOSS * d.get("wield_over", 0.0), **self._guard_dict(), **self._weapon_extras())

    def _guard_dict(self):
        g, gid, key = self._guard()
        return dict(guard=g, guard_id=gid, guard_key=key, guard_name=self.item(gid)["name"] if gid else "",
                    gmast=rules.mastery_frac(self.p["mastery"].get(key, 0)) if key else 0.0)

    def _tech_bonus(self, elem=...):
        """Technique damage multiplier: affinity, plus a special constitution's own bonuses on top (capped)."""
        p = self.p
        con = CONSTITUTIONS[p["con"]]
        if elem is ...:
            elem = p["element"]
        m = rules.affinity_mult(p["affinity"], elem)
        if con.get("special"):
            if con["elem"] and con["elem"] == elem:
                m *= ELEM_MULT_CON
            m *= con.get("tech", 1.0)
            lo, hi = CON_CAP_SPECIAL
        else:
            lo, hi = CON_CAP_ORDINARY
        return max(lo, min(hi, m))

    def _tech_cost(self, elem=None):
        return max(1, int(rules.qi_cost(self.p["realm"]) * rules.affinity_cost(self.p["affinity"], elem or self.p["element"]) * (1 - self._armor_trait("qi_save"))))

    def _equip_npc(self, n):
        """People carry real gear: it sets how hard they hit and how tough they are, and it is what they drop."""
        if n["type"] == "beast" or "gear_items" in n:
            return
        rng = self.rng
        boss = n.get("notable") or n["role"] in ("elder", "hidden master", "guard captain", "magistrate")
        weights = [20, 35, 30, 15] if boss else [70, 25, 5, 0]
        tier = min(8, n["realm"] + 1)
        items = {}
        w = gen.gen_item(self.w, rng, tier, kind="weapon", rarity=rng.choices(RARITIES, weights)[0], category=n["weapon"])
        items["weapon"] = w
        n["gear"]["weapon_power"] = self.item(w)["power"]
        n["gear"]["armor"] = 0.0
        if boss or rng.random() < (0.7 if n["style"] in ("iron_body", "guard_drill", "orthodox_sword", "berserker") else 0.25):
            a = gen.gen_item(self.w, rng, tier, kind="armor", rarity=rng.choices(RARITIES, weights)[0])
            items["armor"] = a
            n["gear"]["armor"] = self.item(a)["poise_bonus"]
        n["gear_items"] = items

    def _gear_text(self, n):
        if n["type"] == "beast":
            return "fight with tooth and claw"
        self._equip_npc(n)
        gi = n["gear_items"]
        wp = self.item(gi["weapon"])
        return f"wield {wp['name']} (pow {wp['power']})" + (f", wear {self.item(gi['armor'])['name']} (poise+{self.item(gi['armor'])['poise_bonus']})" if "armor" in gi else ", unarmoured")

    def _cb_npc(self, n):
        self._equip_npc(n)
        d = rules.derived(n, armor=n["gear"]["armor"])
        m = min(0.95, 0.3 + 0.1 * n["layer"] + 0.02 * n["realm"])
        eb = 1.0
        if n.get("con"):                                              # a special body, the same bonuses the player's would give
            con = CONSTITUTIONS[n["con"]]
            eb = max(CON_CAP_SPECIAL[0], min(CON_CAP_SPECIAL[1], (ELEM_MULT_CON if con["elem"] and con["elem"] == n["element"] else 1.0) * con.get("tech", 1.0)))
        return dict(name=n["name"], d=d, weapon_power=n["gear"]["weapon_power"], cat=n["weapon"], mw=m,
                    elem=n["element"], elems=rules.usable_elements(n.get("elements") or [n["element"]]) if n["element"] else [], me=m, realm=n["realm"], elem_bonus=eb)

    def _sense_special(self, n):
        """One Insight roll per person: a strong reading hints that their body is not ordinary, never what it is."""
        con = n.get("con")
        if not con:
            return ""
        sensed = self.p.setdefault("sensed", {})
        if n["id"] not in sensed:
            roll = self._prng("sense", n["id"]).uniform(1, 6)
            skill = self._lore_skill() - 0.5 * min(12, sum(1 for v in self.p.get("lore", {}).values() if v >= 2))
            sensed[n["id"]] = skill + roll >= 14 + 4 * n["realm"]
            self.rolls.append(f"Sensing {n['name']}: Insight {self.p['insight']} + Spirit×0.3 + d6 {roll:.1f} = {skill + roll:.1f} vs {14 + 4 * n['realm']}")
        if not sensed[n["id"]]:
            return ""
        c = CONSTITUTIONS[con]
        return f" Something about them is not ordinary: {SENSE_HINTS[c['elem'] or c['align']]} clings to their qi."


    def _hit(self, a, b, kind, defending=False, coat=0.0, force_crit=False, gshare=1.0):
        rng = self.rng
        defending = defending and not a.get("ignore_guard")             # a war flail swings round a guard
        T = a.get("tech") if kind == "technique" else None
        fa, fb = a.get("fxm") or {}, b.get("fxm") or {}
        if T and T["ttype"] == "weapon":                                  # a weapon art is a physical blow, amplified; its tier adds raw power
            base = (rules.melee_stat(a["d"], a["cat"]) * 2 + a["weapon_power"] + coat + a.get("tpow", 0.0) * 0.5) * T["power_mult"] * (FORBIDDEN_MULT if T["forbidden"] else 1.0)
            base *= self._blade_elem(a, b)
            m = a["tm"]
            mit = b["d"]["poise_total"] * (1 - a.get("w_pierce", 0.0))
        elif kind == "technique":
            el = T["element"] if T else a["elem"]
            em = rules.elem_matchup(el, b["elem"]) * (a["tbonus"] if T else a["elem_bonus"]) * ELEM_DMG.get(el, 1.0)
            if el in ("Lightning", "Ice") and fb.get("soak", 1.0) > 1.0:
                em *= fb["soak"]                                          # a drenched target conducts and chills badly
            sc = (T.get("scales") if T else None) or ELEM_SCALES.get(el, ELEM_SCALES[None])
            stat = sum(wt * a["d"][k] for k, wt in sc.items())
            pw = (a.get("tpow", 0.0) if T else rules.tech_power(a["realm"])) * (T["power_mult"] if T else 1.0)
            base = (stat * 2.5 + pw) * em * (FORBIDDEN_MULT if T and T["forbidden"] else 1.0)
            m = a["tm"] if T else a["me"]
            mit = b["d"]["poise_total"] * (METAL_PIERCE if el == "Metal" else 1.0) if el in PHYSICAL_ELEMS else b["d"]["spirit"] * 0.6 + b["d"]["poise_total"] * 0.15
        else:
            base = (rules.melee_stat(a["d"], a["cat"]) * 2 + a["weapon_power"] + coat) * self._blade_elem(a, b)
            m = a["mw"]
            mit = b["d"]["poise_total"] * (1 - a.get("w_pierce", 0.0))
        lo, hi = rules.damage_range(base, m)
        raw = rng.uniform(lo, hi) * fa.get("dmg", 1.0) * (1 - a.get("clumsy", 0.0)) * a.get("gmul", 1.0)     # too heavy a load makes the swing clumsy
        if T:
            raw *= a.get("tfit", 1.0) * a.get("tmult", 1.0) * a.get("amult", 1.0) * a.get("bmul", 1.0)
        cc = (rules.crit_chance(a["d"]["will"], b["d"]["will"]) + (ICE_CRIT if (T and T["element"] == "Ice") or (not T and kind == "technique" and a.get("elem") == "Ice") else 0.0) + (a.get("w_crit", 0.0) if (kind == "attack" or (T and T["ttype"] == "weapon")) else 0.0)) * (1 - b.get("crit_guard", 0.0))
        cr = rng.random()
        crit = force_crit or cr < cc
        shown = raw
        if crit:
            raw *= 1.6
        dmg = rules.mitigate(raw, mit)
        keep = 1.0
        if defending:
            keep = 1 - gshare * (GUARD_REDUCE[0] + GUARD_REDUCE[1] * b.get("guard", 0.0))
            dmg = max(1, int(dmg * keep))
        info = dict(lo=lo, hi=hi, roll=shown, m=m, cc=cc, cr=cr, mit=mit, defending=defending, kind=kind, coat=coat, forced=force_crit, keep=keep)
        return dmg, crit, info

    @staticmethod
    def _blade_elem(a, b):
        """An awake elemental blade hits harder, and better or worse by the foe's own element; one that rejects you is dead weight."""
        f = a.get("w_reject", 1.0)
        if a.get("w_elem"):
            f *= ELEM_WEAPON_BONUS * rules.elem_matchup(a["w_elem"], b.get("elem"))
        return f

    def _fmt_hit(self, name, info, dmg, crit):
        crit_txt = "crit GUARANTEED (counter/stun) x1.6" if info["forced"] else (
            f"crit chance {info['cc'] * 100:.0f}%, rolled {info['cr'] * 100:.0f}{' = CRIT x1.6' if crit else ''}")
        return (f"{name} {info['kind']}{' (+' + format(info['coat'], '.0f') + ' qi coat)' if info['coat'] else ''}: damage range {info['lo']:.0f}–{info['hi']:.0f} "
                f"(mastery {info['m'] * 100:.0f}%) → rolled {info['roll']:.0f}; {crit_txt}; "
                f"− {info['mit']:.0f} {'spirit/poise' if info['kind'] == 'technique' else 'poise'} (min 1){(', halved by guard' if abs(info['keep'] - 0.5) < 1e-9 else f", guard keeps {info['keep'] * 100:.0f}%") if info['defending'] else ''} = {dmg}")

    def _wood_ward(self, c, T, P, lines, strong=False):
        """Wood arts wrap you in a ward (soaks damage for 3 rounds); a Wood support art also regrows you each round."""
        fit = P.get("tfit", 1.0)
        ward = int(P["d"]["max_hp"] * WARD_SHARE * (1 + 0.1 * T["tier"]) * fit * (1.5 if strong else 1.0))
        if ward > (c.get("ward") or {}).get("hp", 0):
            c["ward"] = {"hp": ward, "left": 3}
            lines.append(f"Living wood wraps you in a ward ({ward} damage).")
        if strong:
            c["regen"] = {"hp": max(1, int(P["d"]["max_hp"] * REGEN_SHARE * (1 + 0.1 * T["tier"]) * fit)), "left": 3}
            lines.append("New growth knits your wounds a little each round.")

    # ---- formation fields: laid with your turn, they last a few rounds
    def _set_field(self, c, T, P, lines):
        kind = T["formation"]
        pw = T["power_mult"] * (OVER_REALM_POWER if self._art_over(T) else 1.0) * P["tfit"] * (0.8 + 0.1 * T["tier"])
        f = {"kind": kind, "art": T["name"], "left": FIELD_ROUNDS, "element": T["element"], "tier": T["tier"], "pw": round(pw, 2)}
        if kind == "ward":
            f["cut"] = min(FIELD_MAX_CUT, FIELD_WARD_CUT * pw)
            lines.append(f"{T['name']} settles over you: blows against you are dulled by {f['cut'] * 100:.0f}% for {FIELD_ROUNDS} rounds.")
        elif kind == "focus":
            f["bonus"] = min(FIELD_MAX_FOCUS, FIELD_FOCUS * pw)
            lines.append(f"{T['name']} hums around you: your strikes and your companions' hit {f['bonus'] * 100:.0f}% harder for {FIELD_ROUNDS} rounds.")
        else:
            f["dmg"] = max(1, int(P["d"]["max_hp"] * FIELD_TRAP_SHARE * pw))
            lines.append(f"{T['name']} lays hidden lines around you: whoever strikes pays about {f['dmg']} damage, for {FIELD_ROUNDS} rounds.")
        c["field"] = f

    def _field_cut(self, c, dmg, lines):
        f = c.get("field")
        if f and f["kind"] == "ward" and dmg > 0:
            cut = min(dmg - 1, int(dmg * f["cut"])) if dmg > 1 else 0
            if cut > 0:
                lines.append(f"{f['art']} dulls the blow ({cut} turned aside).")
            return dmg - cut
        return dmg

    def _field_focus(self, c):
        f = c.get("field")
        return 1 + f["bonus"] if f and f["kind"] == "focus" else 1.0

    def _field_trap(self, c, n, E, lines):
        """An attacker walks into a trap field: it takes damage and may be afflicted. True if that kills it."""
        f = c.get("field")
        if not f or f["kind"] != "trap":
            return False
        n["hp"] -= f["dmg"]
        txt = ""
        st = ELEM_STATUS.get(f["element"]) or "stun"
        txt = self._fx_apply(c["fx_e"], st, f["tier"], FIELD_TRAP_CHANCE, f["dmg"], rules.tech_power(f["tier"] - 1), E["d"][STATUS_LIB[st]["res"]], n["name"], f["art"])
        lines.append(f"{n['name']} springs {f['art']} and takes {f['dmg']} damage." + (f" {txt}" if txt else ""))
        return n["hp"] <= 0

    def _field_tick(self, c, lines):
        f = c.get("field")
        if f:
            f["left"] -= 1
            if f["left"] <= 0:
                c.pop("field")
                lines.append(f"{f['art']} fades.")

    def _wood_tick(self, c, P, lines):
        rg = c.get("regen")
        if rg:
            self.p["hp"] = min(P["d"]["max_hp"], self.p["hp"] + rg["hp"])
            lines.append(f"Regrowth mends you (+{rg['hp']} HP).")
            rg["left"] -= 1
            if rg["left"] <= 0:
                c.pop("regen")
        wd = c.get("ward")
        if wd:
            wd["left"] -= 1
            if wd["left"] <= 0 or wd["hp"] <= 0:
                c.pop("ward")

    def _my_dpr(self, E, k=0.8):
        """Sustained damage per round you can deal to E: your weapon, or a slotted attack art (counting its wind-up and
        cooldown, with the weapon filling the cooldown rounds), whichever is better. Used only for estimates."""
        P = self._cb_player()
        phys = max(1.0, (rules.melee_stat(P["d"], P["cat"]) * 2 + P["weapon_power"]) * k - E["d"]["poise_total"])
        best, real_rng = phys, self.rng
        self.rng = random.Random(0)                                  # estimates must not disturb the game's dice
        try:
            for tid in self.p["slots"]:
                T = self.w["techniques"].get(tid)
                if not T or T["ttype"] not in ("strike", "weapon", "elemental") or (T["tier"] - 1) > self.p["realm"] + 1:
                    continue
                if T["ttype"] == "weapon" and P["cat"] != T["weapon"]:
                    continue
                P.update(tech=T, tbonus=self._tech_bonus(T["element"]), tm=self._tech_mastery(T), tpow=self._art_power(T), tfit=self._art_fit(T))
                _, _, info = self._hit(P, E, "technique")
                art = rules.mitigate((info["lo"] + info["hi"]) / 2 * P["tfit"] * (SWEEP_SINGLE if T.get("area") == "sweep" else 1.0), info["mit"])
                w, cd = T.get("windup", 0), T.get("cooldown", 0)
                if w:                                                # a heavy hitter keeps breaking the charge
                    blow = max(1.0, rules.melee_stat(E["d"], E["cat"]) * 2 + E["weapon_power"] - P["d"]["poise_total"])
                    keep = 0.8 if blow < WINDUP_INTERRUPT * self.pd()["max_hp"] else 0.15       # chance one charging round survives
                    art *= keep ** w
                best = max(best, (art * (1 + WINDUP_MULT * w) + phys * cd) / (w + 1 + cd))
        finally:
            self.rng = real_rng
        return best

    def _threat(self, n):
        P, E = self._cb_player(), self._cb_npc(n)
        e_atk = rules.melee_stat(E["d"], E["cat"]) * 2 + E["weapon_power"]
        ttk_p = n["hp"] / self._my_dpr(E)
        ttk_e = max(1, self.p["hp"]) / max(1.0, e_atk * 0.8 - P["d"]["poise_total"])
        r = ttk_e / max(0.01, ttk_p)
        return ("easy prey" if r > 2.5 else "favoured" if r > 1.2 else "an even match" if r > 0.8 else
                "dangerous" if r > 0.35 else "hopeless — they would crush you")

    def _band_text(self, n):
        g = self._group_of(n)
        if not g:
            return ""
        alive = self._group_alive(g)
        if len(alive) < 2:
            return ""
        S, parts = self._synergy(g, alive)
        lead = self.npc(g["leader"])
        return (f" Part of the {g['name']} ({len(alive)} fighters, leader {lead['name'] if lead['is_alive'] else 'dead'}, "
                f"synergy x{S:.2f}: {', '.join(parts) or 'none'}). Sweeping them aside: {self._raid_tag(g)}.")

    def _duck_odds(self, n):
        P, E = self._cb_player(), self._cb_npc(n)
        ch = rules.evasion_chance(P["d"]["haste"], P["d"]["will"], self.p["destiny"], E["d"]["haste"], E["d"]["will"], n.get("destiny", 10))
        return min(0.95, ch + P["duck_bonus"]) if P.get("duck_bonus") else ch

    @staticmethod
    def _qi_text(n):
        if n["type"] == "beast":
            return ""
        el = n.get("elements") or ([n["element"]] if n.get("element") else [])
        if not el:
            return ""
        return "their qi runs " + " and ".join(e.lower() for e in el) + "; "

    @staticmethod
    def _sp_tag(n):
        sp = rules.species_of(n)
        return "" if sp == "human" else SPECIES[sp]["name"].lower() + " "

    def assess(self, target):
        n = self._find_npc(target)
        if not n:
            return self._fail("No such person here.")
        if n.get("hidden") and not n.get("revealed"):
            if self.p["realm"] >= n["realm"] - 1:
                n["revealed"] = True
            else:
                return self._finish(True, f"{n['name']} ({n['cover']}): you cannot read them at all. Perhaps nothing, perhaps far more than you can measure.", kind="assess", npc=n["id"])
        return self._finish(True, f"{n['name']} ({self._sp_tag(n)}{n['role']}, {REALMS[n['realm']]} {LAYERS[n['layer']]}, {STYLES[n['style']]['name']}): "
                                  f"{self._qi_text(n)}they {self._gear_text(n)}. You judge a fight to be {self._threat(n)}. Your duck odds against them: about "
                                  f"{self._duck_odds(n) * 100:.0f}%." + self._sense_special(n) + self._band_text(n), kind="assess", npc=n["id"])

    # ------------------------------------------------------------ starting a fight
    def _ambushed_open(self, n):
        """You are jumped on the road. Your awareness against their stealth: spot them and the fight is even; miss them and they strike
        first (never lethal), may afflict you with their style's habit, and wear your armour. Private dice, so a world's sequence is unchanged."""
        p = self.p
        P, E = self._cb_player(), self._cb_npc(n)
        r = self._prng("ambushed", self.day, n["id"])
        ra, rb = r.uniform(0.8, 1.2), r.uniform(0.8, 1.2)
        mine0 = P["d"]["will"] * AMBUSHED_AWARE[0] + P["d"]["haste"] * AMBUSHED_AWARE[1]
        theirs0 = E["d"]["haste"] + E["d"]["will"]
        mine, theirs = mine0 * ra, theirs0 * rb
        spotted = mine > theirs
        self.rolls.append(f"Spot check: your Will×1.5 + Haste×0.5 = {mine0:.1f} × roll {ra:.2f} = {mine:.1f} vs their Haste + Will {theirs0:.1f} × roll {rb:.2f} = {theirs:.1f} → {'you see them coming' if spotted else 'they strike first'}")
        if spotted:
            return {"kind": "spotted", "damage": 0}, "You catch the movement a heartbeat early and meet them braced. "
        rate = min(1.0, 1.5 * E["d"]["total"] / P["d"]["total"])
        chunk = max(1, int(P["d"]["max_hp"] * AMBUSHED_STRIKE * rate))
        p["hp"] = max(1, p["hp"] - chunk)
        self.rolls.append(f"Their opening strike: {AMBUSHED_STRIKE * 100:.0f}% of your max HP {P['d']['max_hp']} × strength factor {rate:.2f} = {chunk} (it cannot kill)")
        text = f"{n['name']} springs from cover and strikes first for {chunk} damage before you can react! "
        st, ch = self._enemy_status(n, "attack")
        if st:
            fx = self._fx_apply(p["fx"], st, max(1, n["realm"] + 1), ch, chunk, rules.tech_power(max(0, n["realm"])), P["d"][STATUS_LIB[st]["res"]], "You", n["name"])
            if fx:
                text += fx + " "
        if p["equipped"].get("armor"):
            self._wear(p["equipped"]["armor"], AMBUSHED_WEAR)
        return {"kind": "ambushed", "damage": chunk}, text

    def _start_combat(self, npc_id, lethal=True, ambush_text="", disrupted=False, ambushed=False):
        n = self.npc(npc_id)
        E = self._cb_npc(n)
        self.s["combat"] = {"enemy": npc_id, "round": 0, "lethal": lethal, "e_qi": E["d"]["max_qi"], "fx_e": [], "cd": {}, "e_con": n.get("con")}
        if self.loc()["tier"] >= 1 and not n.get("temp"):
            self._expose(3, witnesses=2)
        if ambushed:
            opening, otext = self._ambushed_open(n)
            self.s["combat"]["opening"] = opening
            ambush_text += otext
        g = self._group_of(n) if lethal else None
        if g:
            rest = [m for m in self._group_alive(g) if m["id"] != npc_id]
            if rest:
                self.s["combat"]["group"], self.s["combat"]["disrupted"] = g["id"], disrupted
                ambush_text += f"{len(rest)} more of the {g['name']} stand behind them. "
        return f"{ambush_text}Combat begins with {n['name']} ({REALMS[n['realm']]}, {STYLES[n['style']]['name']}). They look {self._threat(n)}."

    def _spawn_fight(self, role, realm, label, lethal=True, ambush=False):
        if self.s["combat"]:
            return
        p = self.p
        realm = max(0, min(len(REALMS) - 1, realm))
        al, sid = gen.region_of(self.w, self.loc()["x"], self.loc()["y"])
        if role in BEASTS:
            nid = gen.gen_beast(self.w, self.rng, role, p["loc"], al, realm=realm, layer=self.rng.randint(0, 2), now_day=self.day)
        else:
            nid = gen.gen_npc(self.w, self.rng, role, p["loc"], al, realm=realm, layer=self.rng.randint(0, 2), hostile=True, now_day=self.day)
        self.w["npcs"][nid]["temp"] = True
        self._note(self._start_combat(nid, lethal, f"{label.capitalize()} attack! ", ambushed=ambush))

    def _spawn_ambusher(self, realm, label_bandit="bandits"):
        """A wilderness attacker: half the time bandits, half the time a beast that fits the terrain."""
        if self.rng.random() < 0.5:
            self._spawn_gang(realm, label_bandit, ambush=True)
        else:
            role = gen.pick_beast(self.rng, realm, self.loc()["kind"] if self.loc()["tier"] == 0 else None)
            self._spawn_fight(role, realm, f"a wild {role}", ambush=True)

    def _spawn_gang(self, realm, label, ambush=False):
        if self.s["combat"]:
            return
        p = self.p
        weights = [6, 3, 1, 0, 0] if p["realm"] == 0 else [3, 4, 2, 1, 0] if p["realm"] == 1 else [2, 3, 3, 2, 1]
        size = self.rng.choices([1, 2, 3, 4, 5], weights)[0]
        realm = max(0, min(len(REALMS) - 1, realm))
        if size == 1:
            return self._spawn_fight("bandit", realm, label, ambush=ambush)
        al, _ = gen.region_of(self.w, self.loc()["x"], self.loc()["y"])
        gid = gen.gen_group(self.w, self.rng, p["loc"], al, size, realm, kind="gang", temp=True, now_day=self.day)
        g = self.w["groups"][gid]
        alive = self._group_alive(g)
        est = self._raid_estimate(g, alive)
        cat = self._raid_category(est["frac"])
        if cat in ("crush", "rout"):
            self._note(f"{label.capitalize()}: a gang of {size} attacks! " + self._raid_resolve(g, alive, est, cat, ambush=True))
        else:
            self._note(self._start_combat(g["leader"], True, f"{label.capitalize()}: a gang of {size} attacks! ", ambushed=ambush))

    def _crime(self, n):
        p, loc = self.p, self.loc()
        T = max(1, loc["tier"])
        self._deed("sin", 2)
        n["is_hostile"], n["has_blacklisted_player"], n["affinity"] = True, True, -100
        n["memory"].append(f"Day {self.day}: the traveller {p['name']} attacked me.")
        if n.get("sect"):
            p["sect_aff"][n["sect"]] = p["sect_aff"].get(n["sect"], 0) - 30
            for oid, rel in self.w["sects"][n["sect"]]["relations"].items():
                if rel == "ally":
                    p["sect_aff"][oid] = p["sect_aff"].get(oid, 0) - 8
        p["fac_aff"][n["allegiance"]] = p["fac_aff"].get(n["allegiance"], 0) - 8
        for rid in loc["residents"]:
            r = self.npc(rid)
            if r and r["is_alive"] and r["id"] != n["id"]:
                r["affinity"] -= 10
        if loc["tier"] >= 2:
            mult = 2 if n["role"] in ("guard", "guard captain", "magistrate") else 1
            p["bounty"] += int(120 * FINE_SCALE * TIERS[T]["mult"] * REALM_INCOME ** n["realm"] * mult)
            self._note("The town watch has noted your crime (bounty raised).")

    # ------------------------------------------------------------ player commands
    def attack(self, target):
        if self.dead or self.s["combat"]:
            return self._fail("You are already fighting." if self.s["combat"] else "You are dead.")
        n = self._find_npc(target)
        if not n:
            return self._fail("No such person here.")
        if not n["is_hostile"] and n["type"] != "beast":
            self._crime(n)
        return self._finish(True, self._start_combat(n["id"]), kind="combat_start", npc=n["id"])

    def ambush(self, target):
        if self.dead or self.s["combat"]:
            return self._fail("You are already fighting." if self.s["combat"] else "You are dead.")
        n = self._find_npc(target)
        if not n:
            return self._fail("No such person here.")
        P, E = self._cb_player(), self._cb_npc(n)
        rm, ra = self.rng.uniform(0.8, 1.2), self.rng.uniform(0.8, 1.2)
        mine0 = (P["d"]["haste"] + P["d"]["will"]) * self._stealth_factor()
        aware0 = E["d"]["will"] * 1.5 + E["d"]["haste"] * 0.5
        mine, aware = mine0 * rm, aware0 * ra
        if not n["is_hostile"] and n["type"] != "beast":
            self._crime(n)
        ok = mine > aware
        self.rolls.append(f"Stealth: your Haste {P['d']['haste']:.0f} + Will {P['d']['will']:.0f} = {mine0:.1f} × roll {rm:.2f} = {mine:.1f} "
                          f"vs their awareness (Will×1.5 + Haste×0.5) {aware0:.1f} × roll {ra:.2f} = {aware:.1f} → {'unseen' if ok else 'noticed'}")
        text, chunk = "", 0
        if ok:
            dag = DAGGER_AMBUSH if self._dagger_in_hand() else 1.0
            chunk = int(E["d"]["max_hp"] * 0.4 * dag * min(1.0, 1.5 * P["d"]["total"] / E["d"]["total"]))
            n["hp"] = max(1, n["hp"] - max(1, chunk))
            self.rolls.append(f"Opening strike: 40% of their max HP {E['d']['max_hp']}{' × ' + format(dag, '.2f') + ' (dagger)' if dag > 1 else ''} × strength factor {min(1.0, 1.5 * P['d']['total'] / E['d']['total']):.2f} = {chunk}")
            text = (f"You slip out of sight and strike from behind{', your dagger finding the gap,' if dag > 1 else ''} for {chunk} damage before {n['name']} can react! ")
        else:
            text = f"{n['name']} senses you at the last moment. The ambush fails! "
        started = self._start_combat(n["id"], True, text + ("The band's formation is thrown into disorder. " if ok and n.get("group") else ""), disrupted=ok)
        if self.s["combat"]:
            self.s["combat"]["opening"] = {"kind": "you_ambush" if ok else "noticed", "damage": chunk if ok else 0}
        return self._finish(True, started, kind="ambush", success=ok, npc=n["id"])

    def duel(self, target):
        """Non-lethal sparring (used by the arena)."""
        n = self._find_npc(target)
        if not n:
            return self._fail("No such person here.")
        return self._finish(True, self._start_combat(n["id"], lethal=False, ambush_text="A friendly bout. "), kind="duel", npc=n["id"])

    # ------------------------------------------------------------ rounds
    def _enemy_action(self, n, E):
        st = STYLES[n["style"]]
        c = self.s["combat"]
        frac = n["hp"] / max(1, E["d"]["max_hp"])
        if st["flee"] > 0 and frac < st["flee"]:
            r = self.rng.random()
            if r < 0.6:
                self.rolls.append(f"{n['name']} morale: HP {frac * 100:.0f}% is under their {st['flee'] * 100:.0f}% breaking point; rolled {r * 100:.0f} (<60 = flees)")
                return "flee"
        cost = rules.qi_cost(n["realm"])
        if st["tech"] > 0 and c["e_qi"] >= cost and self.rng.random() < st["tech"]:
            return "technique"
        if self.rng.random() < st["defend"]:
            return "defend"
        return "attack"

    def fight(self, action="attack", item=None, infuse=False, dodge=False, tech=None):
        c = self.s["combat"]
        if self.dead:
            return self._fail("You are dead.")
        if not c:
            return self._fail("You are not in a fight.")
        p, rng = self.p, self.rng
        n = self.npc(c["enemy"])
        st = STYLES[n["style"]]
        P, E = self._cb_player(), self._cb_npc(n)
        c.setdefault("fx_e", [])
        c.setdefault("cd", {})
        p.setdefault("fx", [])
        P["fxm"], E["fxm"] = self._fx_mods(p["fx"]), self._fx_mods(c["fx_e"])
        for X in (P, E):
            if X["fxm"]["haste"] < 1.0 or X["fxm"]["will"] < 1.0 or X["fxm"]["poise"] < 1.0:
                X["d"] = dict(X["d"])
                X["d"]["haste"] *= X["fxm"]["haste"]
                X["d"]["will"] *= X["fxm"]["will"]
                X["d"]["poise_total"] *= X["fxm"]["poise"]
        S, hp_mult, s_parts = self._group_scale(n, c)
        if S > 1:
            E["d"] = dict(E["d"])
            E["d"]["might"] *= S
            E["d"]["melee_mult"] = S                                  # the other stats behind a dagger or sword blow scale too
            E["d"]["spirit"] *= S
            E["weapon_power"] *= S
        lines = []
        if S > 1 and not c.get("syn_shown") == S:
            c["syn_shown"] = S
            lines.append(f"[Band synergy x{S:.2f}: {', '.join(s_parts)}]")
        cost = max(1, int(rules.qi_cost(p["realm"]) * (1 - self._armor_trait("qi_save"))))
        ecost = rules.qi_cost(n["realm"])
        T = None
        ch = c.get("charge")
        if ch and action in ("flee", "item"):
            c.pop("charge")
            ch = None
            lines.append("Your gathered qi scatters.")
        if ch:                                              # a charge in progress carries on whatever else you say
            T = self._known_tech(ch["t"])
            if T:
                action, dodge, infuse, tech = "technique", False, False, ch["t"]
            else:
                c.pop("charge")
                ch = None
        guarded = False
        if action == "guard":
            if P.get("guard", 0.0) < GUARD_MIN:
                return self._fail("You have no guard to strike from behind: a shield, a Parrying Dagger or a broad blade would do.")
            action, guarded = "attack", True
            P["gmul"] = GUARD_STRIKE_MULT
        if action == "technique" and not ch:
            if tech:
                T = self._known_tech(tech)
                if not T or T["ttype"] not in ACTIVE_TYPES:
                    return self._fail("You don't know that art, or it is a passive one (slot it instead).")
            else:
                T = self._default_tech()
            if T and T["ttype"] == "weapon" and P["cat"] != T["weapon"]:
                return self._fail(f"The {T['name']} needs a {T['weapon'].lower()} in hand.")
        if action == "technique" and not ch and T and c["cd"].get(T["id"], 0) > 0:
            k = c["cd"][T["id"]]
            return self._fail(f"The {T['name']} is still cooling down ({k} more round{'s' if k > 1 else ''}). Use another action meanwhile.")
        tcost = self._tech_qi(T)
        if action == "technique" and P["fxm"]["shock"]:
            tcost = int(tcost * 1.5)
        is_support = bool(T and T["ttype"] == "support")
        P["tech"] = T
        if T:
            P["tbonus"] = self._tech_bonus(T["element"])
            P["tm"] = self._tech_mastery(T)
            P["tpow"] = self._art_power(T)
            P["tfit"] = self._art_fit(T)
        starting = bool(action == "technique" and not ch and T and T.get("windup", 0) > 0 and T["ttype"] in ("strike", "weapon"))
        releasing = bool(ch and ch["left"] <= 0)
        holding = bool(ch and ch["left"] > 0)
        if releasing:
            P["tmult"] = 1 + WINDUP_MULT * T.get("windup", 0)
        sweep = bool(T and T.get("area") == "sweep" and action == "technique")
        g_sw = self.w.get("groups", {}).get(c.get("group")) if c.get("group") else None
        others = [m for m in self._group_alive(g_sw) if m["id"] != n["id"]] if (sweep and g_sw) else []
        if sweep and not others:
            P["amult"] = SWEEP_SINGLE
        if action == "technique" and not ch and p["qi"] < tcost:
            return self._fail(f"Not enough qi for that art (need {tcost}, have {p['qi']}).")
        if action == "item" and (item not in p["inventory"] or self.item(item)["kind"] != "medicine"):
            return self._fail("You can't use that now.")
        if action == "tame":
            err = self._tame_check(n)
            if err:
                return self._fail(err)
            if item and item not in p["inventory"]:
                return self._fail("You are not carrying that.")
        if dodge and action not in ("attack", "technique"):
            return self._fail("Duck together with an attack or technique (e.g. 'a dodge').")
        if infuse and action == "attack" and P["fxm"]["shock"]:
            infuse = False
            lines.append("Shock scrambles your qi; you cannot coat your weapon.")
        if infuse and action == "attack" and c.get("coat", 0) <= 0:
            if p["qi"] < cost:
                return self._fail(f"Not enough qi to coat your weapon (need {cost}, have {p['qi']}).")
        c["round"] += 1
        if P["fxm"]["stun"]:
            action, dodge, infuse, is_support = "stunned", False, False, False
            lines.append("You are stunned and lose your action.")
            if c.pop("charge", None):
                lines.append("Your gathered qi is lost.")
            starting = releasing = holding = False
        elif starting:
            p["qi"] -= tcost
            c["charge"] = {"t": T["id"], "left": T["windup"]}
            action, holding = "charging", True
            lines.append(f"You draw a slow breath and begin gathering qi for the {T['name']}.")
        elif holding:
            action = "charging"
            lines.append(f"You keep gathering qi for the {T['name']}.")
        elif action == "technique" and T and T.get("cooldown", 0) > 0:
            c["cd"][T["id"]] = T["cooldown"] + 1
        # --- qi coat (lasts 3 rounds, paid once)
        if infuse and action == "attack" and c.get("coat", 0) <= 0:
            p["qi"] -= cost
            c["coat"], c["coat_bonus"] = 3, P["d"]["spirit"] * 1.0
            lines.append(f"You coat your weapon in qi (+{c['coat_bonus']:.0f} base damage for 3 rounds).")
        elif infuse and action != "attack":
            lines.append("(Qi coating only works with a physical attack.)")
        e_act = self._enemy_action(n, E)
        if E["fxm"]["stun"]:
            e_act = "stunned"
            lines.append(f"{n['name']} is reeling and cannot act.")
        if c.get("e_coat", 0) <= 0 and not E["fxm"]["shock"] and st.get("coat") and c["e_qi"] >= ecost and e_act == "attack" and rng.random() < st["coat"]:
            c["e_qi"] -= ecost
            c["e_coat"], c["e_coat_bonus"] = 3, E["d"]["spirit"] * 1.0
            lines.append(f"{n['name']}'s weapon glimmers with qi.")
        p_att, e_att = action in ("attack", "technique") and not is_support, e_act in ("attack", "technique")
        p_dodge = bool(dodge and p_att and e_att)
        if dodge and p_att and not e_att:
            lines.append(f"({n['name']} isn't attacking, so there is nothing to duck.)")
        e_dodge = (not p_dodge) and p_att and e_att and rng.random() < st.get("dodge", 0)
        outcome = None

        def off_strike(kind, hpm):
            """The off-hand weapon follows a plain blow with a lighter one; skill with paired weapons (Dual mastery) makes it count."""
            ow = self._offhand_weapon()
            if kind != "attack" or not ow:
                return []
            cond = self._condition(ow)
            ex = self._weapon_extras("offhand")
            ocat = ow["category"]
            PO = dict(P, weapon_power=ow["power"] * cond, cat=ocat, mw=rules.mastery_frac(p["mastery"].get(ocat, 0)), bmul=1.0, **ex)
            dm, cr, inf = self._hit(PO, E, "attack", defending=(e_act == "defend"))
            share = OFFHAND_SHARE_BASE + OFFHAND_SHARE_GAIN * rules.mastery_frac(p["mastery"].get("Dual", 0))
            got = max(1, int(dm * share / max(1.0, hpm)))
            n["hp"] -= got
            self.rolls.append(self._fmt_hit("Off-hand", inf, dm, cr) + f" (x{share:.2f} → {got})")
            out = [f"Your off-hand {ow['name']} follows for {got} damage{' (CRIT)' if cr else ''}."]
            if ex.get("w_fx") and n["hp"] > 0:
                st_, chc = ex["w_fx"]
                txt = self._fx_apply(c["fx_e"], st_, ex["w_tier"], chc, got, rules.tech_power(ex["w_tier"] - 1), E["d"][STATUS_LIB[st_]["res"]], n["name"], ex["w_name"])
                if txt:
                    out.append(txt)
            self._wear(p["equipped"]["offhand"], 2 if cr else 1)
            p["mastery"][ocat] = p["mastery"].get(ocat, 0) + 0.5
            p["mastery"]["Dual"] = p["mastery"].get("Dual", 0) + 1.0
            return out

        def chain_strike(kind, hpm):
            """A plain blow can chain into more, by your Haste and Destiny against theirs; each weapon kind chains its own way, each link less likely."""
            rule = CHAIN_RULES.get(P["cat"])
            if kind != "attack" or not rule:
                return []
            my_d, their_d = p["destiny"], n.get("destiny", 10)
            ch, out, links = rules.chain_chance(P["d"]["haste"], E["d"]["haste"], my_d, their_d), [], 0
            while links < rule["max"] and n["hp"] > 0:
                r = rng.random()
                self.rolls.append(f"Chain: Haste {P['d']['haste']:.0f} vs {E['d']['haste']:.0f}, Destiny {my_d} vs {their_d} → {ch * 100:.0f}% "
                                  f"(links so far {links}); rolled {r * 100:.0f} → {'CHAINS' if r < ch else 'ends'}")
                if r >= ch:
                    break
                links += 1
                dm, cr, inf = self._hit(P, E, "attack", defending=(e_act == "defend"))
                got = max(1, int(dm * rule["share"] / max(1.0, hpm)))
                n["hp"] -= got
                self.rolls.append(self._fmt_hit(f"Chain {links}", inf, dm, cr) + f" (x{rule['share']} → {got})")
                out.append(f"Chain strike {links}: {got} damage{' (CRIT)' if cr else ''}.")
                if P.get("w_fx") and n["hp"] > 0:
                    st_, chc = P["w_fx"]
                    txt = self._fx_apply(c["fx_e"], st_, P["w_tier"], chc, got, rules.tech_power(P["w_tier"] - 1), E["d"][STATUS_LIB[st_]["res"]], n["name"], P["w_name"])
                    if txt:
                        out.append(txt)
                if p["equipped"].get("weapon"):
                    self._wear(p["equipped"]["weapon"], 2 if cr else 1)
                p["mastery"][P["cat"]] = p["mastery"].get(P["cat"], 0) + 0.5
                ch *= rule["decay"]
            return out

        def p_strike(force=False):
            nonlocal outcome
            fx_lines = []
            kind = "technique" if action == "technique" else "attack"
            if releasing:
                if not c.get("charge"):
                    lines.append("Your charge was broken before it could land.")
                    return
                c.pop("charge")
                lines.append("The qi you gathered breaks loose!")
            elif kind == "technique":
                p["qi"] -= tcost
            cv = c.get("coat_bonus", 0.0) if (kind == "attack" and c.get("coat", 0) > 0) else 0.0
            P["bmul"] = 1.0
            el = (T["element"] if T else p["element"]) if kind == "technique" else None
            if el == "Blood":
                price = int(P["d"]["max_hp"] * BLOOD_PRICE)
                if p["hp"] > price + 1:
                    p["hp"] -= price
                    P["bmul"] *= BLOOD_PRICE_MULT
                    lines.append(f"You pay {price} HP in blood for the art.")
                    p["blood_spent"] = p.get("blood_spent", 0) + price
                    if T:
                        p["mastery"][T["id"]] = p["mastery"].get(T["id"], 0) + 0.5          # blood arts grow from blood spent
                else:
                    lines.append("You lack the blood to pay the price; the art comes out thin.")
                P["bmul"] *= 1 + BLOOD_FRENZY * max(0.0, 1 - p["hp"] / max(1, P["d"]["max_hp"])) * 0.8
                P["bmul"] *= 1 + min(0.4, BLOOD_BOIL * max(0, p["realm"] - n["realm"]))
                self.add_deviation(1.0)
                self._deed("sin", 0.3)
            elif el == "Dark" and c["round"] <= 1:
                P["bmul"] *= DARK_OPENING
                lines.append("You strike out of the dark.")
            if guarded:
                lines.append(f"You strike from behind your {P['guard_name']}.")
            dmg, crit, info = self._hit(P, E, kind, defending=(e_act == "defend"), coat=cv, force_crit=force)
            dealt = max(1, int(dmg / hp_mult)) if hp_mult > 1 else dmg
            dealt = max(1, int(dealt * self._field_focus(c)))
            n["hp"] -= dealt
            self.rolls.append(self._fmt_hit("You", info, dmg, crit) + (f" (band synergy: ÷{hp_mult:.2f} → {dealt})" if hp_mult > 1 else ""))
            key = (T["id"] if T else p["element"]) if kind == "technique" else P["cat"]
            p["mastery"][key] = p["mastery"].get(key, 0) + 1.0
            if kind == "technique" and T:
                if T["forbidden"]:
                    self.add_deviation(1.0 + 0.5 * T["tier"])
                    if T["align"] == "demonic":
                        self._deed("sin", 0.5)
                for ef in T.get("effects", []):
                    if n["hp"] > 0:
                        res = E["d"][STATUS_LIB[ef["status"]]["res"]]
                        txt = self._fx_apply(c["fx_e"], ef["status"], T["tier"], ef["chance"], dealt, P["tpow"] * P["tfit"], res, n["name"], T["name"])
                        if txt:
                            fx_lines.append(txt)
                            if ef["status"] == "poison":
                                p["mastery"][T["id"]] = p["mastery"].get(T["id"], 0) + 0.5     # venom arts grow from poisonings dealt
                            if ef["status"] == "shock":
                                c["e_coat"] = 0
            if kind == "attack" and P.get("w_fx") and n["hp"] > 0:
                st_, chc = P["w_fx"]
                txt = self._fx_apply(c["fx_e"], st_, P["w_tier"], chc, dealt, rules.tech_power(P["w_tier"] - 1), E["d"][STATUS_LIB[st_]["res"]], n["name"], P["w_name"])
                if txt:
                    fx_lines.append(txt)
            if kind == "attack" and p["equipped"].get("weapon"):
                self._wear(p["equipped"]["weapon"], (2 if crit else 1) * (0.5 if cv else 1))     # a qi coat spares the blade
            chain_lines = chain_strike(kind, hp_mult) if n["hp"] > 0 else []
            off_lines = off_strike(kind, hp_mult) if n["hp"] > 0 else []
            art = (T["name"] if T else f"{p['element']} palm") if kind == "technique" else None
            lines.append(f"You {'unleash the ' + art if kind == 'technique' else 'slash'} for {dealt} damage{' (CRIT)' if crit else ''}.")
            if el == "Blood" and dealt > 0:
                gain = max(1, int(dealt * BLOOD_LIFESTEAL))
                p["hp"] = min(P["d"]["max_hp"], p["hp"] + gain)
                lines.append(f"The blood you draw feeds you (+{gain} HP).")
            if el == "Wood" and T:
                self._wood_ward(c, T, P, lines)
            lines.extend(fx_lines)
            lines.extend(chain_lines)
            lines.extend(off_lines)
            if sweep and others:
                self._sweep_others(P, T, others, c, hp_mult, lines)
                if n["hp"] <= 0:
                    outcome = "win"
            if n["hp"] <= 0:
                outcome = "win"

        def e_strike(force=False):
            nonlocal outcome
            kind = e_act
            if kind == "technique":
                c["e_qi"] -= ecost
            cv = c.get("e_coat_bonus", 0.0) if (kind == "attack" and c.get("e_coat", 0) > 0) else 0.0
            if kind == "technique" and len(E.get("elems", ())) > 1:
                E["elem"] = rng.choice(E["elems"])                      # a body with several elements uses any of them
            pt = None if force else self._pet_target(c, n)
            if pt:                                                      # the blow goes for a companion instead
                PD = self._cb_pet(pt)
                dmg, crit, info = self._hit(E, PD, kind, coat=cv)
                self.rolls.append(self._fmt_hit(f"{n['name']} → {pt['name']}", info, dmg, crit))
                pt["hp"] -= dmg
                lines.append(f"{n['name']} turns on your {pt['name']} for {dmg} damage{' (CRIT)' if crit else ''}.")
                if pt["hp"] <= 0:
                    lines.append(self._pet_fall(pt, n, crit))
                return
            if kind == "attack" and not force and action != "stunned":
                sl = rules.slip_chance(P["d"]["haste"], E["d"]["haste"], p["destiny"], n.get("destiny", 10))
                rs = random.Random(f"{self.s['seed']}:slip:{self.day}:{n['id']}:{c['round']}:{p['hp']}:{n['hp']}:{len(self.rolls)}").random()   # private dice
                self.rolls.append(f"Slip: Haste {P['d']['haste']:.0f} vs {E['d']['haste']:.0f}, Destiny {p['destiny']} vs {n.get('destiny', 10)} → {sl * 100:.0f}%; "
                                  f"rolled {rs * 100:.0f} → {'SLIPPED' if rs < sl else 'no'}")
                if rs < sl:
                    lines.append(f"You slip past {n['name']}'s blow.")
                    return
            if not force and self._field_trap(c, n, E, lines):
                outcome = "win"
                return
            guarding = action == "defend" or guarded
            if kind == "attack" and guarding and not force and P.get("guard", 0.0) > 0 and not E.get("ignore_guard"):
                chp = rules.parry_chance(P["guard"], P["gmast"], P["d"]["poise_total"], rules.melee_stat(E["d"], E["cat"]))
                chp *= GUARD_STRIKE_SHARE if guarded else 1.0
                rp = rng.random()
                self.rolls.append(f"Parry: guard {P['guard']:.2f} × mastery × Poise vs their strength → {chp * 100:.0f}%; rolled {rp * 100:.0f} → {'PARRIED' if rp < chp else 'no parry'}")
                if rp < chp:
                    lines.append(f"You turn {n['name']}'s blow aside with your {P['guard_name']}!")
                    self._wear(P["guard_id"], 1)
                    p["mastery"][P["guard_key"]] = p["mastery"].get(P["guard_key"], 0) + 1.0
                    P2 = dict(P, gmul=1.0)
                    rd, rc, ri = self._hit(P2, E, "attack")
                    rd = max(1, int(rd * RIPOSTE_SHARE))
                    rd = max(1, int(rd / hp_mult)) if hp_mult > 1 else rd
                    n["hp"] -= rd
                    self.rolls.append(self._fmt_hit("Riposte", ri, rd, rc) + f" (×{RIPOSTE_SHARE})")
                    lines.append(f"Your riposte lands for {rd} damage.")
                    if n["hp"] <= 0:
                        outcome = "win"
                    return
            dmg, crit, info = self._hit(E, P, kind, defending=guarding, coat=cv, force_crit=force, gshare=GUARD_STRIKE_SHARE if guarded else 1.0)
            self.rolls.append(self._fmt_hit(n["name"], info, dmg, crit))
            if kind == "attack" and guarding and P.get("guard_id"):
                self._wear(P["guard_id"], 2 if crit else 1)
            if st.get("dirty") and c["round"] == 1:
                dmg = int(dmg * 1.5)
                lines.append(f"{n['name']} fights dirty!")
            dmg = self._field_cut(c, dmg, lines)
            wd = c.get("ward")
            if wd and wd["hp"] > 0:
                soak = min(dmg, wd["hp"])
                wd["hp"] -= soak
                dmg -= soak
                lines.append(f"Your ward of living wood soaks {soak} damage.")
            p["hp"] -= dmg
            if kind == "attack" and p["equipped"].get("armor"):
                self._wear(p["equipped"]["armor"], (2 if crit else 1) * (0.5 if action == "defend" else 1))
            lines.append(f"{n['name']} {'hurls a technique' if kind == 'technique' else 'hits you'} for {dmg} damage{' (CRIT)' if crit else ''}.")
            if kind == "attack" and not force and p["hp"] > 0 and action != "stunned":
                self._enemy_followups(n, E, P, c, guarding, GUARD_STRIKE_SHARE if guarded else 1.0, lines)
            if c.get("charge") and p["hp"] > 0 and (crit or dmg >= WINDUP_INTERRUPT * P["d"]["max_hp"]):
                c.pop("charge")
                lines.append("The blow breaks your concentration; the gathered qi is lost.")
            if p["hp"] > 0:
                sx, base_ch = self._enemy_status(n, kind, E.get("elem"))
                if sx:
                    tier = min(8, n["realm"] + 1)
                    txt = self._fx_apply(p["fx"], sx, tier, base_ch, dmg, rules.tech_power(tier - 1), P["d"][STATUS_LIB[sx]["res"]], "You", n["name"])
                    if txt:
                        lines.append(txt)
                        if sx == "shock":
                            c["coat"] = 0
                        if sx in ("stun", "freeze") and c.pop("charge", None):
                            lines.append("Your gathered qi is lost.")
            if p["hp"] <= 0:
                outcome = "lose"

        def duck(a, b, ad, bd, ha, hb):
            ch, r = rules.evasion_chance(a["d"]["haste"], a["d"]["will"], ad, b["d"]["haste"], b["d"]["will"], bd), rng.random()
            bonus = a.get("duck_bonus", 0.0)
            if bonus:
                ch = min(0.95, ch + bonus)
            self.rolls.append(f"Duck: evasion (Haste×0.6+Will×0.4) {ha} {a['d']['haste'] * 0.6 + a['d']['will'] * 0.4:.1f} vs {hb} {b['d']['haste'] * 0.6 + b['d']['will'] * 0.4:.1f}, "
                              f"luck (Destiny {ad} vs {bd}) → {ch * 100:.0f}% chance{f' (incl. armour +{bonus * 100:.0f}%)' if bonus else ''}; rolled {r * 100:.0f} → {'dodged' if r < ch else 'failed'}")
            return r < ch

        pd_, ed_ = p["destiny"], n.get("destiny", 10)
        if p_dodge:
            if duck(P, E, pd_, ed_, "you", n["name"]):
                lines.append(f"You duck under {n['name']}'s attack and slash upward in the same motion!")
                p_strike(force=True)
            else:
                lines.append("You duck too late and lose your footing!")
                e_strike(force=True)
                if not outcome:
                    sg = P.get("stun_guard", 0.0)
                    ru = rng.random() if sg else 1.0
                    if sg:
                        self.rolls.append(f"Armour: {sg * 100:.0f}% chance to keep your footing; rolled {ru * 100:.0f} → {'kept it' if ru < sg else 'stunned'}")
                    if ru < sg:
                        lines.append("The padding takes the worst of it; you keep your footing and strike back.")
                        p_strike()
                    else:
                        lines.append("Off-balance and stunned, you cannot strike back.")
        elif e_dodge:
            if duck(E, P, ed_, pd_, n["name"], "you"):
                lines.append(f"{n['name']} slips your attack and counters!")
                if action == "technique" and not releasing:
                    p["qi"] -= tcost
                c.pop("charge", None)
                e_strike(force=True)
            else:
                lines.append(f"{n['name']} dodges clumsily and is caught off-balance!")
                p_strike(force=True)
                if not outcome:
                    lines.append(f"{n['name']} is stunned and cannot answer.")
        else:
            ip, ie = P["d"]["haste"] * rng.uniform(0.9, 1.1), E["d"]["haste"] * rng.uniform(0.9, 1.1)
            p_first = ip >= ie
            self.rolls.append(f"Initiative (Haste ±10%): you {ip:.1f} vs {n['name']} {ie:.1f} → {'you act first' if p_first else 'they act first'}")
            for who in (["p", "e"] if p_first else ["e", "p"]):
                if outcome or self.dead:
                    break
                if who == "p":
                    if is_support and T.get("formation"):
                        p["qi"] -= tcost
                        self._set_field(c, T, P, lines)
                        p["mastery"][T["id"]] = p["mastery"].get(T["id"], 0) + 1.0
                    elif is_support:
                        p["qi"] -= tcost
                        spw = T["power_mult"] * (OVER_REALM_POWER if self._art_over(T) else 1.0) * P["tfit"] * SUPPORT_ELEM.get(T["element"], (None, 1.0))[1]
                        if T["effect"] == "regen":
                            self._wood_ward(c, T, P, lines, strong=True)
                        elif T["effect"] == "qi":
                            gain = int(P["d"]["max_qi"] * 0.22 * spw)
                            p["qi"] = min(P["d"]["max_qi"], p["qi"] + gain)
                            lines.append(f"{T['name']} steadies your breath (+{gain} qi).")
                        else:
                            heal = int(P["d"]["max_hp"] * 0.12 * spw * (1 + 0.08 * T["tier"]))
                            p["hp"] = min(P["d"]["max_hp"], p["hp"] + heal)
                            lines.append(f"{T['name']} mends you (+{heal} HP).")
                        cured = self._fx_clear(p["fx"], T["tier"])
                        if cured:
                            lines.append(f"It also draws out {cured} affliction{'s' if cured > 1 else ''}.")
                        p["mastery"][T["id"]] = p["mastery"].get(T["id"], 0) + 1.0
                    elif p_att:
                        p_strike()
                    elif action == "defend":
                        lines.append(f"You raise your {P['guard_name']} and brace behind it." if P.get("guard", 0.0) >= GUARD_MIN else "You brace yourself.")
                        p["qi"] = min(P["d"]["max_qi"], p["qi"] + max(1, P["d"]["max_qi"] // 20))
                    elif action == "flee":
                        ch, r = rules.flee_chance(P["d"]["will"], E["d"]["will"], P["d"]["haste"], E["d"]["haste"]), rng.random()
                        self.rolls.append(f"Flee: your Will {P['d']['will']:.0f}, Haste {P['d']['haste']:.0f} vs {E['d']['will']:.0f}, {E['d']['haste']:.0f} → {ch * 100:.0f}% chance; rolled {r * 100:.0f} → {'escaped' if r < ch else 'failed'}")
                        if r < ch:
                            outcome = "fled"
                        else:
                            lines.append("You try to flee but can't break away!")
                    elif action == "item":
                        lines.append(self._use_item_text(item))
                    elif action == "tame":
                        if self._tame_try(n, P, E, item, lines):
                            outcome = "tamed"
                else:
                    if e_act == "stunned":
                        pass
                    elif e_act == "flee":
                        outcome = "enemy_fled"
                    elif e_act == "defend":
                        lines.append(f"{n['name']} guards.")
                    else:
                        e_strike()
        if not outcome and not self.dead and action != "flee" and self.p.get("pets"):
            if self._pets_strike(c, n, E, e_act, hp_mult, lines):
                outcome = "win"
        if not outcome:
            ed, edrain, el_ = self._fx_round_end(c["fx_e"], n["name"], E["d"]["max_qi"])
            if ed:
                n["hp"] -= ed
            lines += el_
            c["e_qi"] = max(0, c["e_qi"] - edrain)
            if n["hp"] <= 0:
                outcome = "win"
            else:
                pdm, pdrain, pl_ = self._fx_round_end(p["fx"], "You", P["d"]["max_qi"])
                if pdm:
                    p["hp"] -= pdm
                lines += pl_
                p["qi"] = max(0, p["qi"] - pdrain)
                if p["hp"] <= 0:
                    outcome = "lose"
                else:
                    self._wood_tick(c, P, lines)
        if not outcome:
            self._field_tick(c, lines)
            self._tick_members(c, lines)
        if c.get("charge") and not releasing:
            c["charge"]["left"] -= 1
        for k in list(c["cd"]):
            c["cd"][k] -= 1
            if c["cd"][k] <= 0:
                del c["cd"][k]
        for k in ("coat", "e_coat"):
            if c.get(k, 0) > 0:
                c[k] -= 1
        text = " ".join(lines)
        if outcome == "win":
            self._pets_reward(c)
            text += " " + self._victory(n, c)
        elif outcome == "tamed":
            self.s["combat"] = None
            if n.get("group"):
                text += self._next_in_queue(c)
        elif outcome == "lose":
            text += " " + self._defeat(n, c)
        elif outcome == "fled":
            self.s["combat"] = None
            text += f" You escape {n['name']}'s reach."
            n["memory"].append(f"Day {self.day}: the player fled from me.")
            text += self._start_pursuit(n)
        elif outcome == "enemy_fled":
            self.s["combat"] = None
            text += f" {n['name']} breaks off and flees!"
            if n.get("group"):
                self._mark_fled(n)
                text += self._next_in_queue(c)
        if not self.s["combat"]:
            self._fx_settle()
        if not self.dead:
            self.clamp_vitals()
        aff = ""
        if self.s["combat"]:
            mine = ", ".join(f"{f['s']} T{f['t']}" for f in p["fx"])
            theirs = ", ".join(f"{f['s']} T{f['t']}" for f in self.s["combat"].get("fx_e", []))
            aff = (f" · you: {mine}" if mine else "") + (f" · {n['name']}: {theirs}" if theirs else "")
        status = f" [You {max(0, p['hp'])} HP · {n['name']} {max(0, n['hp'])} HP{aff}]" if self.s["combat"] else ""
        return self._finish(True, text + status, kind="combat_round", round=c["round"], player_hp=max(0, p["hp"]),
                            enemy_hp=max(0, n["hp"]), outcome=outcome)

    # ------------------------------------------------------------ enemy follow-ups
    def _enemy_dual(self, n):
        """Whether this fighter carries a second weapon (fixed by the world seed and the person, not by the fight)."""
        if n["type"] == "beast" or n["role"] not in ENEMY_DUAL_ROLES or n["weapon"] not in ENEMY_DUAL_CATS:
            return False
        return random.Random(f"{self.s['seed']}:dual:{n['id']}").random() < ENEMY_DUAL_P

    def _edice(self, n, c):
        """Private dice for what an enemy's blow does next, so the main sequence stays untouched."""
        return random.Random(f"{self.s['seed']}:echain:{self.day}:{n['id']}:{c['round']}:{self.p['hp']}:{n['hp']}:{len(self.rolls)}")

    def _enemy_followups(self, n, E, P, c, guarding, gshare, lines):
        """After a plain blow an enemy may chain more strikes (Haste and Destiny against yours, capped by its realm) and a dual wielder adds its second weapon."""
        p = self.p
        rule = CHAIN_RULES.get(E["cat"])
        dice = self._edice(n, c)
        if self._enemy_dual(n):
            Eo = dict(E, weapon_power=E["weapon_power"] * ENEMY_OFFHAND_POWER)
            dm, cr, inf = self._hit(Eo, P, "attack", defending=guarding, gshare=gshare)
            got = max(1, int(dm * OFFHAND_SHARE_BASE))
            p["hp"] -= got
            self.rolls.append(self._fmt_hit(f"{n['name']} (off-hand)", inf, dm, cr) + f" (x{OFFHAND_SHARE_BASE} → {got})")
            lines.append(f"{n['name']}'s second weapon follows for {got} damage{' (CRIT)' if cr else ''}.")
        if not rule or p["hp"] <= 0:
            return
        top = min(rule["max"], 1 + n["realm"])
        ch, links = rules.chain_chance(E["d"]["haste"], P["d"]["haste"], n.get("destiny", 10), p["destiny"]), 0
        while links < top and p["hp"] > 0:
            r = dice.random()
            self.rolls.append(f"{n['name']} chain: Haste {E['d']['haste']:.0f} vs {P['d']['haste']:.0f}, Destiny {n.get('destiny', 10)} vs {p['destiny']} → {ch * 100:.0f}% "
                              f"(links so far {links}, at most {top}); rolled {r * 100:.0f} → {'CHAINS' if r < ch else 'ends'}")
            if r >= ch:
                break
            links += 1
            dm, cr, inf = self._hit(E, P, "attack", defending=guarding, gshare=gshare)
            got = max(1, int(dm * rule["share"]))
            got = self._field_cut(c, got, lines)
            wd = c.get("ward")
            if wd and wd["hp"] > 0:
                soak = min(got, wd["hp"])
                wd["hp"] -= soak
                got -= soak
            p["hp"] -= got
            self.rolls.append(self._fmt_hit(f"{n['name']} chain {links}", inf, dm, cr) + f" (x{rule['share']} → {got})")
            lines.append(f"{n['name']} chains another strike for {got} damage{' (CRIT)' if cr else ''}.")
            ch *= rule["decay"]

    # ------------------------------------------------------------ sweep arts
    def _sweep_others(self, P, T, others, c, hp_mult, lines):
        """A sweep art hits every other living member of the band at full force; they keep their own afflictions."""
        hits, fell, hurt, afflicted, loot = [], [], 0, 0, 0
        fm = c.setdefault("fx_m", {})
        for m in others:
            Em = self._cb_npc(m)
            fl = fm.setdefault(m["id"], [])
            Em["fxm"] = self._fx_mods(fl)
            dmg, crit, info = self._hit(P, Em, "technique")
            dmg = max(1, int(dmg / hp_mult)) if hp_mult > 1 else dmg
            m["hp"] -= dmg
            hits.append(f"{m['name']} {dmg}" + (" (CRIT)" if crit else ""))
            self.rolls.append(self._fmt_hit(f"You (sweep, {m['name']})", info, dmg, crit))
            if m["hp"] > 0:
                for ef in T.get("effects", []):
                    res = Em["d"][STATUS_LIB[ef["status"]]["res"]]
                    if self._fx_apply(fl, ef["status"], T["tier"], ef["chance"], dmg, P["tpow"] * P["tfit"], res, m["name"], T["name"]):
                        afflicted += 1
            else:
                lt, _ = self._auto_kill(m)
                loot += lt
                fell.append(m["name"])
                fm.pop(m["id"], None)
        lines.append("The sweep tears through the rest of the band: " + ", ".join(hits) + ".")
        if afflicted:
            lines.append(f"{afflicted} affliction{'s' if afflicted > 1 else ''} take hold among them.")
        if fell:
            lines.append(f"{', '.join(fell)} fall{'s' if len(fell) == 1 else ''} (spoils {rules.money_str(loot)}).")
            self._check_quests()

    def _tick_members(self, c, lines):
        """Afflictions on band members waiting their turn keep running down (and can kill them)."""
        fm = c.get("fx_m")
        if not fm:
            return
        for mid, fl in list(fm.items()):
            m = self.npc(mid)
            if not m or not m["is_alive"] or m.get("fled") or not fl:
                fm.pop(mid, None)
                continue
            dm, _, _ = self._fx_round_end(fl, m["name"], 0)
            if dm:
                m["hp"] -= dm
            if m["hp"] <= 0:
                lt, _ = self._auto_kill(m)
                lines.append(f"{m['name']} succumbs to their afflictions (spoils {rules.money_str(lt)}).")
                fm.pop(mid, None)
                self._check_quests()
            elif not fl:
                fm.pop(mid, None)

    # ------------------------------------------------------------ ends
    def _victory(self, n, c):
        return self._victory_single(n, c) + self._next_in_queue(c)

    def _victory_single(self, n, c):
        p, rng = self.p, self.rng
        self.s["combat"] = None
        if not c["lethal"]:
            n["hp"] = rules.derived(n)["max_hp"]
            prize = int(PRIZE_BASE * rules.income_scale(n["realm"]))
            p["money"] += prize
            return f"You win the bout and earn {rules.money_str(prize)}." + (self._sect_promote() if c.get("trial") and c["trial"] == p["sect"] else "")
        n["is_alive"] = False
        n["hp"] = 0
        p["kills"] += 1
        self._count_kill(n)
        if n["type"] == "beast":
            got = gen.beast_drops(self.w, rng, n)
            core = self._beast_core(n)
            if core:
                got = list(got) + [core]
            meat = self._beast_meat(n)
            if meat:
                got = list(got) + [meat]
            for i in got:
                self._give(i, 1)
            self._check_quests()
            man = self._manual_drop(n)
            return (f"The {n['name']} falls. You harvest: " + ", ".join(self.iname(i) for i in got) + "."
                    + (f" It guarded a manual: {man}." if man else "") + (self._claim_cache(n) if n.get("guards_cache") else ""))
        loot = int(rng.uniform(0.5, 1.5) * LOOT_BASE * rules.income_scale(n["realm"]))
        p["money"] += loot
        msg = f"{n['name']} falls. You find {rules.money_str(loot)} on the body."
        boss = n.get("notable") or n["role"] in ("elder", "hidden master", "guard captain", "magistrate")
        for slot, chance in (("weapon", 1.0 if boss else 0.6), ("armor", 1.0 if boss else 0.4)):
            gi = n.get("gear_items", {}).get(slot)
            if gi and rng.random() < chance:
                it = self.item(gi)
                it["dur"] = max(1, round(it["max_dur"] * rng.uniform(0.4, 0.9)))      # battle-worn
                self._give(gi, 1)
                msg += f" You take their {it['name']} ({it['dur'] * 100 // it['max_dur']}% durability)."
        if boss or rng.random() < 0.25 + 0.15 * min(1, n["realm"]):
            kinds, wts = zip(*[(k, wt) for k, wt in STYLE_LOOT.get(n["style"], [("medicine", 1)]) if k not in ("weapon", "armor")] or [("medicine", 1)])
            kind = rng.choices(kinds, wts)[0]
            i = gen.gen_item(self.w, rng, min(8, n["realm"] + 1), kind=kind, rarity=rng.choices(RARITIES, [20, 35, 30, 15] if boss else RARITY_W)[0],
                             category=n["weapon"] if kind == "weapon" else None)
            self._give(i, 1)
            msg += f" You also take {self.iname(i)}."
        man = self._manual_drop(n)
        if man:
            msg += f" Tucked in their robes: {man}."
        if n.get("knows_con") and self._special():
            p["exposure"] = max(0.0, p.get("exposure", 0.0) - 10)
            self._deed("sin", 3)
        was_crime = not (n.get("temp") or n.get("war_raider") or n["role"] in ("bandit", "assassin"))
        if n.get("war_raider") and n.get("sect"):
            p["sect_aff"][n["sect"]] = p["sect_aff"].get(n["sect"], 0) - 5
        if was_crime:
            self._deed("sin", 6)
        elif n["role"] in ("bandit", "assassin") and n["type"] != "beast":
            self._deed("virtue", 0.6)
        if was_crime:
            p["bounty"] += int(300 * FINE_SCALE * REALM_INCOME ** n["realm"])
            if n.get("sect"):
                p["sect_aff"][n["sect"]] = p["sect_aff"].get(n["sect"], 0) - 30
            msg += " Murder does not stay quiet."
        sid = next((s["id"] for s in self.w["sects"].values() if s["leader"] == n["id"]), None)
        if sid:
            sect = self.w["sects"][sid]
            p["sect_aff"][sid] = -100
            p["fac_aff"][sect["allegiance"]] = p["fac_aff"].get(sect["allegiance"], 0) - 30
            self._succession(sect, cause="killed")
            self.w.setdefault("news", []).append(f"Day {self.day}: {n['name']}, leader of the {sect['name']}, was slain.")
            msg += f" The {sect['name']} will never forgive this."
        self._check_quests()
        return msg

    def _defeat(self, n, c):
        p = self.p
        if not c["lethal"]:
            p["hp"] = 1
            self.s["combat"] = None
            return "You are beaten, but the bout ends. You limp away with your pride bruised."
        chance = min(0.16, p["destiny"] * 0.008)
        eligible = self.day - p["fate_used_day"] > 365
        fr = self.rng.random()
        self.rolls.append(f"Fate (Destiny): {chance * 100:.0f}% chance to survive a killing blow{'' if eligible else ' — already used within a year'}; rolled {fr * 100:.0f}")
        if eligible and fr < chance:
            p["hp"] = 1
            p["fate_used_day"] = self.day
            self.s["combat"] = None
            n["memory"].append(f"Day {self.day}: the player barely escaped me.")
            return "Darkness takes you... but fate is not finished with you. You wake alive, barely, and alone."
        self.s["combat"] = None
        self._die(f"slain by {n['name']}")
        return "Your vision goes dark."
