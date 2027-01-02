"""Item lore: what the character actually knows about pills and herbs.

Unidentified pills and herbs show only an appearance ("an amber pill"). Knowledge is per *kind of thing* (a healing pill, a
Frostlotus), is permanent, and has four levels: 0 unknown, 1 a hint, 2 general use, 3 hidden use too.
`identify` rolls the hidden Insight stat against the item's difficulty; shops and `appraise` give general use for sure.
Using an item teaches its general use (and exposes a hidden effect, if it had one).
"""
import random

from .data import *
from . import rules

PILL_COLORS = ["amber", "jade-green", "ash-grey", "vermilion", "pearl-white", "indigo", "black", "golden", "rust-brown", "violet", "sea-blue", "bone-white"]
SCENTS = ["sweet", "bitter", "smoky", "minty", "earthy", "sharp", "faintly floral", "metallic"]
HERB_LOOKS = ["pale-veined", "silver-leafed", "thorny", "red-stemmed", "feathery", "broad-leafed", "velvety", "bell-flowered", "dusky", "glossy",
              "curl-rooted", "moss-furred"]
HINTS = {
    "heal_hp": "it carries a faint warmth, the kind you'd press to a wound",
    "restore_qi": "it hums softly in your palm, as if something inside were stirring",
    "boost_meter": "holding it makes your meridians itch, as if they wanted to open",
    "cure_deviation": "it is cool and quiet to the touch, and your breathing slows",
    "extend_lifespan": "it feels dense and impossibly old, heavier than it should be",
    "grant_element": "it is restless in your palm, as if it wanted to be part of you",
    "teach_art": "it hums with something that feels like a lesson half remembered",
    "stat_xp": "it is heavy and bracing, the kind of thing meant to temper flesh or mind",
    "conceal": "strangely, it smells of nothing at all",
    "cure_status": "it smells sharp and clean, like something meant to draw a poison out",
    "herb": "it has the dry, resinous smell of something a physician would grind",
}
GENERAL = {
    "heal_hp": "a mending pill: it restores health",
    "restore_qi": "a qi-replenishing pill: it refills your qi",
    "boost_meter": "a meridian-opening pill: it speeds your cultivation",
    "cure_deviation": "a calming pill: it eases qi deviation",
    "extend_lifespan": "a longevity pill: it adds years to your life",
    "grant_element": "an elemental essence: whoever takes it may bind that element to their qi, at a risk",
    "teach_art": "a pill that carries an art: taking it teaches you what it holds",
    "stat_xp": "a tempering pill: it builds one stat",
    "conceal": "a breath-sealing pill: it hides you from those who hunt your kind of body",
    "cure_status": "an antidote pill: it clears poisons, burns and other afflictions",
    "herb": "a reagent herb: alchemists brew it into pills, and it works best fresh",
}
# hidden extras: (code, weight, text, applies to). "toxic" is a danger for the careless.
HIDDEN_PILL = [("calming", 30, "it also soothes the qi (a little deviation fades)"), ("vigor", 25, "it also stirs a little qi"),
               ("marrow", 20, "it also nudges your cultivation forward"), ("toxic", 25, "it carries a bitter toxin that hurts you if swallowed")]
HIDDEN_HERB = [("potent_brew", 100, "brewed into a pill, it makes the pill about 15% stronger")]
HIDDEN_P = 0.35
RARITY_LORE = {"common": 0, "uncommon": 3, "rare": 6, "legendary": 10}
HERB_LIES = ["a healing herb: chewed, it knits wounds", "a rare tonic herb: it restores your qi", "a longevity herb: it adds years to your life"]
LIE_EFFECTS = ["heal_hp", "extend_lifespan", "boost_meter", "restore_qi"]       # the stories sellers like to tell
RETRY_DAYS = 10
APPRAISE_COPPER = 100


