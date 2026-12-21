"""The forge: the chatbot as dungeon master.

The engine rolls everything that has a number (kind, tier, rarity, stats, price). The chatbot may *write* the things that are only
words: names, descriptions, a one-line look for a person. It is offered a few "unwritten" cards at moments when something new
appears (arriving somewhere, meeting someone, finding a notable item), once each. What it writes is checked, then locked in for good.
Cards it skips keep their generated names.
"""
import json
import re

from .data import *

MAX_OFFERS = 3
NAME_MAX, TEXT_MAX = 40, 160
GEAR_KINDS = ("weapon", "armor", "manual", "container")          # their names are free; pills and herbs keep one name per kind
BAD_NAME = re.compile(r"[^A-Za-z' \-]")


class ForgeMixin:
    # ------------------------------------------------------------ what can be written
    def _forge_entity(self, eid):
        w = self.w
        for book in ("items", "npcs", "locations"):
            if eid in w.get(book, {}):
                return book, w[book][eid]
        return None, None

    def _forge_fields(self, eid):
        book, ent = self._forge_entity(eid)
        if not ent:
            return None, None, []
        if book == "locations":
            return book, ent, ["name", "description"]
        if book == "npcs":
            return (book, ent, []) if ent.get("type") == "beast" else (book, ent, ["name", "blurb"])
        if ent["kind"] in GEAR_KINDS:
            return book, ent, ["name", "description"]
        if ent["kind"] in ("medicine", "herb", "material", "breakthrough"):
            return book, ent, ["description"]
        return book, ent, []

    def _label(self, eid):
        book, ent, fields = self._forge_fields(eid)
        if book == "locations":
            return f"{eid} ({TIERS[ent['tier']]['name'].lower() if ent['tier'] else ent['kind']}: {', '.join(fields)})"
        if book == "npcs":
            return f"{eid} ({ent['role']}: {', '.join(fields)})"
        return f"{eid} ({ent['rarity']} {ent['kind']}: {', '.join(fields)})"

    # ------------------------------------------------------------ offering cards
    def _queue_forge(self, eid):
        f = self.s.setdefault("forge", {"queue": [], "offered": []})
        if eid in f["queue"] or eid in f["offered"]:
            return
        book, ent, fields = self._forge_fields(eid)
        if ent and fields and not ent.get("forged"):
            f["queue"].append(eid)

    def _forge_note(self):
        f = self.s.get("forge")
        if not f or not f["queue"]:
            return ""
        out = []
        while f["queue"] and len(out) < MAX_OFFERS:
            eid = f["queue"].pop(0)
            book, ent, fields = self._forge_fields(eid)
            if ent and fields and not ent.get("forged"):
                f["offered"].append(eid)
                out.append(self._label(eid))
        return ("[forge, optional, once each: " + " · ".join(out) + "]") if out else ""

    # ------------------------------------------------------------ writing one
    @staticmethod
    def _clean_name(s):
        return isinstance(s, str) and 2 <= len(s.strip()) <= NAME_MAX and not BAD_NAME.search(s.strip()) and s.strip()[0].isalpha()

    def forge(self, eid, payload):
        eid = str(eid).strip()
        f = self.s.setdefault("forge", {"queue": [], "offered": []})
        book, ent, fields = self._forge_fields(eid)
        if not ent or not fields:
            return self._fail("Nothing to write there.")
        if eid not in f["offered"]:
            return self._fail("That wasn't offered to be written.")
        if ent.get("forged"):
            return self._fail("It has already been written and is fixed for good.")
        try:
            data = json.loads(payload) if isinstance(payload, str) else dict(payload)
            assert isinstance(data, dict)
        except Exception:
            return self._fail('Give the fields as JSON, for example: forge ' + eid + ' {"name": "...", "description": "..."}')
        unknown = [k for k in data if k not in fields]
        if unknown:
            return self._fail(f"Only {', '.join(fields)} can be written for this one.")
        text_key = "blurb" if book == "npcs" else "description"
        if "name" in data:
            name = str(data["name"]).strip()
            if not self._clean_name(name):
                return self._fail(f"A name is letters, spaces, hyphens and apostrophes only, 2 to {NAME_MAX} characters, no digits.")
            taken = {x["name"].lower() for x in self.w[book].values() if x is not ent}
            if name.lower() in taken:
                return self._fail("Something already has that name.")
        if text_key in data:
            t = str(data[text_key]).strip()
            if not t or len(t) > TEXT_MAX or re.search(r"[0-9+%]", t):
                return self._fail(f"The {text_key} must be one short line (under {TEXT_MAX} characters) with no digits, plus signs or percentages: the engine owns the numbers.")
            data[text_key] = t
        if not data:
            return self._fail("Nothing was written.")
        if "name" in data and data["name"].strip() != ent["name"]:
            old = ent["name"]
            self._rename_everywhere(book, ent, old, data["name"].strip())
        if text_key in data:
            ent[text_key] = data[text_key]
        ent["forged"] = True
        shown = self.iname(ent) if book == "items" else ent["name"]       # never name an unidentified pill or herb
        return self._finish(True, f"Written and fixed for good: {shown}.", kind="forge", id=eid)

    def _rename_everywhere(self, book, ent, old, new):
        if book == "locations":
            used = self.w.setdefault("used_names", [])
            if old in used:
                used[used.index(old)] = new
            else:
                used.append(new)
        if book == "items" and ent["kind"] == "herb":
            raise ValueError("herbs keep one name per kind")
        ent["name"] = new
        for q in self.s.get("quests", {}).values():
            for o in q["objectives"]:
                o["label"] = o["label"].replace(old, new)
            if isinstance(q.get("title"), str):
                q["title"] = q["title"].replace(old, new)
        self.w["news"] = [x.replace(old, new) if isinstance(x, str) else x for x in self.w.get("news", [])]
        if book == "npcs":
            for n in self.w["npcs"].values():
                n["memory"] = [m.replace(old, new) for m in n.get("memory", [])]
