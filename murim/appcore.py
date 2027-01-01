"""The app layer: one object that a web page (in the browser through Pyodide, or through the small local server) drives.

The engine already owns every rule, number and dice roll, so menus, shops, fights and bookkeeping cost no AI at all. This layer adds
only what an app needs on top:

* ``do(line)`` runs one command and returns the engine's text plus the state the page needs (place, vitals, whether a fight is on).
* *Story beats*: the few moments where prose is worth writing (arriving, a conversation, a fight starting or ending, a big event,
  death). Everything else is shown as the engine wrote it.
* A *scene packet* for a beat: a short system prompt and a short user message (the engine result, the place and day, and a line or two
  of what was told before), so an AI call stays a few hundred tokens however long the game has run.
* What the AI writes is kept in the save for good (the story log, and the forge cards), so it is written once and never paid for again.

Nothing here imports the chat-tool or terminal front ends, so it also runs under Pyodide.
"""
import json
import os
import re
import tempfile
from pathlib import Path

from .commands import dispatch, HELP
from .data import REALMS
from .game import Game

NARRATOR_SYSTEM = (
    "You narrate a murim (martial-arts cultivation) text RPG. The engine owns every fact and number; you only add words. "
    "Retell the engine result you are given as 2 to 4 vivid sentences, second person, present tense. Keep every name, place, item and "
    "outcome exactly as given; invent no items, people, numbers or outcomes. Never mention the engine, commands or game mechanics, and "
    "never reveal anything the text hides. In a conversation you may give the speaker one or two short lines consistent with the text.")

FORGE_SYSTEM = (
    'You write names and descriptions for cards in a murim text RPG. Reply with only JSON: {"<id>": {"name": "...", "description": "..."}}, '
    "using only the fields listed for each card (a person's description field is called blurb). Names: letters, spaces, hyphens and "
    "apostrophes only, 2 to 40 characters, murim flavour. Descriptions and blurbs: one short line under 160 characters with no digits, "
    "plus signs or percent signs. Stay true to what each card is.")

MARKERS = ("⚠", "☠", "✦", "✔", "✖", "↑", "BREAKTHROUGH", "MAJOR")
TRAVEL = {"explore", "go", "travel", "continue"}
TALK = {"talk", "ask", "teach", "rumor"}
DIRECTIVE = re.compile(r"^\[OPENING SCENE:[^\]]*\]\s*", re.M)          # a note to a chatbot narrator, not for the player to read
FORGE_LINE = re.compile(r"^\[forge, optional, once each: (.*)\]\s*$", re.M)
CARD = re.compile(r"^(\S+) \((.*?): (.*)\)$")
PACKET_TEXT_MAX = 900
STORY_KEEP = 40
RECENT_LINES = 2