class LoreMixin:
    # ------------------------------------------------------------ keys and entries
    def _lore_key(self, it):
        if it["kind"] == "medicine":
            return it["effect"] + (":" + it["stat"] if it.get("stat") else "")
        if it["kind"] == "herb":
            return "herb:" + it["name"]
        return None

    def _lore_entry(self, it):
        """World-level facts about this kind of thing: its look and its hidden use. Made once, from its own seeded dice."""
        key = self._lore_key(it)
        book = self.w.setdefault("lore", {})
        if key not in book:
            r = random.Random(f"{self.s.get('seed', 0)}:{key}")
            used = {e["look"] for e in book.values()}
            for _ in range(200):
                look = (f"{r.choice(PILL_COLORS)} pill" if it["kind"] == "medicine" else f"{r.choice(HERB_LOOKS)} herb")
                scent = r.choice(SCENTS)
                label = f"{look} ({scent})"
                if label not in used:
                    break
            table = HIDDEN_PILL if it["kind"] == "medicine" else HIDDEN_HERB
            hidden = None
            if it.get("effect") not in ("conceal",) and r.random() < HIDDEN_P:
                hidden = r.choices([h[0] for h in table], [h[1] for h in table])[0]
            book[key] = {"look": label, "hidden": hidden}
        return book[key]

    def _lore_level(self, it):
        key = self._lore_key(it)
        return 3 if key is None else self.p.setdefault("lore", {}).get(key, 0)

    def _learn_lore(self, it, level):
        key = self._lore_key(it)
        if key is None:
            return
        lore = self.p.setdefault("lore", {})
        before = lore.get(key, 0)
        lore[key] = max(before, level)
        claim = self.p.setdefault("claims", {}).get(key)
        if claim and before < 2 <= lore[key]:                    # the truth is out: was the seller honest?
            seller = self.npc(claim["npc"])
            real = it["effect"] if it["kind"] == "medicine" else "herb"
            del self.p["claims"][key]
            if seller:
                if claim["effect"] != real:
                    seller["affinity"] = max(-100, seller["affinity"] - 15)
                    self._note(f"✖ Now you know: {seller['name']} lied to you about it.")
                else:
                    seller["affinity"] = min(100, seller["affinity"] + 2)
                    self._note(f"{seller['name']} had told you the truth about it.")

    def iname(self, it):
        """The name the character can honestly use for an item."""
        it = self.item(it) if isinstance(it, str) else it
        if self._lore_level(it) >= 2:
            return it["name"]
        return "an unidentified " + self._lore_entry(it)["look"]

    def _hidden_text(self, it):
        code = self._lore_entry(it)["hidden"]
        for h in (HIDDEN_PILL + HIDDEN_HERB):
            if h[0] == code:
                return h[2]
        return None

    def _unknown_line(self, it):
        lvl = self._lore_level(it)
        key = "herb" if it["kind"] == "herb" else it["effect"]
        parts = []
        if lvl >= 1:
            parts.append(HINTS[key])
        c = self.p.setdefault("claims", {}).get(self._lore_key(it))
        if c and self.npc(c["npc"]):
            parts.append(f"{self.npc(c['npc'])['name']} said it was {c['text']}")
        parts.append(f"fresh {self._fresh(it) * 100:.0f}%" if it["kind"] == "herb" else f"potency {self._fresh(it) * 100:.0f}%")
        return "; ".join(parts)

    def _hidden_tag(self, it):
        return f"; secret: {self._hidden_text(it)}" if self._lore_level(it) >= 3 and self._lore_entry(it)["hidden"] else ""

    # ------------------------------------------------------------ difficulty and the roll
    def _lore_difficulty(self, it):
        return 6 + it["tier"] * 2.2 + RARITY_LORE[it["rarity"]]

    def _lore_skill(self):
        p = self.p
        known = sum(1 for v in p.get("lore", {}).values() if v >= 2)
        return p["insight"] + 0.3 * self.pd()["spirit"] + 0.5 * min(12, known)

    def identify(self, item_id):
        iid = str(item_id).strip()
        p = self.p
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        if iid not in p["inventory"]:
            return self._fail("You don't have that.")
        it = self.item(iid)
        if self._lore_key(it) is None:
            return self._fail("There is nothing mysterious about that.")
        key = self._lore_key(it)
        lvl = self._lore_level(it)
        if lvl >= 3 or (lvl >= 2 and not self._lore_entry(it)["hidden"] and p.get("lore_nohid", {}).get(key)):
            return self._fail("You already know all you can about it.")
        last = p.setdefault("lore_try", {}).get(key)
        if last is not None and self.day - last < RETRY_DAYS:
            return self._fail(f"You've studied it enough for now; try again in {RETRY_DAYS - (self.day - last)} day(s), or pay a herbalist or alchemist to `appraise` it.")
        p["lore_try"][key] = self.day
        L = self._lore_difficulty(it)
        roll = self.rng.uniform(0, 6)
        skill = self._lore_skill()
        margin = skill + roll - L
        self.rolls.append(f"Identify: Insight {p['insight']} + Spirit×0.3 + known-lore bonus = {skill:.1f}, +d6 {roll:.1f} = {skill + roll:.1f} vs difficulty {L:.1f} "
                          f"(6 + tier×2.2 + rarity) → margin {margin:+.1f}; hint at ≥-4, general use at ≥0, hidden use at ≥+5")
        name = self.iname(it)
        entry = self._lore_entry(it)
        hid = entry["hidden"]
        if margin >= 5 and lvl >= 2 and not hid:
            p.setdefault("lore_nohid", {})[key] = True
            text = f"You study it again at length and find nothing more to it."
        elif margin >= 5 and hid:
            self._learn_lore(it, 3)
            text = f"You work it out: it is {it['name']}, {GENERAL['herb' if it['kind'] == 'herb' else it['effect']]}. And more: {self._hidden_text(it)}."
        elif margin >= 0 and lvl < 2:
            self._learn_lore(it, 2)
            text = f"You work it out: it is {it['name']}, {GENERAL['herb' if it['kind'] == 'herb' else it['effect']]}."
        elif margin >= -4 and lvl < 1:
            self._learn_lore(it, 1)
            text = f"You can't be sure of it, but {HINTS['herb' if it['kind'] == 'herb' else it['effect']]}."
        else:
            text = f"You turn {name} over for hours, but cannot make anything more of it."
        self._run_days(1)
        return self._finish(True, text + " (1 day spent)", kind="identify", item=iid)

    def appraise(self, item_id):
        iid = str(item_id).strip()
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        if iid not in self.p["inventory"]:
            return self._fail("You don't have that.")
        it = self.item(iid)
        if self._lore_key(it) is None:
            return self._fail("There is nothing to appraise.")
        who = next((n for b in ("alchemist", "herbalist", "healer") if (n := self._need_building(b)) and n is not True), None) or \
            next((True for b in ("alchemist", "herbalist", "healer") if self._need_building(b) is True), None)
        if not who:
            return self._fail("You need an alchemist, herbalist or healer.")
        if who is not True and self._locked(who):
            return self._fail("They refuse to help you.")
        if self._lore_level(it) >= 2:
            return self._fail("You already know what it is.")
        cost = int(APPRAISE_COPPER * (1 + it["tier"]) * TIERS[self.loc()["tier"]]["mult"])
        if self.p["money"] < cost:
            return self._fail(f"An appraisal costs {rules.money_str(cost)}.")
        self.p["money"] -= cost
        self._learn_lore(it, 2)
        key = "herb" if it["kind"] == "herb" else it["effect"]
        return self._finish(True, f"The expert examines it and tells you: it is {it['name']}, {GENERAL[key]}. ({rules.money_str(cost)})", kind="appraise", item=iid)

    # ------------------------------------------------------------ using
    def _hidden_effect(self, it):
        """Apply a pill's hidden extra (if any). Returns the text to append, and teaches the hidden use."""
        h = self._lore_entry(it)["hidden"]
        if not h or it["kind"] != "medicine":
            return ""
        p, d = self.p, self.pd()
        if h == "calming":
            p["deviation"] = max(0.0, p["deviation"] - 4)
            t = "a little deviation fades"
        elif h == "vigor":
            p["qi"] = min(d["max_qi"], p["qi"] + int(0.15 * d["max_qi"]))
            t = "a little extra qi stirs"
        elif h == "marrow":
            p["meter"] = min(100.0, p["meter"] + 3)
            t = "your cultivation nudges forward"
        else:
            self._fx_add(p["fx"], "poison", it["tier"], d["max_hp"] * 0.25, "You")
            t = "a bitter toxin burns through you (you are poisoned)"
        self._learn_lore(it, 3)
        return f" Something else lurks in it: {t}."

    # ------------------------------------------------------------ shopkeepers: ask about stock
    def _lie_chance(self, n):
        lv = n["leanings"]
        return max(0.02, min(0.6, 0.05 + 0.35 * lv["greed"] / 100 - 0.15 * lv["righteousness"] / 100))

    def _pitch(self, n, it):
        """What this seller will say about this kind of thing: fixed once, so asking again can't reroll a lie into the truth."""
        key = self._lore_key(it)
        pid = f"{n['id']}:{key}"
        book = self.w.setdefault("pitches", {})
        if pid not in book:
            r = random.Random(f"{self.s.get('seed', 0)}:pitch:{pid}")
            real = it["effect"] if it["kind"] == "medicine" else "herb"
            lie = self._swindler(n) and r.random() < 0.6
            if not lie:
                claim = real
            elif it["kind"] == "herb":
                claim = "herb_lie"
            else:
                claim = r.choice([e for e in LIE_EFFECTS if e != real] or ["heal_hp"])
            book[pid] = {"lie": lie, "claim": claim, "text_i": r.randrange(len(HERB_LIES)), "tells_hidden": r.random() < 0.5}
        return book[pid]

    def shop_ask(self, target, item_id, bribe=0):
        p = self.p
        n = self._find_npc(target)
        if not n:
            return self._fail("There is nobody like that here.")
        sh = next((s for s in self._shops_here().values() if s["owner"] == n["id"]), None)
        if not sh:
            return self._fail(f"{n['name']} doesn't run a shop.")
        iid = str(item_id).strip()
        e = next((x for x in sh["stock"] if x["item"] == iid and x["qty"] > 0), None)
        if not e:
            return self._fail(f"{n['name']} has nothing like that on the shelf.")
        it = self.item(iid)
        if self._locked(n):
            return self._fail(f"{n['name']} wants nothing to do with you.")
        if self._lore_key(it) is None:
            return self._finish(True, f"[seller's word] {n['name']}: \"{it['description']}\"", kind="shop_ask", item=iid)
        if self._lore_level(it) >= 2:
            key = "herb" if it["kind"] == "herb" else it["effect"]
            return self._finish(True, f"You already know this one: {GENERAL[key]}.", kind="shop_ask", item=iid)
        from .social import GOOD
        price = int(e["price"] * GOOD.get(rules.attitude_state(self.attitude(n)), 1.0))
        if p["money"] < price:
            return self._finish(False, f"{n['name']} glances at your purse and waves you off: \"Come back when you can pay, and I'll tell you more.\"", kind="shop_ask", granted=False)
        bribe = max(0, min(int(bribe), p["money"]))
        att = self.attitude(n) + min(40, 10 * bribe / (50 * LIVING_SCALE * TIERS[max(1, self.loc()["tier"])]["mult"] * 1.8 ** p["realm"]) * n["leanings"]["greed"] / 50)
        p["money"] -= bribe
        if att < -20:
            return self._finish(False, f"{n['name']} looks you over and shrugs: \"Buy it or don't. I don't owe a stranger like you an explanation.\"", kind="shop_ask", granted=False)
        pitch = self._pitch(n, it)
        key = self._lore_key(it)
        real = it["effect"] if it["kind"] == "medicine" else "herb"
        if pitch["claim"] == "herb_lie":
            said = HERB_LIES[pitch["text_i"]]
        else:
            said = GENERAL[pitch["claim"]]
        text = f"[seller's word] {n['name']}: \"That's {said}.\""
        if not pitch["lie"] and pitch["tells_hidden"] and self._lore_entry(it)["hidden"]:
            text += f" He lowers his voice: \"Between us, {self._hidden_text(it)}.\""
        # can you read him? A good eye catches a lie; now and then it also doubts an honest man.
        today = pitch.setdefault("read", {})
        if today.get("day") != self.day:
            guile = 7 + 0.1 * n["leanings"]["greed"] + 2.5 * n["realm"]
            roll = self.rng.uniform(0, 6)
            skill = self._lore_skill() - 0.5 * sum(1 for v in p.get("lore", {}).values() if v >= 2) + roll
            noticed = skill >= guile + 3 if pitch["lie"] else self.rng.random() < 0.08
            today.update(day=self.day, noticed=noticed)
            self.rolls.append(f"Reading the seller: Insight {p['insight']} + Spirit×0.3 + d6 {roll:.1f} = {skill:.1f} vs his guile {guile:.1f}+3 (only a lie can be caught; an honest man is doubted 8% of the time) → {'uneasy' if noticed else 'nothing'}")
        if today.get("noticed"):
            text += " Something in his patter rings false."
        p.setdefault("claims", {})[key] = {"npc": n["id"], "effect": pitch["claim"] if pitch["claim"] != "herb_lie" else "herb_lie", "text": said.split(":")[0]}
        return self._finish(True, text, kind="shop_ask", item=iid)

    def _shop_desc(self, it):
        """A short description for a shop listing."""
        if it["kind"] in ("medicine", "herb"):
            if self._lore_level(it) >= 2:
                return " — " + GENERAL["herb" if it["kind"] == "herb" else it["effect"]]
            return ""
        if it["kind"] in ("manual", "container"):
            return " — " + it["description"]
        return ""
