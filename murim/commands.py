"""One command parser shared by the chatbot tool and the local harness."""
from .data import STATS

HELP_SHORT = """Commands (one per `do` call):
look, status, map, inv, recap, rolls [on|off]
move: explore <n|ne|e|se|s|sw|w|nw>, travel <place>, continue (resume a paused journey), search (wilds), leads (treasure rumours)
grow: meditate [days] [hard|extreme], train <might|fortitude|poise|haste|spirit|will> [days] [hard|extreme], practice <Fists|Sword|Blade|Dagger|Mace|Fire|Water|Ice|Lightning|Void> [days], labor [days], rest [days], wait [days], breakthrough
social: talk <npc>, ask <npc> <rumor|work|lodging|training|audience> [bribe_copper], ask <shopkeeper> about <item_id> [bribe] (they may tell the truth, refuse, or lie), assess <npc>, rumor, board, accept <qid>, quests, turnin <qid>, join, leave, sect [status|missions|exchange [n]|trial] (ranks need contribution points from sect missions; trial = promotion duel)
crime: steal <person> (pickpocket) | steal <item_id> (a shop or caravan shelf) | burgle <building> (at night); if caught: return | bribe <copper> | run | fight
dm: forge <id> <json> (write a card the engine offered you in a [forge] line)
trade: shop, buy <item_id> [n], sell <item_id> [n], haggle <item_id> <copper> (bargain over the one on the shelf, or one in your pack to sell; 3 offers a day; cheats ask more and bid less), equip <id>, unequip <weapon|armor>, use <id>, heal|pulse|calm, bounty, bank [deposit|withdraw <copper|all>] (money there is safe from thieves; 2% deposit fee), vault [store|fetch <id> [n]] (goods kept at a bank or your own sect's vault; rent, and herbs still rot), pray, study, arena
craft: show <id> (smith/alchemist quote what a beast part, herb or worn gear can become: stats, price), craft <id> [n], repair <id>, inspect <id> (the item's full card), identify <id> (study an unknown pill or herb: your hidden Insight decides if you learn a hint, its use, or a secret), appraise <id> (pay an alchemist/herbalist to name it), store <pill> [vial], take <pill>. Gear breaks at 0 durability; herbs rot; pills disperse unless in a vial. Stats only grow while the realm's stat pool has room: a 'limit' reply means meditate to the next layer or break through.
arts: techniques [id], slot|unslot <id>, learn <manual_id>, teach <npc> [n] (teacher's price list / learn #n), fuse <a> <b>, channel [support art id] (heal and cure between fights), pick <art id> (swap a found manual once), ritual [art id] / drain (an art's own rite), library [element|kind] (art list for you), rites <name> (ask a master about dark rites), practice <art id|qingong|body|strike|support>; in a fight 't [art id]' (default: first slotted active art). Arts match your affinity: x1.25 and cheaper if affine, x0.8 if not. Weapon arts need that weapon; movement/body arts are passive when slotted.
fight: attack|ambush|duel <npc>, raid [npc] (sweep a hostile band in one step if you are strong enough; bands have synergy, kill the leader first); in a fight: a=attack t=technique d=defend f=flee, use <id>; add 'infuse' (qi-coat weapon, 3 rounds) and/or 'dodge' (duck: success=counter-crit, fail=enemy crit+you're stunned) e.g. 'a infuse dodge'"""


HELP = """[bold]Movement[/] explore <n|ne|e|se|s|sw|w|nw> · travel <place> · continue · map · look · search (wilds) · leads
[bold]Cultivation[/] meditate [days] [hard|extreme] · train <stat> [days] [hard|extreme] · practice <Sword|Fire|...> [days]
              labor [days] · rest|sleep [days] (free and full in your own house) · wait [days] · breakthrough
[bold]People[/] talk <name> · ask <name> <rumor|work|lodging|training|audience> [bribe_copper] · assess <name>
         rumor · board · accept <qid> · quests · turnin <qid> · join · leave · sect [missions|exchange n|trial]
[bold]Trade[/] shop · buy <item_id> [n] · sell <item_id> [n] · inv · equip <id> [off] · unequip <weapon|offhand|armor> · use <id>
[bold]Crafting[/] show <item> · craft <item> [n] · repair <item> · inspect <item> · identify <item> · appraise <item> · store <pill> [vial] · take <pill>
[bold]Services[/] heal | pulse | calm (healer) · bounty (pay fine) · pets [#] · feed <#> <item> · release <#> · stay/call <#> (guard the house) · role <#> fighter|scout|mount · cubs, adopt <#>, sellpet <#> (beast handler) · instruct <#> <art> (teach a pet an art) · tame <beast> [food] (or in a fight) · bank [deposit|withdraw n] · vault [store|fetch id n] (a free chest at your home village) · pray · study · arena [name]
[bold]Arts[/] techniques [id] · slot|unslot <id> · learn <manual> · teach <npc> [n] · fuse <a> <b> · channel [art] · pick <art> · ritual [art] · drain · library [element|kind] · practice <art id|qingong|body|strike|support>
[bold]Crime[/] steal <person> · steal <item_id> (shelf) · burgle <building> · when caught: return · bribe <copper> · run · fight
[bold]Violence[/] attack <name> · ambush <name> · duel <name> · raid [name] (hostile bands)
[bold]In a fight[/] a=attack  t=technique  d=defend  f=flee  use <id>
[bold]Other[/] status · recap · rolls [on|off] (dice details, hidden by default) · help · quit   (autosaves after every action)"""