class App:
    def __init__(self, home=None):
        self.home = Path(home or os.environ.get("MURIM_HOME") or Path(tempfile.gettempdir()) / "murim-app")
        self.path = self.home / "save.json"
        self.g = None
        self._open()

    # ------------------------------------------------------------ the game on disk
    def _open(self):
        self.g = None
        if self.path.exists() or self.path.with_suffix(".bak").exists():
            try:
                g = Game.load(self.path)
                self.g = None if g.dead else g
            except Exception:
                self.g = None

    def new(self, name="Wanderer", seed=None):
        self.g = Game.new((name or "Wanderer").strip()[:30] or "Wanderer", seed=seed, path=self.path)
        intro = self.g.intro()
        return self._result(True, DIRECTIVE.sub("", intro).strip(), beat=self._beat("intro", "new game", intro))

    def export_blob(self):
        """Everything the browser needs to keep between visits, as one JSON string."""
        out = {}
        for key, p in (("save", self.path), ("bak", self.path.with_suffix(".bak")), ("legacy", self.path.parent / "legacy.json")):
            if p.exists():
                out[key] = p.read_text()
        return json.dumps(out)

    def import_blob(self, blob):
        try:
            d = json.loads(blob) if blob else {}
        except ValueError:
            return False
        self.home.mkdir(parents=True, exist_ok=True)
        for key, p in (("save", self.path), ("bak", self.path.with_suffix(".bak")), ("legacy", self.path.parent / "legacy.json")):
            if key in d:
                p.write_text(d[key])
        self._open()
        return self.g is not None

    # ------------------------------------------------------------ state for the page
    def state(self):
        g = self.g
        if g is None:
            return {"has_game": False}
        d = g.pd()
        p = g.p
        c = g.s.get("combat")
        return {"has_game": True, "name": p["name"], "day": g.day, "place": g.loc()["name"], "realm": REALMS[p["realm"]],
                "hp": [max(0, int(p["hp"])), int(d["max_hp"])], "qi": [max(0, int(p["qi"])), int(d["max_qi"])],
                "in_combat": bool(c), "enemy": g.npc(c["enemy"])["name"] if c else None, "caught": bool(g.s.get("caught")),
                "story": list(g.s.get("story", []))[-12:]}

    def _hall(self):
        """The last few lives, newest last, for the death screen."""
        try:
            recs = json.loads((self.path.parent / "hall_of_the_fallen.json").read_text())
        except Exception:
            return []
        return [{k: r.get(k) for k in ("name", "age", "realm", "layer", "constitution", "cause", "day", "kills")} for r in recs[-5:]]

    def _snap(self):
        g = self.g
        return {"combat": bool(g.s.get("combat")), "loc": g.p["loc"], "day": g.day}

    # ------------------------------------------------------------ one command
    def do(self, line):
        g = self.g
        line = (line or "").strip()
        if g is None:
            return self._result(False, "No game in progress. Start a new life first.")
        if not line:
            return self._result(False, "Say what you do.")
        word = line.split()[0].lower()
        if word == "help":
            return self._result(True, re.sub(r"\[/?[a-z]*\]", "", HELP))
        before = self._snap()
        try:
            res = dispatch(g, line)
        except Exception as e:                                            # a bug must never freeze the page
            return self._result(False, f"Something went wrong inside the world ({type(e).__name__}: {e}). Your last save is safe.")
        if res is None:
            return self._result(False, "Say what you do.")
        text = res["text"]
        offered = self._take_forge(text)
        text = FORGE_LINE.sub("", text).rstrip()
        if res.get("died"):
            epitaph = g.s.get("epitaph")
            beat = self._beat("death", line, text)
            self.g = None
            out = self._result(res.get("ok", True), text, beat=beat, died=True)
            out["epitaph"] = epitaph
            out["hall"] = self._hall()
            return out
        kind = self._beat_kind(word, before, text)
        beat = self._beat(kind, line, text) if kind else None
        return self._result(res.get("ok", True), text, beat=beat, forge=offered)

    def _beat_kind(self, word, before, text):
        after = self._snap()
        if after["combat"] and not before["combat"]:
            return "fight_start"
        if before["combat"] and not after["combat"]:
            return "fight_end"
        if before["combat"]:
            return None                                                   # a round of a fight is shown as the engine wrote it
        if after["loc"] != before["loc"] or (word in TRAVEL and after["day"] != before["day"]):
            return "arrival"
        if word in TALK:
            return "talk"
        if any(m in text for m in MARKERS):
            return "event"
        return None

    # ------------------------------------------------------------ story beats and scene packets
    def _beat(self, kind, line, text):
        return {"kind": kind, "system": NARRATOR_SYSTEM, "user": self._scene(kind, line, text)}

    def _scene(self, kind, line, text):
        g = self.g
        head = {"intro": "A new life begins.", "arrival": "The character arrives somewhere.", "talk": "The character speaks with someone.",
                "fight_start": "A fight begins.", "fight_end": "A fight has just ended.", "event": "Something happens.",
                "death": "The character has died."}.get(kind, "Something happens.")
        who = ""
        if g is not None and g.s.get("player"):
            p = g.p
            who = f"The character: {p['name']}, {REALMS[p['realm']]} realm. Place: {g.loc()['name']}, day {g.day}.\n"
        before = ""
        recent = [x["text"] for x in (g.s.get("story", []) if g is not None else [])][-RECENT_LINES:]
        if recent:
            before = "Told just before: " + " ".join(r.split(". ")[0].rstrip(".") + "." for r in recent) + "\n"
        body = text if len(text) <= PACKET_TEXT_MAX else text[:PACKET_TEXT_MAX].rsplit(" ", 1)[0] + " ..."
        return f"{head}\n{who}{before}The player did: {line}\nEngine result:\n{body}"

    def narrate(self, text, kind="story"):
        """Keep what the AI wrote, for good: it is shown again on reload and is the 'told just before' of the next scene."""
        g = self.g
        text = (text or "").strip()
        if g is None or not text:
            return False
        story = g.s.setdefault("story", [])
        story.append({"day": g.day, "kind": kind, "text": text[:900]})
        g.s["story"] = story[-STORY_KEEP:]
        g.save()
        return True

    # ------------------------------------------------------------ the forge, for an app that calls an AI itself
    def _take_forge(self, text):
        m = FORGE_LINE.search(text)
        if not m:
            return []
        out = []
        for part in m.group(1).split(" · "):
            c = CARD.match(part.strip())
            if c:
                out.append({"id": c.group(1), "what": c.group(2), "fields": [x.strip() for x in c.group(3).split(",")],
                            "info": self._forge_info(c.group(1))})
        return out

    def _forge_info(self, eid):
        g = self.g
        book, ent = g._forge_entity(eid)
        if not ent:
            return ""
        if book == "locations":
            return f"a place, {ent.get('kind', 'settlement')}; now called {ent['name']}"
        if book == "npcs":
            return f"a {ent['role']}" + (f" of {ent['sect']}" if ent.get("sect") else "") + f"; now called {ent['name']}"
        return f"a {ent['rarity']} {ent['kind']}" + (f" ({ent['category']})" if ent.get("category") else "") + f"; now called {ent['name']}"

    def forge_prompt(self, cards):
        lines = [f"{c['id']}: {c['info']}; fields: {', '.join(c['fields'])}" for c in cards]
        return {"system": FORGE_SYSTEM, "user": "Cards to write:\n" + "\n".join(lines)}

    def forge_write(self, eid, data):
        if self.g is None:
            return {"ok": False, "text": "No game."}
        res = self.g.forge(eid, data)
        return {"ok": res["ok"], "text": res["text"]}

    # ------------------------------------------------------------ one entry point for the page (server or Pyodide)
    def call(self, method, payload=None):
        """The page's only way in: a method name and a JSON-able dict, answered with a JSON-able dict."""
        p = payload or {}
        if method == "state":
            return self.state()
        if method == "new":
            return self.new(p.get("name", "Wanderer"))
        if method == "do":
            return self.do(p.get("line", ""))
        if method == "panels":
            return {"panels": self.panels()}
        if method == "combat":
            return {"combat": self.combat()}
        if method == "map":
            return {"text": self.map_text()}
        if method == "narrate":
            return {"ok": self.narrate(p.get("text", ""), p.get("kind", "story")), "state": self.state()}
        if method == "forge_prompt":
            return self.forge_prompt(p.get("cards", []))
        if method == "forge_write":
            return self.forge_write(p.get("id", ""), p.get("data", {}))
        if method == "export":
            return {"blob": self.export_blob()}
        if method == "import":
            return {"ok": self.import_blob(p.get("blob", "")), "state": self.state()}
        return {"ok": False, "text": f"Unknown method {method}."}

    # ------------------------------------------------------------ the side panels and the map: read-only, so refreshing them never
    # swallows a pending event note or adds to the story log the way running the command would
    def panels(self):
        g = self.g
        if g is None:
            return None
        return {"status": g._status_text(), "quests": g._quest_window_text(40), "pack": g._inventory_text(40)}

    def combat(self):
        g = self.g
        return g.combat_view() if g is not None else None

    def map_text(self):
        from .mapview import render
        return render(self.g) if self.g is not None else ""

    # ------------------------------------------------------------ result shape
    def _result(self, ok, text, beat=None, forge=None, died=False):
        return {"ok": ok, "text": text, "beat": beat, "forge": forge or [], "died": died, "state": self.state(), "panels": self.panels(), "combat": self.combat()}
