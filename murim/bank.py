"""Bank and vault: safe money and safe things.
Coins in a bank cannot be lifted by cutpurses or taken by the watch; goods in a vault wait for you (and still rot). Rent is lazy:
nothing ticks daily, the debt is worked out when you come back."""
import random
from .data import *
from . import rules

BANK_FEE = 0.02             # taken from every deposit (at least 1 copper)
RENT_RATE = 0.0004          # of an entry's value, per day (about 1.2% a month)
RENT_MIN = 0.035            # copper per day for a cheap entry (about 1 copper a month)
FORFEIT = 0.5               # unpaid rent beyond this share of the goods' value and the vault sells them


class BankMixin:
    # ------------------------------------------------------------ money
    def _bank_total(self):
        return sum(self.p.get("bank", {}).values())

    def bank(self, action="", amount=None):
        p = self.p
        who = self._need_building("bank")
        if not who:
            return self._fail("There is no bank here.")
        if who is not True and self._locked(who):
            return self._fail("The banker will not deal with you.")
        acc = p.setdefault("bank", {})
        here = p["loc"]
        bal = acc.get(here, 0)
        action = (str(action) or "balance").strip().lower() or "balance"
        if action in ("balance", "bal"):
            others = ", ".join(f"{self.w['locations'][l]['name']} {rules.money_str(v)}" for l, v in acc.items() if l != here and v > 0)
            rows = [f"{'Here':<12}{rules.money_str(bal)}"]
            far = [f"  {self.w['locations'][l]['name']:<12}{rules.money_str(v)}" for l, v in acc.items() if l != here and v > 0]
            rows += (["Elsewhere:"] + far) if far else []
            rows.append(f"{'Deposit fee':<12}{BANK_FEE * 100:.0f}%")
            return self._finish(True, rules.window([("BANK", self.loc()["name"]), f"Purse {rules.money_str(p['money'])}"], [("ACCOUNTS", rows)], width=44), kind="bank")
        if action not in ("deposit", "withdraw"):
            return self._fail("bank [balance | deposit <copper|all> | withdraw <copper|all>]")
        pool = p["money"] if action == "deposit" else bal
        s = str(amount).strip().lower() if amount is not None else ""
        amt = pool if s == "all" else int(s) if s.isdigit() else 0
        if amt <= 0:
            return self._fail(f"How much? ({action} <copper> or all; you have {rules.money_str(pool)} to {action}.)")
        if amt > pool:
            return self._fail(f"You only have {rules.money_str(pool)} to {action}.")
        if action == "deposit":
            fee = max(1, int(amt * BANK_FEE))
            if amt <= fee:
                return self._fail("That is too little to be worth the clerk's ink.")
            p["money"] -= amt
            acc[here] = bal + amt - fee
            return self._finish(True, f"You deposit {rules.money_str(amt)}; the fee is {rules.money_str(fee)}. Your account here: {rules.money_str(acc[here])}.", kind="bank")
        wanted = p["bounty"] > 0 and self.loc()["tier"] >= 2
        if wanted or self._heat() >= 40:
            return self._fail("The banker's eyes flick to the notices on his wall. He will not release funds to someone the watch is looking for.")
        acc[here] = bal - amt
        p["money"] += amt
        return self._finish(True, f"You withdraw {rules.money_str(amt)}. Your account here: {rules.money_str(acc[here])}.", kind="bank")

    # ------------------------------------------------------------ goods
    def _vault_where(self):
        """('sect'|'bank', sect-or-None) if goods can be kept here, else (reason, None)."""
        loc, p = self.loc(), self.p
        sect = next((s for s in self.w["sects"].values() if s["hq"] == p["loc"]), None) if "vault" in loc["buildings"] else None
        if sect and p["sect"] == sect["id"]:
            return "sect", sect
        if "bank" in loc["buildings"]:
            who = self._need_building("bank")
            if who is not True and self._locked(who):
                return "refused", None
            return "bank", None
        if sect:
            return "closed", sect
        if p["loc"] == p.get("start_loc"):
            return "home", None                                          # no strongroom here: your own chest at home
        return None, None

    def _home_store(self):
        return self.p.setdefault("home_store", {})

    def _home_wealth(self):
        """What a thief would reckon the household is worth: the goods in the chest plus your purse."""
        goods = sum(self.item(i).get("value", 10) * e["qty"] for i, e in self._home_store().items())
        return goods + self.p["money"]

    def _home_check(self):
        """Lazy robbery roll for the days since you last looked in; returns a note ('' if nothing happened). Private dice, so it never disturbs the world's."""
        p = self.p
        last = p.get("home_checked", 0)
        p["home_checked"] = self.day
        store = self._home_store()
        days = self.day - last
        if days <= 0 or not store:
            return ""
        chance = rules.home_rob_chance(self._home_wealth(), days) * rules.home_guard_mult(p.get("pets", []), self.day)
        rr = random.Random(f"{self.s['seed']}:home:{last}:{self.day}")
        if rr.random() >= chance:
            return ""
        ids = list(store)
        taken = [i for i in ids if rr.random() < HOME_ROB_TAKE] or [rr.choice(ids)]
        names = [self.iname(self.item(i)) for i in taken]
        for i in taken:
            del store[i]
        p["home_robbed"] = p.get("home_robbed", 0) + 1
        return "✖ Your house was broken into while you were away: the thieves took " + ", ".join(names) + ". "

    def _home_line(self):
        """One line for `look` at your own village: the house, and the news if it was robbed."""
        if self.p["loc"] != self.p.get("start_loc"):
            return ""
        rob = self._home_check()
        return (rob + "\n" if rob else "") + "Your house is here (`vault` opens your chest)."

    def _vault_rent(self, e, it):
        if e.get("free"):
            return 0
        days = max(0, self.day - e["paid_to"])
        return int(days * max(RENT_MIN, RENT_RATE * it.get("value", 10) * e["qty"]))

    def _vault_sweep(self, store):
        """Goods whose rent ran past what they are worth are sold off; rotten goods are binned."""
        lost = []
        for iid, e in list(store.items()):
            it = self.item(iid)
            if it.get("shelf") and self._fresh(it) <= 0:
                lost.append(f"your {self.iname(it)} {self._rot_word(it)} in the vault")
                del store[iid]
            elif not e.get("free") and self._vault_rent(e, it) > FORFEIT * it.get("value", 10) * e["qty"]:
                lost.append(f"the vault sold your {self.iname(it)} to cover the rent")
                del store[iid]
        return lost

    def vault(self, action="", item="", qty=1):
        p = self.p
        kind, sect = self._vault_where()
        if kind is None:
            return self._fail("There is no vault or bank strongroom here.")
        if kind == "closed":
            return self._fail(f"The {sect['name']}'s vault is only for its own disciples.")
        if kind == "refused":
            return self._fail("The banker will not let you into the strongroom.")
        free = kind in ("sect", "home")
        home = kind == "home"
        store = self._home_store() if home else p.setdefault("vault", {}).setdefault(p["loc"], {})
        robbed = self._home_check() if home else ""
        lost = self._vault_sweep(store)
        note = robbed + (("✖ " + "; ".join(lost) + ". ") if lost else "")
        place = "chest at home" if home else "sect vault" if free else "strongroom"
        action = (str(action) or "list").strip().lower() or "list"
        if action in ("list", "ls"):
            rows = []
            for iid, e in store.items():
                it = self.item(iid)
                fresh = f", {self._fresh(it) * 100:.0f}% fresh" if it.get("shelf") else ""
                rent = self._vault_rent(e, it)
                rows.append(f"{iid} {self.iname(it)} x{e['qty']}{fresh}" + (f", rent owed {rules.money_str(rent)}" if rent else ""))
            elsewhere = [self.w["locations"][l]["name"] for l, s_ in p.get("vault", {}).items() if l != p["loc"] and s_]
            if not home and p.get("home_store"):
                elsewhere.append("your house")
            head = "Your chest at home (free; goods still spoil, and a thief may come, rarely)" if home else "Sect vault (free for disciples)" if free else f"Strongroom (rent about {RENT_RATE * 3000:.1f}% of value a month, minimum 1 copper)"
            return self._finish(True, note + head + ":\n" + ("\n".join(rows) if rows else "empty.")
                                + (f"\nYou also keep goods in: {', '.join(elsewhere)}." if elsewhere else ""), kind="vault")
        iid = str(item).strip().lower()
        n = max(1, int(qty or 1))
        if action == "store":
            if iid not in p["inventory"]:
                return self._fail(note + "You don't have that.")
            it = self.item(iid)
            if n > p["inventory"][iid]:
                return self._fail(note + f"You only have {p['inventory'][iid]}.")
            if iid in p["equipped"].values():
                return self._fail(note + "Unequip it first.")
            if it["kind"] == "package":
                return self._fail(note + "They will not hold a sealed parcel.")
            if it.get("stored_in"):
                return self._fail(note + "Take it out of its vial first.")
            if it["kind"] == "container" and any(self.item(o).get("stored_in") == iid for o in p["inventory"]):
                return self._fail(note + "Empty the vial first.")
            e = store.get(iid)
            if e:
                owed = self._vault_rent(e, it)
                if owed > p["money"]:
                    return self._fail(note + f"You owe {rules.money_str(owed)} in rent on the goods already here.")
                p["money"] -= owed
                e["qty"] += n
                e["paid_to"] = self.day
            else:
                store[iid] = {"qty": n, "since": self.day, "paid_to": self.day, "free": free}
            self._remove_item(iid, n)
            return self._finish(True, note + f"You leave {n} x {self.iname(it)} in the {place}.", kind="vault")
        if action in ("fetch", "take", "withdraw"):
            e = store.get(iid)
            if not e:
                return self._fail(note + "Nothing like that is stored here.")
            it = self.item(iid)
            n = min(n, e["qty"])
            owed = self._vault_rent(e, it)
            if owed > p["money"]:
                return self._fail(note + f"The rent owed is {rules.money_str(owed)}; you cannot pay.")
            p["money"] -= owed
            e["qty"] -= n
            e["paid_to"] = self.day
            if e["qty"] <= 0:
                del store[iid]
            self._give(iid, n)
            return self._finish(True, note + f"You collect {n} x {self.iname(it)}" + (f" and pay {rules.money_str(owed)} in rent" if owed else "") + ".", kind="vault")
        return self._fail("vault [list | store <id> [n] | fetch <id> [n]]")