def dispatch(g, line):
    parts = line.strip().split()
    if not parts:
        return None
    c, a = parts[0].lower(), parts[1:]
    arg = lambda i, d=None: a[i] if len(a) > i else d
    num = lambda i, d: int(a[i]) if len(a) > i and a[i].lstrip("-").isdigit() else d
    inten = lambda: next((x for x in a if x in ("hard", "extreme", "normal")), "normal")
    name = lambda start=0: " ".join(x for x in a[start:] if not x.isdigit())
    if g.s.get("caught"):                                       # someone has hold of you: only these moves
        if c in ("status", "st"):
            return g.status()
        if c in ("look", "l"):
            return g.look()
        if c in ("return", "pay", "give"):
            return g.caught_act("return")
        if c == "bribe":
            return g.caught_act("bribe", num(0, 0))
        if c in ("run", "flee"):
            return g.caught_act("run")
        if c in ("fight", "attack"):
            return g.caught_act("fight")
        return {"ok": False, "text": "Someone still has hold of you. Nothing else can happen until you decide: return it, bribe <copper>, run or fight.", "brief": {}, "died": False}
    if g.s["combat"]:
        fm = {"a": "attack", "attack": "attack", "t": "technique", "technique": "technique", "d": "defend", "defend": "defend", "g": "guard", "guard": "guard", "f": "flee", "flee": "flee"}
        words = [x.lower() for x in parts]
        if words[0] == "use" and len(words) > 1:
            return g.fight("item", words[1])
        if words[0] == "tame":
            return g.fight("tame", words[1] if len(words) > 1 else None)
        if words[0] in ("pets", "pet"):
            return g.pets(arg(0))
        inf = any(w in ("infuse", "coat") for w in words)
        dod = any(w in ("dodge", "duck") for w in words)
        base = next((fm[w] for w in words if w in fm), "attack" if (inf or dod) else None)
        if base:
            art = next((w for w in words[1:] if w.startswith("tec")), None)
            return g.fight(base, infuse=inf, dodge=dod, tech=art)
        if c in ("status", "st"):
            return g.status()
        return {"ok": False, "text": "You are in a fight! a=attack t=technique d=defend g=guarded strike f=flee (add: infuse, dodge), use <id>, tame [food id] (a beast at half health)", "brief": {}, "died": False}
    def tame_cmd():
        if not a:
            return g.tame_info()
        item = a[-1] if (len(a) > 1 and a[-1] in g.p["inventory"]) else None
        return g.tame_wild(" ".join(a[:-1] if item else a), item)

    def ask_cmd():
        if not a:
            return g.request("", "")
        who, rest = a[0], a[1:]
        for k in range(len(a), 0, -1):                       # the longest leading run of words that names someone here
            if g._find_npc(" ".join(a[:k])):
                who, rest = " ".join(a[:k]), a[k:]
                break
        if rest and rest[0].lower() == "about":
            return g.shop_ask(who, rest[1] if len(rest) > 1 else "", int(rest[2]) if len(rest) > 2 and rest[2].isdigit() else 0)
        return g.request(who, rest[0] if rest else "", int(rest[1]) if len(rest) > 1 and rest[1].isdigit() else 0)

    table = {
        "status": lambda: g.status(), "st": lambda: g.status(), "look": lambda: g.look(), "l": lambda: g.look(),
        "map": lambda: g.map(), "m": lambda: g.map(), "inv": lambda: g.inventory(), "i": lambda: g.inventory(),
        "explore": lambda: g.explore(arg(0, "")), "go": lambda: g.explore(arg(0, "")), "travel": lambda: g.travel(name()),
        "rest": lambda: g.rest(num(0, 1)), "sleep": lambda: g.rest(num(0, 1)), "wait": lambda: g.wait(num(0, 1)), "search": lambda: g.search(),
        "train": lambda: g.train(arg(0, ""), num(1, 10), inten()), "meditate": lambda: g.meditate(num(0, 10), inten()),
        "practice": lambda: g.practice(arg(0, ""), num(1, 10)), "labor": lambda: g.labor(num(0, 5)),
        "breakthrough": lambda: g.breakthrough(), "talk": lambda: g.talk(name()),
        "ask": lambda: ask_cmd(),
        "assess": lambda: g.assess(name()), "rumor": lambda: g.rumor(), "board": lambda: g.board(),
        "accept": lambda: g.quest_accept(arg(0, "")), "quests": lambda: g.quest_log(), "turnin": lambda: g.quest_turn_in(arg(0, "")),
        "join": lambda: g.join_sect(), "leave": lambda: g.leave_sect(), "shop": lambda: g.shop(),
        "buy": lambda: g.buy(arg(0, ""), num(1, 1)), "sell": lambda: g.sell(arg(0, ""), num(1, 1)),
        "tame": lambda: tame_cmd(), "cubs": lambda: g.cubs(), "adopt": lambda: g.adopt(arg(0, "")), "role": lambda: g.role(arg(0, ""), arg(1, "")), "pets": lambda: g.pets(arg(0)), "pet": lambda: g.pets(arg(0)),
        "feed": lambda: g.feed(arg(0, ""), arg(1, "")), "release": lambda: g.release(arg(0, "")),
        "sellpet": lambda: g.sellpet(arg(0, "")), "instruct": lambda: g.instruct(arg(0, ""), arg(1, "")), "stay": lambda: g.stay(arg(0, "")), "call": lambda: g.call(arg(0, "")),
        "equip": lambda: g.equip(arg(0, ""), arg(1, "")), "unequip": lambda: g.unequip(arg(0, "")), "use": lambda: g.use(arg(0, "")),
        "heal": lambda: g.healer("heal"), "pulse": lambda: g.healer("pulse"), "calm": lambda: g.healer("calm"),
        "bounty": lambda: g.pay_bounty(), "pray": lambda: g.pray(), "study": lambda: g.study(),
        "arena": lambda: g.arena(name() or None), "attack": lambda: g.attack(name()), "ambush": lambda: g.ambush(name()),
        "duel": lambda: g.duel(name()), "raid": lambda: g.raid(name()),
        "continue": lambda: g.resume(), "resume": lambda: g.resume(), "leads": lambda: g.leads(),
        "techniques": lambda: g.techniques(arg(0)), "arts": lambda: g.techniques(arg(0)), "slot": lambda: g.slot(arg(0, "")), "bank": lambda: g.bank(arg(0, ""), arg(1)), "sect": lambda: g.sect(arg(0, ""), arg(1)), "vault": lambda: g.vault(arg(0, ""), arg(1, ""), num(2, 1)), "channel": lambda: g.channel(arg(0)), "pick": lambda: g.pick(arg(0, "")), "library": lambda: g.library(arg(0, ""), arg(1, "")), "catalog": lambda: g.library(arg(0, ""), arg(1, "")), "drain": lambda: g.drain(), "rites": lambda: g.rites(name()), "ritual": lambda: g.ritual(arg(0, "")),
        "unslot": lambda: g.unslot(arg(0, "")), "learn": lambda: g.learn(arg(0, "")),
        "teach": lambda: g.teach(name(), num(len(a) - 1, None) if a and a[-1].isdigit() else None), "fuse": lambda: g.fuse(arg(0, ""), arg(1, "")),
        "recap": lambda: g.recap(),
        "steal": lambda: g.steal(" ".join(a)), "burgle": lambda: g.burgle(name()),
        "return": lambda: g.caught_act("return"), "bribe": lambda: g.caught_act("bribe", num(0, 0)),
        "run": lambda: g.caught_act("run"), "fight": lambda: g.caught_act("fight"),
        "show": lambda: g.show_quote(arg(0, "")), "craft": lambda: g.craft(arg(0, ""), num(1, 1)), "repair": lambda: g.repair(arg(0, "")),
        "inspect": lambda: g.inspect(arg(0, "")), "forge": lambda: g.forge(arg(0, ""), line.strip().split(None, 2)[2] if len(line.strip().split(None, 2)) > 2 else ""), "haggle": lambda: g.haggle(arg(0, ""), arg(1, "")), "identify": lambda: g.identify(arg(0, "")), "appraise": lambda: g.appraise(arg(0, "")), "store": lambda: g.store(arg(0, ""), arg(1)), "take": lambda: g.take(arg(0, "")),
        "rolls": lambda: g.set_show_rolls(a[0] == "on") if a and a[0] in ("on", "off") else g.last_rolls(),
    }
    if c in table:
        return table[c]()
    return {"ok": False, "text": f"No such action ('{c}'): nothing happened and no time passed. Stay in the story: give an in-world reason and offer other options.", "brief": {}, "died": False}
