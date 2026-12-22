"""Prices, haggling and swindlers.

Every item has a fair price *range* (wider for rarer things), one for buying from a shop (retail) and one for selling to it
(wholesale, 40% of retail). An honest shopkeeper asks and bids inside the range, leaning by greed and by how he feels about you.
A swindler asks above the range and bids below it. Both can be haggled: each side has a hidden limit (the lowest a seller will
accept, the highest a buyer will pay), your Insight, Spirit and standing move it, and patience runs out after three offers a day.
"""
import random

from .data import *
from . import rules

RANGE_W = {"common": 0.10, "uncommon": 0.15, "rare": 0.25, "legendary": 0.40}
WHOLESALE = 0.4
PATIENCE = 3


class TradeMixin:
    # ------------------------------------------------------------ the people
    def _swindler(self, n):
        """Some shopkeepers cheat. Fixed for each person; greedy, less righteous ones more often."""
        if "swindler" not in n:
            r = random.Random(f"{self.s.get('seed', 0)}:swin:{n['id']}")
            n["swindler"] = r.random() < min(0.5, self._lie_chance(n) * 1.5)
        return n["swindler"]

    def _rnd(self, *parts):
        return random.Random(":".join([str(self.s.get("seed", 0))] + [str(x) for x in parts])).random()

    # ------------------------------------------------------------ ranges
    def _cond(self, it):
        """Gear and perishables are worth less when worn or stale."""
        return self._dur_pct(it) * 0.6 + 0.4 if it.get("max_dur") else (self._fresh(it) if it.get("shelf") else 1.0)

    def _range(self, it, base):
        w = RANGE_W[it["rarity"]]
        return max(1, int(base * (1 - w))), max(2, int(base * (1 + w) + 0.999))

    def _retail_range(self, it, e=None):
        base = e["price"] if e else it["value"] * TIERS[max(1, self.loc()["tier"])]["mult"]
        return self._range(it, base * (1 if e else self._cond(it)))

    def _wholesale_range(self, it):
        return self._range(it, it["value"] * WHOLESALE * self._cond(it) * self._fence_mult(it))

    # ------------------------------------------------------------ opening quotes and limits
    def _ask0(self, n, it, e):
        """What this seller first asks for the item on his shelf."""
        lo, hi = self._retail_range(it, e)
        att = self.attitude(n)
        r = self._rnd("ask", n["id"], it["id"])
        if self._swindler(n):
            return int(hi * (1.12 + 0.40 * r) * (1 - 0.10 * max(0, att) / 100)) + 1
        u = max(0.15, min(0.95, 0.5 + 0.4 * (n["leanings"]["greed"] - 50) / 50 - 0.25 * att / 100 + 0.1 * (r - 0.5)))
        return int(lo + (hi - lo) * u)

    def _bid0(self, n, it):
        """What this shopkeeper first offers for your item."""
        lo, hi = self._wholesale_range(it)
        att = self.attitude(n)
        r = self._rnd("bid", n["id"], it["id"])
        if self._swindler(n):
            return max(1, int(lo * (0.45 + 0.40 * r)))
        v = max(0.05, min(0.85, 0.4 - 0.35 * (n["leanings"]["greed"] - 50) / 50 + 0.25 * att / 100 + 0.1 * (r - 0.5)))
        return max(1, int(lo + (hi - lo) * v))

    def _limit(self, n, lo, hi, selling):
        """The hidden limit: lowest he'll sell for, or highest he'll pay."""
        sw = self._swindler(n)
        f = (0.55 if sw else 0.10) if selling else (0.45 if sw else 0.90)
        return lo + (hi - lo) * f

    def _haggle_skill(self, n):
        return self.p["insight"] + 0.3 * self.pd()["spirit"] + self.attitude(n) / 10

    def _resolve(self, n):
        return 6 + n["leanings"]["greed"] / 10 + 2.5 * n["realm"] + (3 if self._swindler(n) else 0)

    # ------------------------------------------------------------ session state (per seller, item and day)
    def _session(self, n, it, selling_to_player, base_quote):
        book = self.w.setdefault("haggle", {})
        key = f"{n['id']}:{it['id']}:{'s' if selling_to_player else 'b'}"
        s = book.get(key)
        if not s or s["day"] != self.day:
            s = book[key] = {"day": self.day, "quote": base_quote, "patience": PATIENCE}
        return s

    def _shelf_entry(self, iid):
        for sh in self._shops_here().values():
            for e in sh["stock"]:
                if e["item"] == iid and e["qty"] > 0:
                    return sh, e
        return None, None

    def _open_owner(self):
        for sh in self._shops_here().values():
            o = self.npc(sh["owner"])
            if o and not self._locked(o):
                return o
        return None

    def _current_ask(self, n, it, e):
        return self._session(n, it, True, self._ask0(n, it, e))["quote"]

    def _current_bid(self, n, it):
        return self._session(n, it, False, self._bid0(n, it))["quote"]

    # ------------------------------------------------------------ the haggle command
    def haggle(self, item_id, offer):
        iid = str(item_id).strip()
        try:
            offer = int(offer)
        except (TypeError, ValueError):
            return self._fail("Name a price in copper, for example: haggle itm_0012 40.")
        if offer < 1:
            return self._fail("That is not a price.")
        if self.s["combat"]:
            return self._fail("Not while fighting.")
        p = self.p
        sh, e = self._shelf_entry(iid)
        if e:                                                           # you are buying
            n = self.npc(sh["owner"])
            if self._locked(n):
                return self._fail("The shop is shut to you.")
            return self._haggle(n, self.item(iid), iid, offer, True, e)
        if iid in p["inventory"]:                                       # you are selling
            n = self._open_owner()
            if not n:
                return self._fail("No open shop here will buy from you.")
            it = self.item(iid)
            if it["kind"] == "package" or iid in p["equipped"].values():
                return self._fail("You can't sell that (unequip it first).")
            refusal = self._fence_refusal(n, it)
            if refusal:
                return self._finish(False, refusal, kind="haggle", deal=False)
            return self._haggle(n, it, iid, offer, False, None)
        return self._fail("Nobody here has that, and you don't carry it.")

    def _haggle(self, n, it, iid, offer, buying, e):
        p = self.p
        name = self.iname(it)
        if buying:
            lo, hi = self._retail_range(it, e)
            quote0 = self._ask0(n, it, e)
        else:
            lo, hi = self._wholesale_range(it)
            quote0 = self._bid0(n, it)
        s = self._session(n, it, buying, quote0)
        quote = s["quote"]
        if s["patience"] <= 0:
            return self._finish(False, f"{n['name']} folds his arms: \"We're done haggling over {name} for today.\"", kind="haggle", deal=False)
        # the deal is already on the table
        if (buying and offer >= quote) or (not buying and offer <= quote):
            return self._settle(n, it, iid, quote, buying, e, f"{n['name']} doesn't argue: \"Done, at {rules.money_str(quote)}.\"")
        roll = self.rng.uniform(0, 6)
        skill = self._haggle_skill(n) + roll
        resolve = self._resolve(n)
        margin = skill - resolve
        span = hi - lo
        lim = self._limit(n, lo, hi, buying)
        if buying:
            lim = max(lo * (0.92 if not self._swindler(n) else 1.0), lim - margin * 0.03 * span)
        else:
            lim = min(hi * (1.05 if not self._swindler(n) else 1.0), lim + margin * 0.03 * span)
        self.rolls.append(f"Haggle: Insight {p['insight']} + Spirit×0.3 + standing/10 + d6 {roll:.1f} = {skill:.1f} vs his resolve {resolve:.1f} (6 + greed/10 + 2.5×realm"
                          f"{' + 3 for a cheat' if self._swindler(n) else ''}) → margin {margin:+.1f}, moving his limit by {margin * 3:+.0f}% of the range {lo}–{hi}; "
                          f"his limit is now {lim:.0f}; you offered {offer}")
        ok = offer >= lim if buying else offer <= lim
        if ok:
            return self._settle(n, it, iid, offer, buying, e, f"{n['name']} grimaces, then nods: \"All right. {rules.money_str(offer)}.\"")
        insult = offer < 0.6 * quote if buying else offer > 1.8 * quote
        s["patience"] -= 2 if insult else 1
        if insult:
            n["affinity"] = max(-100, n["affinity"] - 2)
        if buying:
            new = max(int(lim) + 1, int(quote - (quote - lim) * 0.45), offer + 1)
            s["quote"] = min(quote, new)
            line = f"{n['name']} {'scoffs at the offer' if insult else 'shakes his head'}: \"No. I can let it go for {rules.money_str(s['quote'])}, not a copper less.\""
        else:
            new = min(int(lim), int(quote + (lim - quote) * 0.45), offer - 1)
            s["quote"] = max(quote, new)
            line = f"{n['name']} {'laughs at the figure' if insult else 'shakes his head'}: \"No. {rules.money_str(s['quote'])} is the most I'll pay.\""
        if s["patience"] <= 0:
            line += " His patience is spent."
        return self._finish(False, line, kind="haggle", deal=False, quote=s["quote"])

    def _settle(self, n, it, iid, price, buying, e, line):
        p = self.p
        if buying:
            if p["money"] < price:
                return self._fail(f"{line} But you can't pay it ({rules.money_str(price)}).")
            if self.weight() + it["weight"] > self.pd()["carry"]:
                return self._fail("You can't carry that much.")
            p["money"] -= price
            e["qty"] -= 1
            self._give(iid, 1, fresh=True)
            return self._finish(True, f"{line} You take {self.iname(it)}.", kind="buy", item=iid, price=price)
        self._remove_item(iid, 1)
        p["money"] += price
        return self._finish(True, f"{line} You hand over {self.iname(it)}.", kind="sell", price=price)

    # ------------------------------------------------------------ for cards
    def _price_lines(self, it, iid):
        """What the character knows about an item's going price."""
        if self._lore_key(it) is not None and self._lore_level(it) < 2:
            return ["You can't judge its worth without knowing what it is."]
        lo, hi = self._retail_range(it)
        wl, wh = self._wholesale_range(it)
        out = [f"Going price: {rules.money_str(lo)}–{rules.money_str(hi)} to buy here; {rules.money_str(wl)}–{rules.money_str(wh)} if you sell"]
        sh, e = self._shelf_entry(iid)
        if e:
            lo2, hi2 = self._retail_range(it, e)
            ask = self._current_ask(self.npc(sh["owner"]), it, e)
            out[0] = f"Going price: {rules.money_str(lo2)}–{rules.money_str(hi2)} to buy here; {rules.money_str(wl)}–{rules.money_str(wh)} if you sell"
            out.append(f"Asking: {rules.money_str(ask)}")
        if it.get("stolen"):
            out.append("Stolen goods: honest shopkeepers pay less for it, and one who knows the owner will refuse it.")
        return out
