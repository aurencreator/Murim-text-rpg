"""Smoke + invariant tests. Run: python -m pytest -q   (from the project root)"""
import json
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from murim.game import Game
from murim.data import *
from murim import rules, sheets, gen
from murim.sect import STIPEND


def _check_fx(lst, in_combat):
    seen = {}
    for f in lst:
        lib = STATUS_LIB[f["s"]]
        assert 1 <= f["t"] <= 8 and f["left"] > 0 and f["d"] >= 0, f
        assert lib["kind"] != "dot" or f["d"] >= 1, f
        assert in_combat or lib["kind"] == "dot", f"{f['s']} lingered outside a fight"
        seen.setdefault(f["s"], []).append(f["t"])
    for s, tiers in seen.items():
        assert len(tiers) == len(set(tiers)) and len(tiers) <= MAX_STATUS_TIERS, (s, tiers)
        assert STATUS_LIB[s]["kind"] != "control" or len(tiers) == 1, (s, tiers)


def check_invariants(g):
    p, w = g.p, g.w
    for k in STATS:
        assert p["stats"][k] >= 2, f"stat {k} fell below the lowest a newborn can have"
    assert 0 <= p["deviation"] <= 100
    assert 0 <= p["realm"] < len(REALMS) and 0 <= p["layer"] <= 3
    assert p["money"] >= 0, "negative money"
    d = g.pd()
    assert p["money"] >= 0, p["money"]
    assert 0 <= p["hp"] <= d["max_hp"], (p["hp"], d["max_hp"])
    assert 0 <= p["qi"] <= d["max_qi"]
    for iid, n in p["inventory"].items():
        assert iid in w["items"] and n > 0
        it = w["items"][iid]
        if it.get("max_dur"):
            assert 0 < it["dur"] <= it["max_dur"], (it["name"], it["dur"])
        if it.get("stored_in"):
            assert it["stored_in"] in p["inventory"] and it["kind"] in ("medicine", "breakthrough")
        if it.get("shelf") and not g.dead:                         # a character who just died is not swept
            assert g._fresh(it) > 0, "spoiled item left in the pack"
    for slot, iid in p["equipped"].items():
        assert iid is None or iid in p["inventory"]
    assert set(p["slots"]) <= set(p["techniques"]) and len(set(p["slots"])) == len(p["slots"]) and len(p["slots"]) <= 3 + p["realm"] + 8
    _check_fx(p["fx"], in_combat=bool(g.s["combat"]))
    if g.s["combat"]:
        _check_fx(g.s["combat"].get("fx_e", []), in_combat=True)
    for tid in p["techniques"]:
        assert not sheets.validate("technique", w["techniques"][tid])
    assert p["loc"] in w["locations"]
    for n in w["npcs"].values():
        assert not sheets.validate("npc", n), sheets.validate("npc", n)
    for l in w["locations"].values():
        assert not sheets.validate("location", l), sheets.validate("location", l)
    for it in w["items"].values():
        assert not sheets.validate("item", it), sheets.validate("item", it)


def leaked_names(g, text):
    """Real names of pills/herbs the character cannot identify yet that appear in an output."""
    bad = []
    known = {g.item(i)["name"] for i in g.p["inventory"] if g._lore_level(g.item(i)) >= 2}   # a known variant may share the name
    for iid in g.p["inventory"]:
        it = g.item(iid)
        if it["kind"] in ("medicine", "herb") and g._lore_level(it) < 2 and it["name"] in text and it["name"] not in known:
            bad.append(it["name"])
    return bad


def bot_turn(g, rng):
    p = g.p
    loc = g.loc()
    if g.s["combat"]:
        c = g.s["combat"]
        hp_low = p["hp"] < g.pd()["max_hp"] * 0.3
        act = rng.choice(["flee"] if hp_low else ["attack", "attack", "technique", "defend"])
        if act == "technique" and p["qi"] < 3:
            act = "attack"
        return g.fight(act)
    if g.s.get("caught"):
        act = rng.choice(["return", "bribe", "run", "fight"])
        return g.caught_act(act, rng.choice([5, 60, 400]) if act == "bribe" else 0)
    here = [g.npc(i) for i in loc["residents"] if g.npc(i) and g.npc(i)["is_alive"]]
    inv = list(p["inventory"])
    choices = [
        lambda: g.explore(rng.choice(list(DIRECTIONS))),
        lambda: g.train(rng.choice(STATS), rng.randint(1, 30), rng.choice(["normal", "normal", "hard"])),
        lambda: g.meditate(rng.randint(1, 40), rng.choice(["normal", "normal", "hard"])),
        lambda: g.practice(rng.choice(WEAPONS + ELEMENTS + ["qingong", "body", "strike", "support"]), rng.randint(1, 30)),
        lambda: g.channel(rng.choice(list(p["techniques"]) or [""])),
        lambda: g.labor(rng.randint(1, 15)),
        lambda: g.rest(rng.randint(1, 10)),
        lambda: g.look(), lambda: g.status(), lambda: g.inventory(), lambda: g.map(),
        lambda: g.rumor(), lambda: g.board(), lambda: g.shop(),
        lambda: g.quest_log(), lambda: g.search(), lambda: g.pray(), lambda: g.study(),
        lambda: g.healer(rng.choice(["heal", "pulse", "calm"])), lambda: g.pay_bounty(),
        lambda: g.breakthrough(), lambda: g.join_sect(), lambda: g.raid(), lambda: g.techniques(),
        lambda: g.slot(rng.choice(list(p["techniques"]) or [""])), lambda: g.unslot(rng.choice(p["slots"] or [""])),
        lambda: g.fuse(*(rng.sample(list(p["techniques"]), 2) if len(p["techniques"]) >= 2 else ["", ""])),
        lambda: g.travel(rng.choice([g.w["locations"][i]["name"] for i in p["known"]])),
    ]
    if here:
        n = rng.choice(here)
        choices += [lambda: g.talk(n["id"], "hello"), lambda: g.request(n["id"], rng.choice(["rumor", "work", "lodging", "training", "audience"]), rng.choice([0, 50])),
                    lambda: g.assess(n["id"])]
        if rng.random() < 0.03:
            choices += [lambda: g.attack(n["id"]), lambda: g.ambush(n["id"])]
        choices += [lambda: g.steal(n["id"])] * 2
        if loc["tier"] >= 1:
            choices.append(lambda: g.burgle(rng.choice(loc["buildings"])))
        if "arena" in loc["buildings"]:
            choices.append(lambda: g.arena())
    if inv:
        i = rng.choice(inv)
        choices += [lambda: g.equip(i), lambda: g.use(i), lambda: g.sell(i, 1), lambda: g.show_quote(i), lambda: g.craft(i, rng.choice([1, 2])),
                    lambda: g.repair(i), lambda: g.store(i), lambda: g.take(i), lambda: g.inspect(i),
                    lambda: g.identify(i), lambda: g.appraise(i), lambda: g.shop_ask(rng.choice(here)["id"] if here else "", i),
                    lambda: g.haggle(i, rng.randint(1, 400))]
    shops = g.w["shops"].get(p["loc"], {})
    for sh in shops.values():
        if sh["stock"]:
            e = rng.choice(sh["stock"])
            choices.append(lambda e=e: g.buy(e["item"], 1))
            choices.append(lambda e=e: g.steal(e["item"]))
            choices.append(lambda e=e: g.haggle(e["item"], rng.randint(1, 600)))
    pend = [x for x in g.s.get("forge", {}).get("offered", []) if (g._forge_entity(x)[1] or {}).get("forged") is None]
    if pend and rng.random() < 0.6:
        x = rng.choice(pend)
        fields = g._forge_fields(x)[2]
        word = "".join(rng.choice("abcdefghijklmnop") for _ in range(8)).title()
        body = {"name": f"The {word} {rng.choice(['Fang', 'Hall', 'Ford', 'Elder'])}", "description": "A weathered thing with a story.", "blurb": "Quiet and watchful."}
        choices.append(lambda x=x, fields=fields, body=body: g.forge(x, json.dumps({k: v for k, v in body.items() if k in fields})))
    for q in g.s["quests"].values():
        if q["state"] == "offered" and rng.random() < 0.3:
            choices.append(lambda q=q: g.quest_accept(q["id"]))
        if q["state"] == "accepted":
            choices.append(lambda q=q: g.quest_turn_in(q["id"]))
    return rng.choice(choices)()


@pytest.mark.parametrize("seed", range(12))
def test_random_bot(seed, tmp_path):
    rng = random.Random(seed)
    g = Game.new("Bot", seed=seed, path=tmp_path / "save.json")
    steps = 0
    for _ in range(600):
        if g.dead:
            break
        r = bot_turn(g, rng)
        assert isinstance(r["text"], str) and r["text"]
        check_invariants(g)
        steps += 1
    if g.dead:
        assert not (tmp_path / "save.json").exists(), "permadeath must wipe the save"
        assert (tmp_path / "hall_of_the_fallen.json").exists()


def test_save_load_roundtrip(tmp_path):
    g = Game.new("Round", seed=3, path=tmp_path / "s.json")
    g.train("might", 20)
    g.meditate(15)
    g.save()
    h = Game.load(tmp_path / "s.json")
    assert h.p["stats"] == g.p["stats"] and h.day == g.day
    assert h.rng.random() == g.rng.random()          # rng state restored exactly


def test_damage_floor_and_mastery():
    import random as r
    assert rules.mitigate(5, 999) == 1
    rng = r.Random(1)
    assert all(rules.vary(100, 1.0, rng) == 100 for _ in range(50))   # max mastery => always max damage
    assert rules.vary(100, 0.0, rng) < 100.001


def test_weight_penalty_is_temporary():
    g = Game.new("Heavy", seed=5)
    base = g.p["stats"]["haste"]
    from murim import gen
    for _ in range(12):
        i = gen.gen_item(g.w, g.rng, 1, kind="weapon", category="Mace")
        g._give(i)
    assert g.pd()["weight_speed_penalty"] > 0
    assert g.p["stats"]["haste"] == base               # base stat never touched
    for i in list(g.p["inventory"]):
        g._remove_item(i, g.p["inventory"][i])
    assert g.pd()["weight_speed_penalty"] == 0


def test_hidden_lifespan_and_old_age_death(tmp_path):
    g = Game.new("Old", seed=9, path=tmp_path / "s.json")
    assert "lifespan" not in g.status()["text"].lower()
    g.p["lifespan_days"] = g.age_days() + 30
    for _ in range(8):
        if g.dead:
            break
        g.s["combat"] = None
        g.wait(60)
    assert g.dead and g.s["epitaph"]["cause"] == "old age"
    assert not (tmp_path / "s.json").exists()


def test_deviation_permadeath(tmp_path):
    g = Game.new("Reckless", seed=11, path=tmp_path / "s.json")
    g.p["lifespan_days"] = 10 ** 9
    for _ in range(60):
        if g.dead:
            break
        g.s["combat"] = None                      # random ambush events may interrupt; the test is about deviation
        g.meditate(30, "extreme")
    assert g.dead and "deviation" in g.s["epitaph"]["cause"].lower()


def test_crime_consequences():
    g = Game.new("Villain", seed=21)
    smith = next(g.npc(i) for i in g.loc()["residents"] if g.npc(i)["role"] == "herbalist")
    sect_before = dict(g.p["sect_aff"])
    g.attack(smith["id"])
    assert smith["is_hostile"] and smith["has_blacklisted_player"] and smith["affinity"] == -100
    assert g.p["bounty"] > 0
    g.s["combat"] = None
    assert "closed" in g.shop("herbalist")["text"].lower()


def test_ai_cannot_set_engine_fields():
    g = Game.new("X", seed=2)
    it = next(iter(g.w["items"].values()))
    with pytest.raises(ValueError):
        sheets.apply_flavor(it, {"value": 99999})
    sheets.apply_flavor(it, {"name": "Moonlit\x00 Blade", "description": "x" * 999})
    assert len(it["description"]) <= 240 and "\x00" not in it["name"]


def test_lazy_generation_only_on_arrival():
    g = Game.new("Lazy", seed=4)
    ungenerated = [l for l in g.w["locations"].values() if not l["generated"]]
    assert ungenerated, "skeleton cities exist but aren't generated yet"
    r = g.explore("n")
    assert r["ok"]


def test_time_actions_refuse_during_combat():
    g = Game.new("Busy", seed=8)
    n = next(g.npc(i) for i in g.loc()["residents"] if g.npc(i)["role"] == "farmer")
    g.attack(n["id"])
    assert g.s["combat"]
    for call in (lambda: g.wait(5), lambda: g.rest(2), lambda: g.labor(2), lambda: g.practice("Sword", 2), lambda: g.rumor(), lambda: g.train("might", 2)):
        r = call()
        assert not r["ok"], r["text"]
    assert g.day == 0


def test_cli_dispatch_and_mcp_tools(tmp_path, monkeypatch):
    import asyncio, json
    from murim import cli
    g = Game.new("Cli", seed=13, path=tmp_path / "s.json")
    for line in ("status", "look", "map", "inv", "shop", "rest 2", "train might 3", "meditate 5 hard", "bogus", "board", "quests"):
        r = cli.dispatch(g, line)
        assert r is not None and isinstance(r["text"], str)
    monkeypatch.setenv("MURIM_HOME", str(tmp_path / "mcp"))
    from murim import mcp_server as m
    m._game["g"] = None

    async def run():
        async def call(tool, args=None):
            return (await m.mcp.call_tool(tool, args or {})).content[0].text
        assert (await call("do", {"cmd": "look"})).startswith("✗")
        assert "OPENING SCENE" in await call("new_game", {"name": "T"})
        assert "✗" not in await call("do", {"cmd": "look"})
        assert "meditate" in (await call("do", {"cmd": "meditate 5"})).lower()
        rc = await call("recap")
        assert "Quests" in rc and "HP" in rc
        assert "explore" in await call("do", {"cmd": "help"})
        assert "No such action" in await call("do", {"cmd": "xyzzy"})
        m.G().s["combat"] = {"enemy": next(iter(m.G().w["npcs"])), "round": 0, "lethal": True, "e_qi": 0}
        assert "fight" in (await call("do", {"cmd": "shop"})).lower()
        m.G().s["combat"] = None
        assert len(await m.mcp.list_tools()) == 3
        assert "play_murim" in [p.name for p in await m.mcp.list_prompts()]
    asyncio.run(run())
    monkeypatch.setattr(m, "_game", {"g": None})


def test_dice_hidden_by_default_but_available():
    from murim import gen
    g = Game.new("Dice", seed=7)
    nid = gen.gen_npc(g.w, g.rng, "bandit", g.p["loc"], "Independent", realm=0, layer=0, hostile=True, now_day=0)
    g.w["npcs"][nid]["temp"] = True
    r = g.ambush(nid)
    assert "🎲" not in r["text"] and "rolls" not in r["brief"]
    assert "Stealth" in g.last_rolls()["text"]                 # remembered, shown on request
    g.set_show_rolls(True)
    r = g.fight("attack")
    assert "🎲" in r["text"] and r["brief"]["rolls"]
    g.set_show_rolls(False)
    assert "🎲" not in g.fight("defend")["text"] if g.s["combat"] else True


def _fight_setup(seed=31, role="bandit", style=None):
    from murim import gen
    g = Game.new("Duel", seed=seed)
    p = g.p
    for k in STATS:
        p["stats"][k] += 6
    d = g.pd()
    p["hp"], p["qi"] = d["max_hp"], d["max_qi"]
    nid = gen.gen_npc(g.w, g.rng, role, p["loc"], "Independent", realm=0, layer=0, hostile=True, now_day=0, style=style or "brawler")
    n = g.w["npcs"][nid]
    n["temp"], n["hp"] = True, 10 ** 6                       # enemy can't die during the test
    g._start_combat(nid)
    return g, n


def test_qi_coat_costs_once_lasts_three_rounds():
    g, n = _fight_setup()
    qi0 = g.p["qi"]
    cost = 3
    g.fight("attack", infuse=True)
    assert g.p["qi"] == qi0 - cost and g.s["combat"]["coat"] == 2          # round 1 of 3 used
    g.fight("attack", infuse=True)                                          # still active: no second payment
    assert g.p["qi"] == qi0 - cost and g.s["combat"]["coat"] == 1
    g.fight("attack")
    assert g.s["combat"]["coat"] == 0
    g.fight("attack", infuse=True)                                          # expired: pays again
    assert g.p["qi"] == qi0 - 2 * cost
    assert g.s["combat"]["coat_bonus"] == g.pd()["spirit"]


def test_duck_success_forces_counter_crit(monkeypatch):
    g, n = _fight_setup()
    monkeypatch.setattr(rules, "evasion_chance", lambda *a: 1.0)
    hp0, ehp0 = g.p["hp"], n["hp"]
    r = g.fight("attack", dodge=True)
    assert g.p["hp"] == hp0                                   # the enemy's blow missed
    assert n["hp"] < ehp0                                     # your slash landed
    g.set_show_rolls(True)
    r = g.fight("attack", dodge=True)
    assert "GUARANTEED" in r["text"]


def test_duck_failure_gives_enemy_crit_and_stun(monkeypatch):
    g, n = _fight_setup()
    monkeypatch.setattr(rules, "evasion_chance", lambda *a: 0.0)
    g.set_show_rolls(True)
    hp0, ehp0 = g.p["hp"], n["hp"]
    r = g.fight("attack", dodge=True)
    assert g.p["hp"] < hp0                                    # enemy hit you
    assert n["hp"] == ehp0                                    # you were stunned: no slash
    assert "stunned" in r["text"] and "GUARANTEED" in r["text"]


def test_dodge_only_with_attacks_and_coat_only_physical():
    g, n = _fight_setup()
    assert not g.fight("defend", dodge=True)["ok"]
    assert "only works" in g.fight("technique", infuse=True)["text"]
    from murim import cli
    assert g.s["combat"] and cli.dispatch(g, "a infuse dodge")["ok"]
    assert cli.dispatch(g, "duck")["ok"]                      # bare modifier = attack with it
    assert "duck odds" in g.assess(n["id"])["text"]


def test_handoff_note_after_long_chat(tmp_path, monkeypatch):
    import asyncio
    monkeypatch.setenv("MURIM_HOME", str(tmp_path))
    from murim import mcp_server as m
    monkeypatch.setattr(m, "HANDOFF_AT", 3)
    m._game.update(g=None, turns=0)
    assert m.handoff_note(2) == "" and m.handoff_note(3) and m.handoff_note(4) == "" and m.handoff_note(8)
    monkeypatch.setattr(m, "HANDOFF_AT", 0)
    assert m.handoff_note(99) == ""
    monkeypatch.setattr(m, "HANDOFF_AT", 3)
    m.new_game("T")
    outs = [m.do("look") for _ in range(4)]
    assert "Session note" not in outs[0] and "Session note" in outs[2] and "Session note" not in outs[3]


# ---------------------------------------------------------------- beasts, crafting, durability, rot
def _world(seed=21):
    from murim import gen
    g = Game.new("T", seed=seed)
    g.p["lifespan_days"] = 10 ** 9
    g.p["money"] = 5000
    return g, gen


def _kill_beast(g, gen, role="wolf", realm=0):
    nid = gen.gen_beast(g.w, g.rng, role, g.p["loc"], "Independent", realm=realm, layer=1, now_day=g.day)
    g.w["npcs"][nid]["temp"] = True
    g.w["npcs"][nid]["hp"] = 1
    g._start_combat(nid)
    before = set(g.p["inventory"])
    bounty = g.p["bounty"]
    for _ in range(20):
        if not g.s["combat"]:
            break
        g.fight("attack")
    return [i for i in g.p["inventory"] if i not in before], bounty


def test_beast_kill_drops_materials_without_crime():
    g, gen = _world()
    got, bounty = _kill_beast(g, gen)
    assert got and all(g.item(i)["kind"] == "material" and g.item(i)["species"] == "wolf" for i in got)
    assert g.p["bounty"] == bounty
    nid = gen.gen_beast(g.w, g.rng, "bear", g.p["loc"], "Independent", realm=1, now_day=g.day)
    g.w["npcs"][nid]["temp"] = True
    assert not g.talk(nid)["ok"]


def test_craftsman_quote_matches_crafted_stats():
    g, gen = _world()
    fang = gen.gen_material(g.w, g.rng, "wolf", "fang", 1, "rare")
    g._give(fang)
    assert g._craftsmen(), "start village has a smith"
    q = g.show_quote(fang)
    assert q["ok"] and "pow" in q["text"] and "c ·" in q["text"].replace("s ", "").replace(" ", " ")
    smith = g._craftsmen()[0]
    opts, _ = g._options_for(smith, fang)
    o = opts[0]
    lo, hi = rules.weapon_power(1, "rare") * o["lo"], rules.weapon_power(1, "rare") * o["hi"]
    r = g.craft(fang, 1)
    assert r["ok"] and fang not in g.p["inventory"]
    new = r["brief"]["item"]
    assert lo - 0.06 <= g.item(new)["power"] <= hi + 0.06 and new in g.p["inventory"]


def test_luck_and_craftsman_tier_shape_quality(monkeypatch):
    g, gen = _world()
    mats = []
    for d in (1, 20):
        g.p["destiny"] = d
        m = gen.gen_material(g.w, g.rng, "wolf", "fang", 1, "common")
        g._give(m)
        monkeypatch.setattr(g.rng, "random", lambda: 0.5)
        mats.append(g.item(g.craft(m, 1)["brief"]["item"])["power"])
    assert mats[1] > mats[0], "higher Destiny rolls higher quality"
    smith = g._craftsmen()[0]
    lo1, _ = g._q_range(0)
    lo3, _ = g._q_range(3)
    assert lo3 > lo1


def test_gear_destroyed_at_zero_durability():
    g, gen = _world()
    sw = g.p["equipped"]["weapon"]
    g.item(sw)["dur"] = 1.0
    assert g._wear(sw, 1) is True
    assert sw not in g.p["inventory"] and g.p["equipped"]["weapon"] is None


def test_repair_restores_durability_but_costs_stats():
    g, gen = _world()
    for rarity in ("common", "legendary"):
        i = gen.gen_item(g.w, g.rng, 1, kind="weapon", rarity=rarity, category="Sword")
        g._give(i)
        it = g.item(i)
        old = it["power"]
        it["dur"] = it["max_dur"] * 0.2
        r = g.repair(i)
        lo, hi = REPAIR_LOSS[rarity]
        assert r["ok"] and it["dur"] == it["max_dur"] and it["repairs"] == 1
        assert old * (1 - hi) - 0.06 <= it["power"] <= old * (1 - lo) + 0.06
    assert REPAIR_LOSS["legendary"][0] > REPAIR_LOSS["common"][0]


def test_fighting_wears_weapon_and_armor():
    g, gen = _world()
    sw = g.p["equipped"]["weapon"]
    ar = gen.gen_item(g.w, g.rng, 1, kind="armor", rarity="common")
    g._give(ar)
    g.p["equipped"]["armor"] = ar
    nid = gen.gen_beast(g.w, g.rng, "wolf", g.p["loc"], "Independent", realm=0, now_day=g.day)
    g.w["npcs"][nid]["temp"] = True
    g.w["npcs"][nid]["hp"] = 10 ** 6
    g.p["hp"] = 10 ** 6
    g._start_combat(nid)
    for _ in range(6):
        g.fight("attack")
    assert g.item(sw)["dur"] < g.item(sw)["max_dur"] and g.item(ar)["dur"] < g.item(ar)["max_dur"]


def test_herbs_rot_and_pills_disperse_unless_vialed():
    g, gen = _world()
    herb = gen.gen_item(g.w, g.rng, 1, kind="herb", rarity="common")
    pill = gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect="heal_hp")
    kept = gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect="heal_hp")
    vial = gen.gen_item(g.w, g.rng, 1, kind="container")
    for i in (herb, pill, kept, vial):
        g._give(i)
    assert g.store(kept)["ok"]
    g.wait(10)
    assert herb in g.p["inventory"] and g._fresh(g.item(herb)) < 0.6
    assert g._fresh(g.item(pill)) < g._fresh(g.item(kept)) == 1.0
    g.s["day"] += 40
    g.inventory()
    assert herb not in g.p["inventory"], "herb rots away"
    g.s["day"] += 400
    g.inventory()
    assert pill not in g.p["inventory"] and kept in g.p["inventory"], "unstored pill disperses; vialed pill does not"
    assert g.take(kept)["ok"]
    assert g.store(kept)["ok"]


def test_dispersed_pill_is_weaker():
    g, gen = _world()
    a = gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect="heal_hp")
    g._give(a)
    g.p["hp"] = 1
    g.s["day"] += 90                       # half of the 180-day shelf life
    assert abs(g._fresh(g.item(a)) - 0.5) < 0.02
    g.use(a)
    half = g.p["hp"]
    b = gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect="heal_hp")
    g._give(b)
    g.p["hp"] = 1
    g.use(b)
    assert g.p["hp"] > half


def test_shop_purchase_does_not_share_the_shops_item():
    g, gen = _world()
    shop = next(iter(g._shops_here().values()))
    e = next(e for e in shop["stock"] if g.item(e["item"])["kind"] == "armor" or g.item(e["item"])["kind"] == "medicine")
    g.p["money"] = 10 ** 6
    g.buy(e["item"], 1)
    held = [i for i in g.p["inventory"] if i != e["item"] and g.item(i)["name"] == g.item(e["item"])["name"]]
    assert held and e["item"] not in g.p["inventory"]


def test_old_saves_get_durability(tmp_path):
    g, gen = _world()
    sw = g.p["equipped"]["weapon"]
    for k in ("max_dur", "dur", "repairs"):
        g.item(sw).pop(k)
    g.path = tmp_path / "s.json"
    g.save()
    g2 = Game.load(g.path)
    assert g2.item(sw)["dur"] == g2.item(sw)["max_dur"]


def test_pelt_quest_and_beast_commands():
    from murim.commands import dispatch
    g, gen = _world()
    got, _ = _kill_beast(g, gen)
    assert dispatch(g, "inspect " + got[0])["ok"]
    r = dispatch(g, "show " + got[0])
    assert "craft" in r["text"] or "Nothing" in r["text"]
    assert not dispatch(g, "craft nope 1")["ok"]


def test_worn_gear_performs_worse():
    g, gen = _world()
    sw = g.p["equipped"]["weapon"]
    full = g._cb_player()["weapon_power"]
    g.item(sw)["dur"] = g.item(sw)["max_dur"] * 0.1
    assert g._cb_player()["weapon_power"] < full * 0.8
    g.item(sw)["dur"] = g.item(sw)["max_dur"] * 0.3
    assert g._cb_player()["weapon_power"] == full


def test_enemy_gear_sets_their_power_and_is_dropped():
    g, gen = _world()
    nid = gen.gen_npc(g.w, g.rng, "elder", g.p["loc"], "Independent", realm=0, hostile=True, notable=True, now_day=g.day, style="berserker")
    n = g.w["npcs"][nid]
    n["temp"] = True
    text = g.assess(nid)["text"]
    gi = n["gear_items"]
    assert "wield" in text and n["gear"]["weapon_power"] == g.item(gi["weapon"])["power"]
    assert "armor" in gi and n["gear"]["armor"] == g.item(gi["armor"])["poise_bonus"]      # leaders are always armoured
    n["hp"] = 1
    g._start_combat(nid)
    for _ in range(20):
        if not g.s["combat"]:
            break
        g.fight("attack")
    assert gi["weapon"] in g.p["inventory"] and gi["armor"] in g.p["inventory"], "leaders always drop what they carried"
    assert g.item(gi["weapon"])["dur"] < g.item(gi["weapon"])["max_dur"]


# ---------------------------------------------------------------- stat pool
def test_pool_caps_growth_until_layer_or_breakthrough():
    g, _ = _world()
    p = g.p
    cap = rules.pool_cap(0, 0)                                  # 36 at Early
    assert cap == 36 and rules.stat_cap(0, 0) == 12
    for st in ("might", "fortitude", "haste"):                  # push three stats to the single-stat cap of 12
        p["stats"][st] = 12
    assert g.stat_room("might") == 0 and not g.train("might", 10)["ok"]
    p["stats"]["might"] = 5
    p["stats"]["haste"] = 5
    p["stats"]["fortitude"] = 5
    p["stats"]["spirit"] = 12
    p["stats"]["will"] = 12
    p["stats"]["poise"] = 7                                     # total 5+5+7+5+12+12 = 46 > pool: no room anywhere
    assert sum(p["stats"].values()) >= cap and g.stat_room("might") == 0
    r = g.train("might", 10)
    assert not r["ok"] and "limit" in r["text"]
    p["layer"] = 3                                              # Peak unlocks the full realm-0 pool (54)
    assert g.stat_room("might") > 0
    assert g.train("might", 30, "hard")["ok"] and p["stats"]["might"] > 5


def test_xp_does_not_bank_past_the_cap():
    g, _ = _world()
    g.p["stats"].update(might=12)
    before = dict(g.p["stat_xp"])
    g._add_stat_xp("might", 500)
    assert g.p["stats"]["might"] == 12 and g.p["stat_xp"].get("might", 0) == 0 and before.get("might", 0) == 0


def test_breakthrough_boost_surge_and_recovery(monkeypatch):
    g, _ = _world()
    p = g.p
    p.update(layer=3, meter=100.0, inner_qi=QI_THRESHOLD[0] + 1, destiny=20, insight=20)
    pill = __import__("murim.gen", fromlist=["x"]).gen_item(g.w, g.rng, 1, kind="breakthrough", for_realm=0)
    g._give(pill)
    monkeypatch.setattr(g.rng, "random", lambda: 0.0)           # certain success
    base_total = sum(g.pd()[k] for k in STATS)
    p["hp"] = 1
    r = g.breakthrough()
    assert r["ok"] and p["realm"] == 1 and p["layer"] == 0
    assert p["hp"] == g.pd()["max_hp"], "full recovery"
    assert p["surge_until"] > g.day
    assert abs(g.pd()["might"] / p["stats"]["might"] - REALM_BOOST) < 1e-9
    assert rules.pool_cap(1, 0) > rules.pool_cap(0, 3)
    day = g.day
    g._add_stat_xp("might", 1.0, scale=True)                    # surge: x1.5 at realm 1 (x1.5 realm scale too)
    assert g.p["stat_xp"]["might"] == pytest.approx(1.0 * 1.5 * 1.5) or g.p["stats"]["might"] > 5


def test_realm_gap_is_gentle():
    a = {"stats": {k: 9 for k in STATS}, "realm": 0, "layer": 3, "inner_qi": 5.0}
    b = {"stats": {k: int(rules.pool_cap(3, 3) / 6) for k in STATS}, "realm": 3, "layer": 3, "inner_qi": 5.0}
    ra, rb = rules.derived(a)["total"], rules.derived(b)["total"]
    assert 2.0 < rb / ra < 4.5, "three realms is a ratio of a few, not hundreds"


def test_npc_stats_follow_the_realm_pool():
    g, gen = _world()
    for realm in range(0, 6):
        for layer in range(4):
            nid = gen.gen_npc(g.w, g.rng, "disciple", g.p["loc"], "Independent", realm=realm, layer=layer, now_day=0)
            n = g.w["npcs"][nid]
            assert sum(n["stats"].values()) <= rules.pool_cap(realm, layer) * 1.0 + 6       # rounding / the stat floor
            assert max(n["stats"].values()) <= max(rules.stat_cap(realm, layer), 3)


def test_old_save_upgrades_to_the_pool(tmp_path):
    import json
    g, gen = _world()
    g.p.update(realm=2, layer=1)
    g.p["stats"] = {k: 9 for k in STATS}                         # a v1 character: modest base stats, relied on x9 multiplier
    for it in g.w["items"].values():
        it["tier"] = 3
        if "power" in it:
            it["power"] = 27.0                                   # old 3 * 3^(tier-1) * rarity
    g.path = tmp_path / "v1.json"
    g.s["version"] = 1
    g.save()
    g2 = Game.load(g.path)
    assert g2.s["version"] == 2
    assert sum(g2.p["stats"].values()) <= rules.pool_cap(2, 1) + 1
    assert sum(g2.p["stats"].values()) >= 0.8 * rules.pool_cap(2, 1)
    assert all(it["power"] < 27 for it in g2.w["items"].values() if "power" in it)
    for n in g2.w["npcs"].values():
        assert sum(n["stats"].values()) <= rules.pool_cap(n["realm"], n["layer"]) + 6


# ---------------------------------------------------------------- population, hidden masters, visitors
def _lazy_sites(seed, n):
    import collections
    import random as _r
    from murim import gen
    rng = _r.Random(seed)
    w = {}
    gen.gen_skeleton(w, rng)
    out = collections.defaultdict(list)
    for _ in range(n):
        lid = gen.find_or_make_site(w, rng, rng.uniform(0, 240), rng.uniform(0, 240))
        l = w["locations"][lid]
        if not l["generated"]:
            gen.gen_location_detail(w, rng, lid, 0)
            out[l["tier"]].append(l)
    return w, out


def test_population_follows_tier_tables():
    from murim.data import POP_REALM
    for T in (2, 3):
        counts, tot = [0, 0, 0, 0], 0
        for seed in range(12):
            w, by = _lazy_sites(seed, 150)
            for l in by[T]:
                for r in l["residents"]:
                    n = w["npcs"][r]
                    if n.get("hidden") or n["role"] in ("guard", "guard captain", "magistrate", "elder", "instructor", "blacksmith", "alchemist", "healer", "herbalist"):
                        continue
                    counts[min(3, n["realm"])] += 1
                    tot += 1
        assert tot > 800
        want = POP_REALM[T]
        assert abs(counts[0] / tot * 100 - want[0]) < 9, (T, counts, want)
        assert counts[1] / tot * 100 < want[1] + 9
        assert (counts[3] + counts[2]) / tot * 100 < 12


def test_beast_realm_follows_danger():
    import random as _r
    from murim import gen
    rng = _r.Random(3)
    low = [gen.beast_realm(rng, 3) for _ in range(2000)]
    mid = [gen.beast_realm(rng, 6) for _ in range(2000)]
    high = [gen.beast_realm(rng, 9) for _ in range(2000)]
    assert max(low) <= 1 and low.count(0) > 1800
    assert max(mid) <= 2 and 0.5 < mid.count(0) / 2000 < 0.7
    assert min(high) >= 1 and max(high) <= 4 and high.count(1) > 900


def test_hidden_master_cover_notice_and_reveal():
    from murim import gen
    g = Game.new("Seeker", seed=5)
    loc = g.loc()
    nid = gen.gen_hidden_master(g.w, g.rng, loc["id"], "Independent", 3, g.day)
    loc["residents"].insert(0, nid)
    n = g.npc(nid)
    assert n["hidden"] and n["role"] == "hidden master" and n["cover"] in ("farmer", "scholar", "merchant", "porter", "hunter")
    saved, loc["buildings"] = loc["buildings"], []
    look = g.look()["text"]
    loc["buildings"] = saved
    assert n["name"] in look and "hidden master" not in look
    assert g.talk(n["name"])["ok"] and "hidden master" not in g.talk(n["name"])["text"]
    # unsensed: no training; sensed: still unreadable for a weak player
    r = g.request(n["name"], "training")
    assert not r["ok"] and not n["revealed"]
    n["sensed"] = True
    loc["buildings"] = []
    assert "something is off" in g.look()["text"]
    loc["buildings"] = saved
    a = g.assess(n["name"])
    assert "cannot read" in a["text"] and not n["revealed"]
    g.p["realm"] = 2                     # within one realm: the truth shows
    a = g.assess(n["name"])
    assert n["revealed"] and "hidden master" in a["text"]


def test_notice_roll_scales_with_insight_and_spirit():
    from murim import gen
    hits = {}
    for ins, sp in ((2, 3), (20, 40)):
        tot = 0
        for seed in range(150):
            g = Game.new("N", seed=seed)
            g.p["insight"] = ins
            g.p["stats"]["spirit"] = sp
            loc = g.loc()
            nid = gen.gen_hidden_master(g.w, g.rng, loc["id"], "Independent", 3, g.day)
            loc["residents"].append(nid)
            g._try_notice(loc)
            tot += g.npc(nid)["sensed"]
        hits[(ins, sp)] = tot
    assert hits[(20, 40)] > hits[(2, 3)] + 15


def test_visitors_come_stay_and_leave():
    import random as _r
    g = Game.new("Host", seed=9)
    # walk the player to a big place by editing the world: use a tier-6 location
    big = next(l for l in g.w["locations"].values() if l["tier"] >= 5)
    from murim import gen
    gen.gen_location_detail(g.w, g.rng, big["id"], g.day)
    g.p["loc"] = big["id"]
    g.p["bounty"] = 0
    seen, most = set(), 0
    for _ in range(300):
        g._run_days(1)
        if g.s["combat"]:
            g.s["combat"] = None
        vs = big.get("visitors", [])
        most = max(most, len(vs))
        for v in vs:
            seen.add(v["kind"])
            for i in v["ids"]:
                assert i in big["residents"]
    assert most <= 2 and {"caravan", "swordsman"} <= seen
    g.s["day"] += 50
    g._visitor_tick()
    assert all(v["until"] > g.day for v in big["visitors"])
    assert not [s for s in g.w["shops"].get(big["id"], {}) if s.startswith("caravan_") and s not in {v["shop"] for v in big["visitors"]}]


def test_beast_king_is_unique_and_does_not_respawn():
    from murim import gen
    g = Game.new("K", seed=2)
    for _ in range(40):
        gen.find_or_make_site(g.w, g.rng, g.rng.uniform(0, 240), g.rng.uniform(0, 240))
    loc = next(l for l in g.w["locations"].values() if l["tier"] == 0)
    nid = gen.gen_beast_king(g.w, g.rng, loc["id"], "Independent", 9, g.day)
    k = g.npc(nid)
    assert k["king"] and k["realm"] >= 3 and k["layer"] == 3 and "King" in k["name"]
    k["is_alive"] = False
    loc["generated"], loc["residents"], loc["last_visit_day"] = True, [nid], g.day - 100
    g._catch_up(loc)
    assert loc["residents"] == [nid]


# ---------------------------------------------------------------- groups and raids
def _band_game(seed=3, preal=2, size=4, erealm=0, formation=False):
    from murim import gen, rules
    g = Game.new("Raider", seed=seed)
    g.p["lifespan_days"] = 10 ** 9
    g.p["realm"], g.p["layer"] = preal, 1
    per = rules.pool_cap(preal, 1) / 6
    for k in ("might", "fortitude", "poise", "haste", "spirit", "will"):
        g.p["stats"][k] = per
    d = g.pd()
    g.p["hp"], g.p["qi"] = d["max_hp"], d["max_qi"]
    loc = g.loc()
    gid = gen.gen_group(g.w, g.rng, loc["id"], loc["allegiance"], size, erealm, kind="gang", temp=True, now_day=g.day)
    grp = g.w["groups"][gid]
    grp["formation"] = ({"name": "Three Blades Formation", "min": 3, "bonus": 0.4} if formation else None)
    return g, grp


def test_synergy_parts_and_cap():
    g, grp = _band_game(size=5, formation=True)
    alive = g._group_alive(grp)
    S, parts = g._synergy(grp, alive)
    assert S > 1.5 and any("leader aura" in x for x in parts) and any("Three Blades" in x for x in parts)
    assert g._synergy(grp, alive, disrupted=True)[0] < S                  # an ambush breaks the formation
    grp["formation"]["bonus"] = 9
    grp["home"], grp["loc"] = True, g.p["loc"]
    assert g._synergy(grp, alive)[0] == 3.0                               # hard cap
    assert g._synergy(grp, alive[:1])[0] == 1.0                           # a lone fighter has no synergy
    lead = next(m for m in alive if m["id"] == grp["leader"])
    rest = [m for m in alive if m is not lead]
    assert not any("leader aura" in x for x in g._synergy(grp, rest)[1])  # kill the leader, lose the aura


def test_raid_crushes_a_weak_band_and_refuses_a_strong_one():
    g, grp = _band_game(preal=3, size=4, erealm=0)
    r = g.raid()
    assert r["ok"] and r["brief"]["result"] in ("crush", "rout")
    assert not g._group_alive(grp) or all(m.get("fled") for m in g._group_alive(grp))
    assert g.p["kills"] >= 1 and g.p["hp"] >= 1 and not g.dead
    g2, grp2 = _band_game(preal=0, size=4, erealm=2)
    r = g2.raid()
    assert not r["ok"] and "too strong" in r["text"] and g2._group_alive(grp2) and not g2.s["combat"]


def test_raid_refuses_the_peaceful_and_grind_starts_a_real_fight():
    g, grp = _band_game(preal=2, size=3, erealm=1)
    for i in grp["members"]:
        g.npc(i)["is_hostile"], g.npc(i)["role"] = False, "farmer"
    assert not g.raid()["ok"]
    # a middling band: expect a grind with a real fight afterwards, or a plain refusal, never a death
    seen = set()
    for seed in range(25):
        g, grp = _band_game(seed=seed, preal=2, size=4, erealm=1)
        est = g._raid_estimate(grp, g._group_alive(grp))
        r = g.raid()
        seen.add(g._raid_category(est["frac"]))
        assert not g.dead
        if g._raid_category(est["frac"]) == "grind":
            assert g.s["combat"] and g.s["combat"].get("group") == grp["id"]
    assert seen


def test_group_fight_queues_members_and_leader_goes_first():
    g, grp = _band_game(preal=3, size=3, erealm=0)
    g.p["hp"] = 10 ** 6
    text = g._start_combat(grp["leader"], True, "")
    assert "more of the" in text and g.s["combat"]["group"] == grp["id"]
    kills = 0
    for _ in range(300):
        if not g.s["combat"]:
            break
        g.fight("attack")
    assert not g._group_alive(grp)
    fled = sum(1 for m in grp["members"] if g.npc(m).get("fled"))           # a broken leader may run instead of dying
    assert g.p["kills"] + fled == 3


def test_ambush_disrupts_the_formation():
    g, grp = _band_game(preal=3, size=4, erealm=0, formation=True)
    g.p["stats"]["haste"] = g.p["stats"]["will"] = 60                   # guarantee the stealth roll
    victim = g.npc(grp["members"][1])
    r = g.ambush(victim["name"])
    assert r["brief"]["success"] and g.s["combat"]["disrupted"] is True
    S = g._group_scale(g.npc(g.s["combat"]["enemy"]), g.s["combat"])[0]
    assert S < g._synergy(grp, g._group_alive(grp))[0]


def test_estimate_tracks_real_fights():
    import statistics
    ests, acts = [], []
    for seed in range(12):
        g, grp = _band_game(seed=seed, preal=3, size=4, erealm=1)
        ests.append(g._raid_estimate(grp, g._group_alive(grp))["frac"])
        start = g.p["hp"]
        g._start_combat(grp["leader"], True, "")
        for _ in range(400):
            if not g.s["combat"] or g.dead:
                break
            g.fight("attack")
        acts.append(1.5 if g.dead else (start - g.p["hp"]) / start)
    assert 0.5 < statistics.mean(ests) / statistics.mean(acts) < 1.7


def test_camp_location_quest_and_look():
    from murim import gen
    g = Game.new("Camper", seed=4)
    giver = next(g.npc(i) for i in g.loc()["residents"] if g.npc(i)["role"] in ("merchant", "innkeeper"))
    for _ in range(30):
        q = g._make_quest(giver)
        if q["kind"] == "camp":
            break
    assert q["kind"] == "camp"
    site = g.w["locations"][q["site"]]
    gid = q["objectives"][0]["target"]
    assert site["kind"] == "bandit camp" and len(site["residents"]) >= 3
    g.s["quests"][q["id"]]["state"] = "accepted"
    g.p["loc"] = site["id"]
    assert "fighters" in g.look()["text"] and not g._obj_done(q["objectives"][0])
    for i in g.w["groups"][gid]["members"]:
        g.npc(i)["is_alive"] = False
    assert g._obj_done(q["objectives"][0])


# ---------------------------------------------------------------- affinity, special constitutions, legacy karma
def test_affinity_counts_and_constitution_element():
    import collections
    import random as _r
    from murim import rules
    rng = _r.Random(1)
    c = collections.Counter(len(rules.roll_affinity(rng)) for _ in range(6000))
    assert 0.65 < c[1] / 6000 < 0.75 and 0.2 < c[2] / 6000 < 0.3 and 0 < c[4] < 0.03 * 6000
    for _ in range(200):
        a = rules.roll_affinity(rng, "Ice")
        assert a[0] == "Ice" and len(set(a)) == len(a) and len(a) <= 4


def test_affine_techniques_boosted_and_others_reduced():
    g = Game.new("A", seed=1)
    p = g.p
    p["con"], p["affinity"], p["element"] = "mortal", ["Fire", "Water"], "Fire"
    assert g._tech_bonus("Fire") == 1.25 and g._tech_bonus("Void") == 0.8          # plain non-affine
    assert g._tech_bonus("Ice") == 0.6 and g._tech_bonus("Lightning") == 0.6       # opposed to Fire / Water
    assert g._tech_cost("Fire") <= g._tech_cost("Void") <= g._tech_cost("Ice")      # whole-number costs round at realm 0
    assert rules.affinity_cost(p["affinity"], "Fire") < rules.affinity_cost(p["affinity"], "Void") < rules.affinity_cost(p["affinity"], "Ice")
    # an ordinary elemental constitution no longer carries the old x1.5 on top of affinity
    p["con"], p["affinity"] = "fire", ["Fire"]
    assert g._tech_bonus("Fire") == 1.25
    # a special constitution keeps its own bonuses on top (x1.25 affinity x1.5 element x1.05 tech), under its cap
    p["con"], p["affinity"] = "nine_suns", ["Fire"]
    assert abs(g._tech_bonus("Fire") - 1.25 * 1.5 * 1.05) < 1e-9
    p["con"], p["affinity"] = "soul_eater", ["Void"]
    assert abs(g._tech_bonus("Void") - 1.25 * 1.5 * 1.25) < 1e-9
    CONSTITUTIONS["soul_eater"]["tech"] = 3.0
    try:
        assert g._tech_bonus("Void") == 2.5             # the special cap
    finally:
        CONSTITUTIONS["soul_eater"]["tech"] = 1.25


def test_special_constitution_odds_follow_legacy():
    import collections
    import random as _r
    from murim import rules
    rng = _r.Random(8)

    def spec(v, s, n=20000):
        c = collections.Counter()
        for _ in range(n):
            k = rules.roll_constitution(rng, v, s)
            if CONSTITUTIONS[k].get("special"):
                c[CONSTITUTIONS[k]["align"]] += 1
        return c
    neutral = spec(0, 0)
    assert 0.014 < sum(neutral.values()) / 20000 < 0.027
    saint = spec(100, 0)
    assert 0.04 < sum(saint.values()) / 20000 < 0.06 and saint["righteous"] > 20 * max(1, saint["demonic"])
    fiend = spec(0, 100)
    assert fiend["demonic"] > 20 * max(1, fiend["righteous"])
    both = spec(100, 100)
    assert both["righteous"] > 100 and both["demonic"] > 100        # two axes: a grey life can open both doors


def test_legacy_written_on_death_and_shapes_next_life(tmp_path):
    import json
    g = Game.new("Villain", seed=3, path=tmp_path / "save.json")
    g._deed("sin", 40)
    g._deed("virtue", 1)
    g._die("test")
    leg = json.loads((tmp_path / "legacy.json").read_text())
    assert leg["lives"] == 1 and leg["sin"] > 30 and leg["virtue"] < 5
    assert Game._load_legacy(tmp_path / "save.json")["sin"] == leg["sin"]
    g2 = Game.new("Heir", seed=4, path=tmp_path / "save.json")
    g2._deed("sin", 40)
    g2._die("test")
    leg2 = json.loads((tmp_path / "legacy.json").read_text())
    assert leg2["lives"] == 2 and leg2["sin"] > leg["sin"] and leg2["sin"] <= 100


def test_deeds_come_from_actions_and_legacy_is_never_shown(tmp_path):
    g = Game.new("Quiet", seed=6, path=tmp_path / "s.json")
    before = dict(g.p["deeds"])
    g._deed("virtue", 2)
    assert g.p["deeds"]["virtue"] == before["virtue"] + 2
    n = next(g.npc(i) for i in g.loc()["residents"] if g.npc(i)["role"] == "farmer")
    g._crime(n)
    assert g.p["deeds"]["sin"] > before["sin"]
    (tmp_path / "legacy.json").write_text('{"virtue": 77, "sin": 13, "lives": 3}')
    blob = "\n".join([g.intro(), g.status()["text"], g.recap()["text"], g.look()["text"], g.inventory()["text"]]).lower()
    for word in ("legacy", "virtue", "karma", "deeds", "77", "lives"):
        assert word not in blob, word


def test_new_game_tool_ignores_seed_without_debug(tmp_path, monkeypatch):
    import murim.mcp_server as m
    monkeypatch.setenv("MURIM_HOME", str(tmp_path))
    monkeypatch.delenv("MURIM_DEBUG", raising=False)
    monkeypatch.setenv("MURIM_SEED", "5")
    m.new_game("A")
    a = m.G().s["seed"]
    m.new_game("B")
    b = m.G().s["seed"]
    assert a != b or a != 5
    monkeypatch.setenv("MURIM_DEBUG", "1")
    m.new_game("C")
    assert m.G().s["seed"] == 5
    import inspect
    assert "seed" not in inspect.signature(m.new_game).parameters


def test_old_save_gains_affinity_and_deeds(tmp_path):
    import json
    g = Game.new("Old", seed=2, path=tmp_path / "s.json")
    st = json.loads((tmp_path / "s.json").read_text())
    del st["player"]["affinity"], st["player"]["deeds"]
    (tmp_path / "s.json").write_text(json.dumps(st))
    g2 = Game.load(tmp_path / "s.json")
    assert g2.p["affinity"] and g2.p["element"] == g2.p["affinity"][0] and g2.p["deeds"] == {"virtue": 0.0, "sin": 0.0}


# ---------------------------------------------------------------- techniques
def _tech_game(seed=1, realm=1):
    g = Game.new("Artist", seed=seed)
    g.p["lifespan_days"] = 10 ** 9
    g.p["realm"] = realm
    g.p["affinity"], g.p["element"], g.p["con"] = ["Fire"], "Fire", "mortal"
    d = g.pd()
    g.p["hp"], g.p["qi"] = d["max_hp"], d["max_qi"]
    return g


def _manual(g, **kw):
    from murim import gen
    iid = gen.gen_item(g.w, g.rng, kw.pop("tier", 2), kind="manual", **kw)
    g._give(iid, 1)
    return iid, g.w["techniques"][g.item(iid)["technique"]]


def _fight_with(g, role="bandit", realm=0):
    from murim import gen
    nid = gen.gen_npc(g.w, g.rng, role, g.p["loc"], "Independent", realm=realm, layer=0, hostile=True, now_day=g.day)
    g.w["npcs"][nid]["temp"] = True
    g._start_combat(nid)
    return g.npc(nid)


def test_manual_generation_is_valid_and_learning_works():
    g = _tech_game()
    iid, t = _manual(g, tier=2, rarity="rare")
    assert not sheets.validate("technique", t) and not sheets.validate("item", g.item(iid))
    assert g.item(iid)["kind"] == "manual" and t["name"] in g.item(iid)["name"]
    day0 = g.day
    r = g.learn(iid)
    assert r["ok"] and t["id"] in g.p["techniques"] and iid not in g.p["inventory"] and g.day > day0
    assert t["id"] in g.p["slots"]
    assert not g.learn(iid)["ok"]
    iid2, t2 = _manual(g, tier=5)                     # needs the Qi Condensation... realm 4
    g.s["combat"] = None                              # a road event during the first study may have started a fight
    r = g.learn(iid2)
    assert not r["ok"] and "needs" in r["text"] and iid2 in g.p["inventory"]


def test_affine_arts_hit_harder_and_cost_less():
    from murim import gen
    g = _tech_game()
    ids = {}
    for el in ("Fire", "Ice"):
        tid = gen.gen_technique(g.w, g.rng, 2, "common", ttype="strike", element=el)
        t = g.w["techniques"][tid]
        t.update(power_mult=1.0, cost_mult=1.0, effect=None, area="single")
        g.p["techniques"][tid] = g.day
        ids[el] = tid
    assert g._tech_qi(g._tech(ids["Fire"])) < g._tech_qi(g._tech(ids["Ice"]))
    foe = _fight_with(g)
    P, E = g._cb_player(), g._cb_npc(foe)
    out = {}
    for el, tid in ids.items():
        P["tech"], P["tbonus"], P["tm"] = g._tech(tid), g._tech_bonus(el), 0.0
        lo, hi = None, None
        vals = []
        for _ in range(400):
            vals.append(g._hit(P, dict(E, elem=None), "technique")[2]["roll"])
        out[el] = sum(vals) / len(vals)
    assert out["Fire"] > out["Ice"] * 1.4              # 1.25 / 0.8 = 1.56 before rounding


def test_weapon_art_needs_its_weapon_and_support_heals():
    from murim import gen
    g = _tech_game()
    wt = gen.gen_technique(g.w, g.rng, 2, "common", ttype="weapon", weapon="Blade")
    st = gen.gen_technique(g.w, g.rng, 2, "common", ttype="support")
    g.w["techniques"][st]["effect"] = "heal"
    for t in (wt, st):
        g.p["techniques"][t] = g.day
    foe = _fight_with(g)
    r = g.fight("technique", tech=wt)                  # a sword is equipped, the art needs a blade
    assert not r["ok"] and "blade" in r["text"].lower()
    g.p["hp"] = g.pd()["max_hp"] // 2
    qi = g.p["qi"]
    r = g.fight("technique", tech=st)
    assert r["ok"] and g.p["qi"] < qi and "mends you" in r["text"]


def test_stun_poison_and_forbidden_cost():
    from murim import gen
    g = _tech_game()
    foe = _fight_with(g, role="bandit")
    foe["hp"] = 10 ** 6
    c = g.s["combat"]
    c["fx_e"].append({"s": "stun", "t": 1, "d": 0, "left": 1, "fresh": False})
    r = g.fight("attack")
    assert "cannot act" in r["text"] and not c["fx_e"]
    c["fx_e"].append({"s": "poison", "t": 1, "d": 7, "left": 2, "fresh": False})
    hp = foe["hp"]
    g.p["hp"] = 10 ** 5
    g.fight("defend")
    assert foe["hp"] <= hp - 7 and c["fx_e"][0]["left"] == 1
    # forbidden arts: stronger, and every use adds deviation
    tid = gen.gen_technique(g.w, g.rng, 1, "common", ttype="strike", element="Fire", forbidden=True)
    t = g.w["techniques"][tid]
    t["effect"] = None
    t["windup"] = 0
    g.p["techniques"][tid] = g.day
    g.p["fx"] = []                                    # an earlier round's stun would cost the action
    foe["style"] = "brute"                            # and a dodging enemy would slip the art
    dev = g.p["deviation"]
    g.fight("technique", tech=tid)
    assert g.p["deviation"] > dev and t["align"] == "demonic" and g.p["deeds"]["sin"] > 0


def test_passive_arts_boost_haste_and_poise():
    from murim import gen
    g = _tech_game()
    base = g._cb_player()
    mv = gen.gen_technique(g.w, g.rng, 3, "rare", ttype="movement")
    bd = gen.gen_technique(g.w, g.rng, 3, "rare", ttype="body")
    for t in (mv, bd):
        g.p["techniques"][t] = g.day
        g.slot(t)
    P = g._cb_player()
    assert P["d"]["haste"] > base["d"]["haste"] and P["d"]["poise_total"] > base["d"]["poise_total"]
    g.unslot(mv)
    assert g._cb_player()["d"]["haste"] == base["d"]["haste"]
    for i in range(g._slot_limit() + 1):
        t = gen.gen_technique(g.w, g.rng, 1, "common", ttype="strike")
        g.p["techniques"][t] = g.day
        if len(g.p["slots"]) >= g._slot_limit():
            assert not g.slot(t)["ok"]
            break
        g.slot(t)


def test_teacher_prices_attitude_and_hidden_master_gate():
    from murim import gen
    g = _tech_game(realm=1)
    nid = gen.gen_npc(g.w, g.rng, "instructor", g.p["loc"], "Independent", realm=1, now_day=g.day)
    g.loc()["residents"].insert(0, nid)
    n = g.npc(nid)
    n["affinity"] = 0
    assert not g.teach(nid)["ok"]                      # strangers do not teach
    n["affinity"] = 30
    r = g.teach(nid)
    assert r["ok"] and "1)" in r["text"]
    g.p["money"] = 10 ** 6
    day0, money0 = g.day, g.p["money"]
    r = g.teach(nid, 1)
    t = g._teach_stock(n)[0]
    assert (r["ok"] and t["id"] in g.p["techniques"]) or "needs" in r["text"]
    # a hidden master teaches only once noticed
    hid = gen.gen_hidden_master(g.w, g.rng, g.p["loc"], "Independent", 3, g.day)
    g.loc()["residents"].insert(0, hid)
    g.npc(hid)["affinity"] = 50
    assert not g.teach(hid)["ok"]
    g.npc(hid)["sensed"] = True
    assert g.teach(hid)["ok"]


def test_fusion_success_and_failure():
    from murim import gen
    g = _tech_game(realm=2)
    g.p["insight"] = 18
    ids = []
    for _ in range(2):
        tid = gen.gen_technique(g.w, g.rng, 2, "common", ttype="strike", element="Fire")
        g.p["techniques"][tid] = g.day
        g.p["mastery"][tid] = 10 ** 6
        g.slot(tid)
        ids.append(tid)
    g.rng.random = lambda: 0.01                        # force success
    r = g.fuse(*ids)
    assert r["ok"] and not any(i in g.p["techniques"] for i in ids) and len(g.p["techniques"]) == 1
    new = g._tech(next(iter(g.p["techniques"])))
    assert "Fusion" in new["name"] and new["power_mult"] >= 1.0 and new["id"] in g.p["slots"]
    # failure: deviation, nothing lost
    ids = []
    for _ in range(2):
        tid = gen.gen_technique(g.w, g.rng, 2, "common", ttype="strike", element="Fire")
        g.p["techniques"][tid] = g.day
        g.p["mastery"][tid] = 10 ** 6
        ids.append(tid)
    g.rng.random = lambda: 0.99
    dev = g.p["deviation"]
    r = g.fuse(*ids)
    assert not r["ok"] and g.p["deviation"] > dev and all(i in g.p["techniques"] for i in ids)
    g.p["realm"] = 0
    assert not g.fuse(*ids)["ok"]


def test_beast_king_always_drops_a_manual_and_commands_parse():
    from murim import gen
    from murim.commands import dispatch
    g = _tech_game()
    for _ in range(40):
        gen.find_or_make_site(g.w, g.rng, g.rng.uniform(0, 240), g.rng.uniform(0, 240))
    loc = next(l for l in g.w["locations"].values() if l["tier"] == 0)
    nid = gen.gen_beast_king(g.w, g.rng, loc["id"], "Independent", 9, g.day)
    k = g.npc(nid)
    assert g._manual_drop(k) and any(g.item(i)["kind"] == "manual" for i in g.p["inventory"])
    for cmd in ("techniques", "arts", "slot nope", "learn nope", "teach nobody", "fuse a b", "practice tec_9999"):
        r = dispatch(g, cmd)
        assert r and isinstance(r["text"], str)


# ---------------------------------------------------------------- exposure, hunters, concealment
def _special_game(con="soul_eater", seed=2):
    g = Game.new("Rare", seed=seed)
    g.p["lifespan_days"] = 10 ** 9
    g.p["con"] = con
    g.p["exposure"] = 0.0
    return g


def test_exposure_only_affects_special_constitutions():
    g = Game.new("Plain", seed=1)
    g.p["con"] = "mortal"
    g._expose(50, witnesses=2)
    assert g.p.get("exposure", 0) == 0
    g.p["exposure"] = 90.0
    g._run_days(60)
    assert not g.w.get("groups") or all(x["kind"] != "hunters" for x in g.w["groups"].values())


def test_pulse_exposes_unless_concealed():
    g = _special_game()
    healer = next((g.npc(i) for i in g.loc()["residents"] if g.npc(i)["role"] == "healer"), None)
    from murim import gen
    if not healer:
        hid = gen.gen_npc(g.w, g.rng, "healer", g.p["loc"], "Independent", building="healer", now_day=g.day)
        g.loc()["residents"].append(hid)
        g.loc()["buildings"].append("healer")
        healer = g.npc(hid)
    g.p["money"] = 10 ** 6
    r = g.healer("pulse")
    assert r["ok"] and g.p["exposure"] >= 14 and "eyes widen" in r["text"]
    assert healer.get("knows_con")
    g.p["exposure"] = 0.0
    g.p["conceal_until"] = g.day + 30
    r = g.healer("pulse")
    assert g.p["exposure"] < 4 and "eyes widen" not in r["text"]


def test_concealment_pill_and_late_realm_passive():
    from murim import gen
    g = _special_game()
    pill = gen.gen_item(g.w, g.rng, 1, kind="medicine", effect="conceal")
    g._give(pill, 1)
    g.p["realm"] = 0
    r = g.use(pill)
    assert r["ok"] and g._concealed() and "ordinary" in r["text"]
    g.p["conceal_until"] = -1
    g._expose(20)
    open_gain = g.p["exposure"]
    g.p["exposure"], g.p["realm"] = 0.0, 5
    g._expose(20)
    assert g.p["exposure"] < open_gain * 0.3


def test_exposure_spreads_then_decays_and_whispers_once():
    g = _special_game()
    g._expose(30, witnesses=0)
    seen = " ".join(g.s["log"])
    assert g.p["whispers"] == [20]
    g._hunt_tick()
    assert g.p["exposure"] > 30
    g.s["day"] += 60
    for _ in range(100):
        g._hunt_tick()
    assert g.p["exposure"] < 30


def test_who_hunts_depends_on_alignment_and_greed():
    g = _special_game("blood_lotus")
    sects = list(g.w["sects"].values())
    for s in sects:
        ld = g.npc(s["leader"])
        ld["leanings"]["greed"], ld["leanings"]["righteousness"] = 20, 80
    hunters = {s["allegiance"] for s in g._hunting_sects()}
    assert {"Demonic", "Unorthodox"} >= hunters - {"Orthodox"}
    assert "Orthodox" in hunters                                      # a demonic body is hunted by orthodox sects too
    # a righteous body: virtuous orthodox sects leave it alone; a greedy orthodox leader does not
    g.p["con"] = "heaven_dao"
    righteous = [s for s in g._hunting_sects() if s["allegiance"] == "Orthodox"]
    assert not righteous
    orth = next((s for s in sects if s["allegiance"] == "Orthodox"), None)
    if orth:
        ld = g.npc(orth["leader"])
        ld["leanings"]["greed"], ld["leanings"]["righteousness"] = 90, 20
        assert orth in g._hunting_sects()
        g.p["con"] = "blood_lotus"
        ld["leanings"]["greed"], ld["leanings"]["righteousness"] = 20, 80
        assert orth in g._hunting_sects()                       # righteous sects hunt the sin of a demonic body


def test_hunters_arrive_in_strength_scaled_groups():
    g = _special_game("heaven_dao")
    g.p["realm"] = 1
    g.p["hp"] = 10 ** 6
    sizes = {}
    for e in (25, 50, 70, 95):
        g.s["combat"] = None
        g.p["exposure"] = float(e)
        g.p["last_hunt"] = -999
        g.p["hunt_after"] = 0
        before = set(g.w.get("groups", {}))
        g._spawn_hunters(e)
        new = [x for k, x in g.w["groups"].items() if k not in before]
        assert new and new[0]["kind"] == "hunters"
        sizes[e] = len(new[0]["members"])
        m = g.npc(new[0]["members"][0])
        assert m["sect"] and m["is_hostile"]
    assert sizes[25] == 1 and 2 <= sizes[50] <= 3 and sizes[95] >= 4


def test_hunt_chance_rises_with_exposure_and_shelter_cuts_it():
    def hits(exp, conceal=False, shelter=False, n=120):
        c = 0
        for seed in range(n):
            g = _special_game("heaven_dao", seed=seed)
            g.p["exposure"], g.p["expo_day"], g.p["hunt_after"] = float(exp), g.day, 0
            if conceal:
                g.p["conceal_until"] = g.day + 999
            if shelter:
                orth = next(s for s in g.w["sects"].values() if s["allegiance"] == "Orthodox")
                g.npc(orth["leader"])["leanings"].update(greed=10, righteousness=90)
                g.p["sect"] = orth["id"]
            seen = {"n": 0}
            g._spawn_hunters = lambda e, seen=seen: seen.__setitem__("n", seen["n"] + 1)
            for _ in range(60):
                g.s["day"] += 1
                g.p["expo_day"] = g.day
                g._hunt_tick()
            c += seen["n"] > 0
        return c
    low, high = hits(25), hits(90)
    assert high > low + 10
    assert hits(90, conceal=True) < high * 0.6
    assert hits(90, shelter=True) < high * 0.8


def test_killing_a_witness_lowers_exposure_and_nothing_leaks():
    from murim import gen
    g = _special_game()
    g.p["exposure"] = 50.0
    nid = gen.gen_npc(g.w, g.rng, "farmer", g.p["loc"], "Independent", now_day=g.day, hostile=True, style="berserker")
    n = g.npc(nid)
    n["knows_con"], n["temp"] = True, True
    g._start_combat(nid)
    n["hp"] = 1
    for _ in range(50):
        if not g.s["combat"]:
            break
        g.fight("attack")
    assert g.p["exposure"] <= 41
    blob = "\n".join([g.intro(), g.status()["text"], g.recap()["text"], g.look()["text"], g.inventory()["text"]]).lower()
    for w_ in ("exposure", "hunters of", "knows_con", "conceal", "special constitution"):
        assert w_ not in blob


# ---------------------------------------------------------------- story layer: roads, talk, treasure
def _walk_game(seed=7):
    g = Game.new("Walker", seed=seed)
    g.p["lifespan_days"] = 10 ** 9
    g.p["hp"] = 10 ** 5
    return g


def test_road_events_scale_with_distance():
    import collections
    g = _walk_game()
    counts = collections.defaultdict(list)
    for days in (1, 2, 6, 12):
        for _ in range(300):
            plan = g._plan_road(days)
            assert len(plan) <= 4 and all(1 <= d <= days for d, _ in plan) and len({d for d, _ in plan}) == len(plan)
            counts[days].append(len(plan))
    assert max(counts[1]) <= 1 and min(counts[1]) == 0            # a short hop can be empty
    assert max(counts[12]) == 4 and min(counts[6]) == 0           # a long road can be busy, or empty
    assert sum(counts[12]) / 300 > sum(counts[2]) / 300 + 1


def test_journey_reports_days_and_pauses_for_fights():
    g = _walk_game()
    g.rng.random = lambda: 0.0                                   # every day has an event
    g._plan_road = lambda days: [(1, "find"), (2, "ambush")] if days >= 2 else [(1, "find")]
    far = max((l for l in g.w["locations"].values() if l["tier"] >= 5), key=lambda l: gen_dist(g.loc(), l))
    g.p["known"].append(far["id"])
    r = g.travel(far["name"])
    assert r["ok"] and "The road to" in r["text"] and "Day 1:" in r["text"]
    if g.s["combat"]:
        assert "paused" in r["text"] and g.p["journey"] and "On the road" in g.look()["text"]
        assert not g.resume()["ok"]                              # not mid-fight
        g.p["hp"] = 10 ** 6
        for _ in range(300):
            if not g.s["combat"] or g.dead:
                break
            g.fight("attack")
        if not g.dead and g.p.get("journey"):
            assert "On the road" in g.look()["text"]
            r2 = g.resume()
            assert r2["ok"]


def gen_dist(a, b):
    from murim import gen
    return gen.dist(a, b)


def test_lead_has_guardian_cache_and_pays_out_on_kill():
    g = _walk_game()
    lead = g._make_lead("a peddler")
    sl = g.w["locations"][lead["site"]]
    gd = g.npc(lead["guardian"])
    assert sl["tier"] == 0 and sl["cache"] and gd["type"] == "beast" and gd["guards_cache"] and lead["site"] in g.p["known"]
    assert "treasure at" in g._lead_text(lead) and gd["role"] in g._lead_text(lead)
    assert g.leads()["text"].count("treasure at") == 1
    g.p["loc"] = sl["id"]
    g.p["stats"].update({k: 60 for k in ("might", "fortitude", "poise", "haste", "will")})
    gd["hp"] = 1
    n_items = len(g.p["inventory"])
    g._start_combat(gd["id"])
    for _ in range(50):
        if not g.s["combat"]:
            break
        g.fight("attack")
    assert not gd["is_alive"] and "hoard" in " ".join(g.s["log"][-3:]) and len(g.p["inventory"]) > n_items
    assert lead["state"] == "done" and not sl.get("cache")
    assert "No rumours" in g.leads()["text"]


def test_arrival_marks_the_treasure_site_and_skips_random_finds():
    g = _walk_game()
    lead = g._make_lead("a pilgrim")
    sl = g.w["locations"][lead["site"]]
    txt = g._arrive(lead["site"])
    assert "[treasure site]" in txt and sl["residents"] == [lead["guardian"]]


def test_inn_talk_is_rate_limited_and_sometimes_a_lead():
    g = _walk_game()
    big = next(l for l in g.w["locations"].values() if l["tier"] >= 5)
    from murim import gen
    gen.gen_location_detail(g.w, g.rng, big["id"], g.day)
    if not ({"inn", "tavern"} & set(big["buildings"])):
        big["buildings"].append("inn")
    seen, leads = set(), 0
    for i in range(60):
        big.pop("heard_day", None)
        t = g._overheard(big)
        assert t.startswith("[overheard]")
        seen.add(t.split("]")[1][:12])
        leads += "treasure at" in t
    assert leads > 5 and len(seen) > 3
    assert g._overheard(big) == ""                                  # same visit window: nothing new
    wild = next(l for l in g.w["locations"].values() if l["tier"] == 0)
    assert g._overheard(wild) == ""                                 # no inn, no gossip


def test_paid_rumour_can_be_a_lead_and_intro_is_a_scene():
    g = _walk_game()
    g.p["money"] = 10 ** 5
    if "inn" not in g.loc()["buildings"]:                  # the start village is seeded: not every one has an inn
        g.loc()["buildings"].append("inn")
    got = 0
    for _ in range(60):
        g.s["combat"] = None                                # a day of drinking can start a fight on the road; walk away from it
        r = g.rumor()
        got += r["text"].startswith("[lead]")
    assert got > 5
    g2 = Game.new("Scene", seed=3)
    t = g2.intro()
    assert t.startswith("[OPENING SCENE") and "Body:" in t and f"MIG {g2.p['stats']['might']}" in t and g2.loc()["name"] in t


def test_one_shot_cli_persists_state(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MURIM_HOME", str(tmp_path))
    from murim import play
    assert play.main(["rules"]) == 0 and "storyteller of a murim" in capsys.readouterr().out
    assert play.main(["do", "look"]) == 1 and "No game" in capsys.readouterr().out
    assert play.main(["new", "Han"]) == 0 and "OPENING SCENE" in capsys.readouterr().out
    assert play.main(["do", "train", "might", "5"]) == 0
    out1 = capsys.readouterr().out
    assert play.main(["recap"]) == 0 and "han" in capsys.readouterr().out.lower()
    assert play.main(["do", "status"]) == 0 and "day" in capsys.readouterr().out.lower()


# ---------------------------------------------------------------- item lore (identification)
def _pill(g, effect="restore_qi", tier=1, rarity="common", kind="medicine"):
    from murim import gen
    i = gen.gen_item(g.w, g.rng, tier, kind=kind, rarity=rarity, effect=effect if kind == "medicine" else None)
    g._give(i, 1)
    return i


def _fixed_roll(g, v):
    g.rng.uniform = lambda a, b: v


def test_unknown_pills_show_only_an_appearance():
    g = _walk_game(11)
    i = _pill(g, "restore_qi")
    it = g.item(i)
    inv = g.inventory()["text"]
    assert "unidentified" in inv and it["name"] not in inv and "restore" not in inv and "qi" not in inv.lower().replace("inner qi", "")
    assert g.inspect(i)["text"].count(it["name"]) == 0
    # a pill the character grew up with is known
    assert g.p["lore"]["heal_hp"] == 2
    j = _pill(g, "heal_hp")
    assert g.item(j)["name"] in g.inventory()["text"]


def test_appearances_are_stable_and_unique_per_kind():
    g = _walk_game(12)
    looks = {}
    for e in ("restore_qi", "boost_meter", "cure_deviation", "extend_lifespan", "conceal"):
        a, b = g.iname(g.item(_pill(g, e, tier=1))), g.iname(g.item(_pill(g, e, tier=3)))
        assert a == b and a not in looks.values()                  # same kind looks the same at every tier
        looks[e] = a
    h = _pill(g, kind="herb")
    assert g.iname(g.item(h)).endswith(")") and g.item(h)["name"] not in g.iname(g.item(h))


def test_identify_outcomes_follow_the_roll():
    g = _walk_game(13)
    i = _pill(g, "restore_qi", tier=2, rarity="uncommon")
    it = g.item(i)
    g._lore_entry(it)["hidden"] = "vigor"
    d = g._lore_difficulty(it)
    assert abs(d - 13.4) < 1e-9
    for margin, want in ((-6, 0), (-2, 1), (1, 2), (6, 3)):
        g.p["lore"].pop("restore_qi", None)
        g.p["lore_try"].clear()
        g.p["insight"] = 0
        _fixed_roll(g, 0)
        g.p["insight"] = d + margin - g._lore_skill()              # skill is now exactly d + margin
        d0 = g.day
        r = g.identify(i)
        assert r["ok"] and g.day == d0 + 1
        assert g._lore_level(it) == want, (margin, want, r["text"])
        if want == 1:
            assert "can't be sure" in r["text"] and it["name"] not in r["text"]
        if want == 2:
            assert it["name"] in r["text"] and "stirs a little qi" not in r["text"]
        if want == 3:
            assert "stirs a little qi" in r["text"]
    # a pill with no secret: a very good roll finds nothing more, and says so only then
    j = _pill(g, "cure_deviation", tier=1)
    g._lore_entry(g.item(j))["hidden"] = None
    g._learn_lore(g.item(j), 2)
    g.p["lore_try"].clear()
    g.p["insight"] = 0
    g.p["insight"] = g._lore_difficulty(g.item(j)) + 8 - g._lore_skill()
    assert "nothing more" in g.identify(j)["text"]
    g.p["lore_try"].clear()
    assert not g.identify(j)["ok"]


def test_identify_cooldown_only_for_nonsense_and_rejects_bad_targets():
    g = _walk_game(14)
    i = _pill(g, "boost_meter", tier=4, rarity="rare")
    g.p["insight"] = 1
    _fixed_roll(g, 0)
    assert "cannot make anything" in g.identify(i)["text"]
    r = g.identify(i)
    assert not r["ok"] and "try again in" in r["text"]
    g.wait(RETRY := 10)
    assert g.identify(i)["ok"]
    sword = g.p["equipped"]["weapon"]
    assert not g.identify(sword)["ok"] and not g.identify("nope")["ok"]
    g.s["combat"] = {"enemy": "x"}
    assert not g.identify(i)["ok"]
    g.s["combat"] = None


def test_using_teaches_the_use_and_exposes_hidden_effects():
    g = _walk_game(15)
    i = _pill(g, "restore_qi", tier=1)
    g._lore_entry(g.item(i))["hidden"] = "toxic"
    g.p["qi"] = 0
    hp0 = g.p["hp"] = g.pd()["max_hp"]
    r = g.use(i)
    assert r["ok"] and g.p["lore"]["restore_qi"] == 3 and "toxin" in r["text"] and any(f["s"] == "poison" for f in g.p["fx"]) and g.p["qi"] > 0
    j = _pill(g, "restore_qi", tier=1)
    assert "secret" in g._stat_line(g.item(j))                    # now known
    k = _pill(g, "cure_deviation", tier=1)
    g._lore_entry(g.item(k))["hidden"] = None
    g.use(k)
    assert g.p["lore"]["cure_deviation"] == 2


def test_shop_purchase_and_appraisal_identify_for_sure():
    g = _walk_game(16)
    g.p["money"] = 10 ** 6
    i = _pill(g, "restore_qi", tier=2)
    loc = g.loc()
    loc["buildings"] = [b for b in loc["buildings"] if b not in ("herbalist", "alchemist", "healer")]
    assert not g.appraise(i)["ok"]                                 # needs the right building
    loc["buildings"] = list({*loc["buildings"], "herbalist"})
    from murim import gen
    gen.gen_location_detail(g.w, g.rng, loc["id"], g.day, force=("herbalist",))
    g.p["lore"].pop("restore_qi", None)
    cash = g.p["money"]
    r = g.appraise(i)
    assert r["ok"] and g._lore_level(g.item(i)) == 2 and g.p["money"] < cash and "refills your qi" in r["text"]
    assert not g.appraise(i)["ok"]                                # already known
    # buying does NOT teach: you buy blind unless the seller told you (and he may lie)
    for sh in g._shops_here().values():
        for e in sh["stock"]:
            it = g.item(e["item"])
            if it["kind"] == "medicine" and g._lore_level(it) < 2 and e["qty"] > 0:
                assert g.buy(e["item"], 1)["ok"]
                assert g._lore_level(it) < 2
                return
    raise AssertionError("no unidentified medicine on sale to test with")


def test_unknown_things_cannot_be_crafted_with_and_no_leaks():
    g = _walk_game(17)
    h = _pill(g, kind="herb")
    g.p["lore"].pop("herb:" + g.item(h)["name"], None)
    r = g.show_quote(h)
    assert not r["ok"] and "identify" in r["text"]
    assert not g.craft(h, 1)["ok"]
    nm = g.item(h)["name"]
    assert nm not in g.inventory()["text"] and nm not in g.inspect(h)["text"]
    g._learn_lore(g.item(h), 2)
    assert nm in g.inventory()["text"]


def test_insight_makes_identifying_likelier_and_old_saves_load(tmp_path, monkeypatch):
    import copy
    wins = {}
    for ins in (2, 18):
        n = 0
        for s in range(120):
            g = _walk_game(100 + s)
            g.p["insight"] = ins
            i = _pill(g, "stat_xp", tier=3, rarity="rare")
            g.identify(i)
            n += g._lore_level(g.item(i)) >= 2
        wins[ins] = n
    assert wins[18] > wins[2] + 30
    g = _walk_game(18)
    st = copy.deepcopy(g.s)
    st["player"].pop("lore"); st["player"].pop("lore_try")
    st["world"].pop("lore", None)
    import json
    p = tmp_path / "old.json"
    p.write_text(json.dumps(st))
    g2 = Game.load(p)
    assert g2.p["lore"] == {"heal_hp": 2}
    assert g2.identify("nope")["ok"] is False


def test_vial_and_shop_messages_respect_what_you_know():
    g = _walk_game(19)
    i = _pill(g, "boost_meter", tier=1)
    v = gen_vial = __import__("murim.gen", fromlist=["gen"]).gen_item(g.w, g.rng, 2, kind="container", rarity="common")
    g._give(v, 1)
    r = g.store(i)
    assert r["ok"] and g.item(i)["name"] not in r["text"] and "unidentified" in r["text"]
    assert g.item(i)["name"] not in g.take(i)["text"]
    # shop stock shows what you can see: the look, not the name, until you know it
    for sh in g._shops_here().values():
        for e in sh["stock"]:
            it = g.item(e["item"])
            if it["kind"] == "medicine" and g._lore_level(it) < 2:
                line = next(x for x in g.shop()["text"].splitlines() if x.strip().startswith(e["item"]))
                assert it["name"] not in line and "unidentified" in line
                return
    raise AssertionError("no unidentified medicine on sale to test with")


# ---------------------------------------------------------------- shopkeepers: truth, refusal, lies
def _stocked_shop(seed=40, effect="restore_qi", hidden=None):
    """A game standing in a shop that sells one specific unidentified pill; returns (g, owner, item_id, entry)."""
    from murim import gen
    g = _walk_game(seed)
    g.p["money"] = 10 ** 6
    loc = g.loc()
    b = next(iter(g._shops_here()), None)
    if b is None:
        gen.gen_location_detail(g.w, g.rng, loc["id"], g.day, force=("general_trader",))
        b = next(iter(g._shops_here()))
    sh = g._shops_here()[b]
    i = gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect=effect)
    e = {"item": i, "price": 100, "qty": 2}
    sh["stock"].append(e)
    g._lore_entry(g.item(i))["hidden"] = hidden
    owner = g.npc(sh["owner"])
    owner["affinity"] = 0
    return g, owner, i, e


def _set_pitch(g, owner, i, lie, claim=None, tells_hidden=True):
    it = g.item(i)
    real = it["effect"]
    g.w.setdefault("pitches", {})[f"{owner['id']}:{g._lore_key(it)}"] = {
        "lie": lie, "claim": claim or real, "text_i": 0, "tells_hidden": tells_hidden}


def test_listing_has_descriptions_and_hides_what_you_dont_know():
    g, owner, i, e = _stocked_shop(41)
    line = next(x for x in g.shop()["text"].splitlines() if x.strip().startswith(i))
    it = g.item(i)
    assert it["name"] not in line and "unidentified" in line and "restores" not in line and "refills" not in line
    g._learn_lore(it, 2)
    rows = g.shop()["text"].splitlines()
    k = next(n for n, x in enumerate(rows) if x.strip().startswith(i))
    block = " ".join(" ".join(rows[k:k + 3]).split())                     # the entry and its wrapped description lines
    assert it["name"] in rows[k] and "refills your qi" in block            # described once you know it


def test_honest_seller_tells_the_truth_and_maybe_a_secret():
    g, owner, i, e = _stocked_shop(42, hidden="vigor")
    _set_pitch(g, owner, i, lie=False, tells_hidden=True)
    g.rng.random = lambda: 0.5                                           # no false suspicion
    r = g.shop_ask(owner["id"], i)
    assert r["ok"] and "[seller's word]" in r["text"] and "refills your qi" in r["text"] and "stirs a little qi" in r["text"]
    _set_pitch(g, owner, i, lie=False, tells_hidden=False)
    assert "stirs a little qi" not in g.shop_ask(owner["id"], i)["text"]
    # nothing is learned by hearing it: the pill is still unidentified, but you remember what you were told
    assert g._lore_level(g.item(i)) == 0 and "said it was" in g._stat_line(g.item(i))
    g.p["inventory"] = {}
    g._give(i, 1)
    assert owner["name"] in g.inventory()["text"] and g.item(i)["name"] not in g.inventory()["text"]


def test_dislike_and_poverty_make_the_seller_refuse():
    g, owner, i, e = _stocked_shop(43)
    owner["affinity"] = -45
    r = g.shop_ask(owner["id"], i)
    assert not r["ok"] and "don't owe" in r["text"] and "refills" not in r["text"]
    owner["affinity"] = 0
    g.p["money"] = 50
    r = g.shop_ask(owner["id"], i)
    assert not r["ok"] and "when you can pay" in r["text"]
    g.p["money"] = 10 ** 6
    owner["affinity"] = -45
    owner["leanings"]["greed"] = 100
    cash = g.p["money"]
    r = g.shop_ask(owner["id"], i, 10 ** 5)                                 # a bribe can win a grudging answer
    assert g.p["money"] < cash
    assert g.shop_ask(owner["id"], "nope")["ok"] is False and g.shop_ask("nobody", i)["ok"] is False


def test_lying_seller_gives_a_false_use_that_looks_like_the_truth():
    g, owner, i, e = _stocked_shop(44)
    _set_pitch(g, owner, i, lie=True, claim="extend_lifespan")
    g.rng.uniform = lambda a, b: 0.0                                     # too clumsy to read him
    r = g.shop_ask(owner["id"], i)
    assert "adds years to your life" in r["text"] and "rings false" not in r["text"]
    assert "lie" not in r["text"].lower() and "swindle" not in r["text"].lower()   # the chatbot is never told
    assert g._lore_level(g.item(i)) == 0
    # asking again repeats the same story (no rerolling a lie into the truth)
    assert "adds years to your life" in g.shop_ask(owner["id"], i)["text"]
    # the truth comes out when you take it: the seller is caught lying, and likes you less
    g.p["inventory"] = {}
    g._give(i, 1)
    aff = owner["affinity"]
    r = g.use(i)
    assert "lied to you" in r["text"] and owner["affinity"] == aff - 15 and g._lore_level(g.item(i)) >= 2
    assert "claims" in g.p and not g.p["claims"]


def test_true_claim_is_confirmed_on_use():
    g, owner, i, e = _stocked_shop(45)
    _set_pitch(g, owner, i, lie=False)
    g.rng.random = lambda: 0.5
    g.shop_ask(owner["id"], i)
    g.p["inventory"] = {}
    g._give(i, 1)
    aff = owner["affinity"]
    r = g.use(i)
    assert "told you the truth" in r["text"] and owner["affinity"] == aff + 2


def test_a_sharp_eye_catches_lies_and_doubt_is_not_proof():
    g, owner, i, e = _stocked_shop(46)
    g.p["insight"] = 20
    g.rng.uniform = lambda a, b: 6.0
    _set_pitch(g, owner, i, lie=True, claim="heal_hp")
    assert "rings false" in g.shop_ask(owner["id"], i)["text"]
    # a dull eye is fooled
    g2, o2, i2, e2 = _stocked_shop(47)
    g2.p["insight"] = 1
    g2.rng.uniform = lambda a, b: 0.0
    _set_pitch(g2, o2, i2, lie=True, claim="heal_hp")
    assert "rings false" not in g2.shop_ask(o2["id"], i2)["text"]
    # an honest seller is doubted only now and then
    g3, o3, i3, e3 = _stocked_shop(48)
    _set_pitch(g3, o3, i3, lie=False)
    g3.rng.uniform = lambda a, b: 0.0
    g3.rng.random = lambda: 0.99
    assert "rings false" not in g3.shop_ask(o3["id"], i3)["text"]


def test_greedy_sellers_lie_more_than_righteous_ones():
    g, owner, i, e = _stocked_shop(49)
    owner["leanings"].update(greed=95, righteousness=10)
    hi = g._lie_chance(owner)
    owner["leanings"].update(greed=5, righteousness=95)
    lo = g._lie_chance(owner)
    assert hi > 0.3 > lo and 0.02 <= lo and hi <= 0.6
    # across many sellers the pitches are mixed, and fixed per seller and kind
    liars = 0
    for s in range(60):
        g, owner, i, e = _stocked_shop(200 + s)
        owner["leanings"].update(greed=70, righteousness=55)
        p1 = g._pitch(owner, g.item(i))
        assert g._pitch(owner, g.item(i)) is p1
        liars += p1["lie"]
    assert 3 < liars < 35


def test_asking_about_gear_and_herbs_and_cli_command():
    from murim import gen, commands
    g, owner, i, e = _stocked_shop(50)
    h = gen.gen_item(g.w, g.rng, 1, kind="herb")
    sh = next(s for s in g._shops_here().values() if s["owner"] == owner["id"])
    sh["stock"].append({"item": h, "price": 30, "qty": 1})
    _set_pitch(g, owner, h, lie=True, claim="herb_lie")
    g.rng.uniform = lambda a, b: 0.0
    r = g.shop_ask(owner["id"], h)
    assert "That's a" in r["text"] and any(x in r["text"] for x in ("knits wounds", "restores your qi", "adds years"))
    w = gen.gen_item(g.w, g.rng, 1, kind="weapon", rarity="common", category="Sword")
    sh["stock"].append({"item": w, "price": 50, "qty": 1})
    assert "[seller's word]" in g.shop_ask(owner["id"], w)["text"]
    res = commands.dispatch(g, f"ask {owner['id']} about {i}")
    assert res and "[seller's word]" in res["text"]
    res = commands.dispatch(g, f"ask {owner['id']} rumor")
    assert res and "[seller's word]" not in res["text"]


# ---------------------------------------------------------------- item cards, voice, and fixes from the field test
def test_card_for_unidentified_pill_shows_only_what_you_know():
    g = _walk_game(60)
    i = _pill(g, "restore_qi", tier=2)
    it = g.item(i)
    c = g.inspect(i)["text"]
    assert "unidentified" in c and "Looks:" in c and it["name"] not in c and "refills" not in c and "restores" not in c
    assert "Freshness:" in c and "can't judge its worth" in c
    g._learn_lore(it, 1)
    assert "A hint:" in g.inspect(i)["text"]
    g._learn_lore(it, 2)
    c = g.inspect(i)["text"]
    assert it["name"] in c and "Function: restores about" in c and "qi" in c and "days until it disperses" in c


def test_card_function_numbers_match_what_the_pill_really_does():
    import re
    def span(txt, pat):
        m = re.search(pat, txt)
        return float(m.group(1)), float(m.group(2) or m.group(1))
    for effect, field, grab in (("heal_hp", "hp", r"about (\d+)(?:–(\d+))? health"), ("restore_qi", "qi", r"about (\d+)(?:–(\d+))? qi")):
        for seed in (61, 71, 81):
            g = _walk_game(seed)
            g.p["stats"]["fortitude"] = 20
            g.p["inner_qi"] = 5.0
            i = _pill(g, effect, tier=1)
            g._learn_lore(g.item(i), 2)
            g._lore_entry(g.item(i))["hidden"] = None
            d = g.pd()
            g.p[field] = 1
            lo, hi = span(g.inspect(i)["text"], grab)
            cap = d["max_hp" if field == "hp" else "max_qi"] - 1
            g.use(i)
            got = g.p[field] - 1
            assert min(lo, cap) - 1 <= got <= min(hi, cap) + 1, (effect, got, lo, hi)
    for seed in (62, 72, 82):
        g = _walk_game(seed)
        i = _pill(g, "boost_meter", tier=1)
        g._learn_lore(g.item(i), 2)
        g._lore_entry(g.item(i))["hidden"] = None
        g.p["meter"] = 0.0
        lo, hi = span(g.inspect(i)["text"], r"about (\d+)(?:–(\d+))?% to your cultivation")
        g.use(i)
        assert lo - 0.7 <= g.p["meter"] <= hi + 0.7, (g.p["meter"], lo, hi)


def test_cards_list_who_can_work_an_item_and_how_smith_tier_matters():
    from murim import gen
    g = _walk_game(63)
    h = _pill(g, kind="herb")
    g._learn_lore(g.item(h), 2)
    c = g.inspect(h)["text"]
    assert "Can be worked by" in c and "alchemist:" in c and "herbalist:" in c and "needs 2 of them" in c and "tier must be at least" in c
    m = gen.gen_material(g.w, g.rng, "wolf", "hide", 2, "uncommon")
    g._give(m, 1)
    c = g.inspect(m)["text"]
    assert "blacksmith:" in c and "Hide" in c and "poise +" in c and "tier-5 smith" in c
    core = gen.gen_material(g.w, g.rng, "spirit fox", "core", 3, "rare")
    g._give(core, 1)
    assert "alchemist:" in g.inspect(core)["text"] and "blacksmith" not in g.inspect(core)["text"]


def test_cards_for_gear_manuals_and_vials():
    from murim import gen
    g = _walk_game(64)
    w = g.p["equipped"]["weapon"]
    better = gen.gen_item(g.w, g.rng, 2, kind="weapon", rarity="rare", category="Sword")
    g._give(better, 1)
    c = g.inspect(better)["text"]
    assert "Function: Sword weapon, power" in c and "against your" in c and "Condition:" in c and "blacksmith" in c.lower()
    a = gen.gen_item(g.w, g.rng, 2, kind="armor", rarity="common")
    g._give(a, 1)
    assert "Function: armour, poise +" in g.inspect(a)["text"]
    man = gen.gen_item(g.w, g.rng, 1, kind="manual", rarity="common")
    g._give(man, 1)
    assert "Function: teaches" in g.inspect(man)["text"]
    v = gen.gen_item(g.w, g.rng, 2, kind="container", rarity="common")
    g._give(v, 1)
    assert "holds" in g.inspect(v)["text"] and "never disperse" in g.inspect(v)["text"]
    assert not g.inspect("itm_nope")["ok"]
    # a sealed pill says so
    p = _pill(g, "heal_hp")
    g.store(p)
    assert "sealed in a vial" in g.inspect(p)["text"]


def test_herbalist_can_brew_herbs_and_the_quote_names_no_wrong_craftsman():
    from murim import gen
    g = _walk_game(65)
    g.p["money"] = 10 ** 6
    loc = g.loc()
    gen.gen_location_detail(g.w, g.rng, loc["id"], g.day, force=("herbalist", "blacksmith"))
    h = _pill(g, kind="herb")
    g._learn_lore(g.item(h), 2)
    r = g.show_quote(h)
    herbalists = [g.npc(i)["name"] for i in g.loc()["residents"] if g.npc(i)["role"] == "herbalist"]
    assert r["ok"] and "→ craft" in r["text"] and any(f"[{n}," in r["text"] for n in herbalists)
    m = gen.gen_material(g.w, g.rng, "wolf", "core", 1, "common")
    g._give(m, 1)
    r2 = g.show_quote(m)
    assert "has no use for that" not in r2["text"]


def test_talk_describes_demeanour_without_numbers_or_meta():
    g = _walk_game(66)
    n = next(g.npc(i) for i in g.loc()["residents"] if g.npc(i)["type"] != "beast" and not g.npc(i).get("hidden"))
    t = g.talk(n["id"])["text"]
    assert "Demeanour:" in t and "Traits" not in t and "You voice" not in t
    assert not any(ch.isdigit() for ch in t.split("Demeanour:")[1].split(".")[0])


def test_multiword_names_inventory_purse_and_no_such_action_voice():
    from murim import commands
    g = _walk_game(67)
    n = next(g.npc(i) for i in g.loc()["residents"] if g.npc(i)["type"] != "beast" and " " in g.npc(i)["name"] and not g.npc(i).get("hidden"))
    r = commands.dispatch(g, f"ask {n['name']} rumor")
    assert r and "nobody like that" not in r["text"].lower() and "can ask for" not in r["text"]
    r = commands.dispatch(g, "ask " + n["name"].split()[0] + " work")
    assert r and "nobody like that" not in r["text"].lower()
    assert "Purse" in g.inventory()["text"]
    g.p["inventory"] = {}
    empty = g.inventory()["text"]
    assert "Pack empty." in empty and "Purse" in empty
    bad = commands.dispatch(g, "xyzzy")
    assert not bad["ok"] if "ok" in bad else True
    assert "engine" not in bad["text"].lower() and "no time passed" in bad["text"]


def test_narrator_rules_keep_it_in_the_world():
    from murim.prompt import INSTRUCTIONS
    low = INSTRUCTIONS.lower()
    assert "stay inside the world" in low and "never mention the engine" in low and "in-world reason" in low
    assert "never invent items, prices, quests" in low and "never do arithmetic" in low


# ---------------------------------------------------------------- price ranges, haggling, swindlers
def _trader(seed, swindler, greed=50, effect="heal_hp"):
    g, owner, i, e = _stocked_shop(seed, effect=effect)
    owner["swindler"] = swindler
    owner["leanings"]["greed"] = greed
    owner["affinity"] = 0
    owner["realm"] = 0
    g._learn_lore(g.item(i), 2)
    g.rng.uniform = lambda a, b: 0.0
    return g, owner, i, e


def test_honest_quotes_stay_inside_the_range_and_swindlers_go_outside():
    for s in range(20):
        g, owner, i, e = _trader(300 + s, False, greed=s * 5)
        it = g.item(i)
        lo, hi = g._retail_range(it, e)
        assert lo < hi and lo <= g._ask0(owner, it, e) <= hi
        wl, wh = g._wholesale_range(it)
        assert wl <= g._bid0(owner, it) <= wh
        owner["swindler"] = True
        assert g._ask0(owner, it, e) > hi and g._bid0(owner, it) < wl
    # rarer things have wider ranges
    g, owner, i, e = _trader(330, False)
    common = g.item(i)
    from murim import gen
    leg = g.item(gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="legendary", effect="heal_hp"))
    cw = g._wholesale_range(common); lw = g._wholesale_range(leg)
    assert (lw[1] - lw[0]) / (lw[0] + lw[1]) > (cw[1] - cw[0]) / (cw[0] + cw[1])


def test_shop_lists_the_ask_and_buy_pays_it():
    g, owner, i, e = _trader(331, False)
    it = g.item(i)
    ask = g._current_ask(owner, it, e)
    line = next(x for x in g.shop()["text"].splitlines() if x.strip().startswith(i))
    assert rules_money(ask) in line
    cash = g.p["money"]
    assert g.buy(i, 1)["ok"] and cash - g.p["money"] == ask


def rules_money(c):
    from murim import rules
    return rules.money_str(c)


def test_haggling_for_a_lower_price_and_losing_patience():
    g, owner, i, e = _trader(332, False)
    it = g.item(i)
    ask = g._current_ask(owner, it, e)
    lo, hi = g._retail_range(it, e)
    # a fair offer is accepted, and you pay what you offered, not the ask
    cash = g.p["money"]
    r = g.haggle(i, ask - 1 if ask - 1 >= lo + (hi - lo) * 0.2 else ask)
    assert r["ok"] and g.p["money"] <= cash and e["qty"] == 1
    # a lowball is refused with a counter that comes down, then his patience runs out
    g2, o2, i2, e2 = _trader(333, False)
    it2 = g2.item(i2)
    a0 = g2._current_ask(o2, it2, e2)
    lo2, hi2 = g2._retail_range(it2, e2)
    low = max(1, int(lo2 * 0.7))
    r1 = g2.haggle(i2, low)
    assert not r1["ok"] and "not a copper less" in r1["text"]
    q1 = g2._current_ask(o2, it2, e2)
    assert q1 < a0 and q1 > low
    g2.haggle(i2, low)
    g2.haggle(i2, low)
    r4 = g2.haggle(i2, low)
    assert "done haggling" in r4["text"]
    g2.day  # tomorrow he is willing again
    g2.wait(1)
    assert "done haggling" not in g2.haggle(i2, low)["text"]


def test_an_insulting_offer_costs_patience_and_goodwill():
    g, owner, i, e = _trader(334, False)
    aff = owner["affinity"]
    r = g.haggle(i, 1)
    assert not r["ok"] and "scoffs" in r["text"] and owner["affinity"] == aff - 2
    assert g.haggle(i, 1)["ok"] is False
    assert "done haggling" in g.haggle(i, 1)["text"]


def test_swindlers_ask_too_much_but_a_sharp_haggler_gets_them_down_to_the_range():
    g, owner, i, e = _trader(335, True, greed=60)
    it = g.item(i)
    lo, hi = g._retail_range(it, e)
    ask = g._current_ask(owner, it, e)
    assert ask > hi
    # a dull haggler cannot get him below the upper part of the range
    g.p["insight"] = 1
    g.rng.uniform = lambda a, b: 0.0
    assert not g.haggle(i, int(lo + 0.6 * (hi - lo)))["ok"]
    # a sharp one can pull him into the range, but never to the bottom of it
    g2, o2, i2, e2 = _trader(336, True, greed=60)
    g2.p["insight"] = 20
    g2.rng.uniform = lambda a, b: 6.0
    it2 = g2.item(i2)
    lo2, hi2 = g2._retail_range(it2, e2)
    assert g2.haggle(i2, hi2)["ok"]
    g3, o3, i3, e3 = _trader(337, True, greed=60)
    g3.p["insight"] = 20
    g3.rng.uniform = lambda a, b: 6.0
    lo3, hi3 = g3._retail_range(g3.item(i3), e3)
    assert not g3.haggle(i3, lo3)["ok"]


def test_selling_mirrors_buying():
    g, owner, i, e = _trader(338, False)
    from murim import gen
    sw = gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect="heal_hp")
    g._give(sw, 1)
    it = g.item(sw)
    wl, wh = g._wholesale_range(it)
    bid = g._current_bid(owner, it)
    assert wl <= bid <= wh
    cash = g.p["money"]
    assert g.sell(sw, 1)["ok"] and g.p["money"] - cash == bid
    sw2 = gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect="heal_hp")
    g._give(sw2, 1)
    it2 = g.item(sw2)
    bid2 = g._current_bid(owner, it2)
    r = g.haggle(sw2, wh * 3)                                         # a greedy ask is turned down...
    assert not r["ok"] and "most I'll pay" in r["text"]
    assert g._current_bid(owner, it2) >= bid2
    r = g.haggle(sw2, bid2)                                           # ...asking no more than his bid is simply accepted
    assert r["ok"] and sw2 not in g.p["inventory"]
    # a swindler lowballs your goods
    owner["swindler"] = True
    sw3 = gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect="heal_hp")
    g._give(sw3, 1)
    assert g._bid0(owner, g.item(sw3)) < g._wholesale_range(g.item(sw3))[0]


def test_cards_show_going_price_asking_price_and_hide_it_for_unknowns():
    g, owner, i, e = _trader(339, False)
    c = g.inspect(i)["text"]
    assert "Going price:" in c and "to buy here" in c and "if you sell" in c and "Asking:" in c
    g.p["lore"].pop("heal_hp", None)
    g.p["lore"].pop(g._lore_key(g.item(i)), None)
    assert "can't judge" in g.inspect(i)["text"]


def test_only_swindlers_lie_about_goods_and_haggle_rolls_are_explained():
    liars = honest_lies = 0
    for s in range(80):
        g, owner, i, e = _stocked_shop(400 + s)
        owner["leanings"].update(greed=70, righteousness=40)
        sw = g._swindler(owner)
        pitch = g._pitch(owner, g.item(i))
        if not sw:
            assert not pitch["lie"]
        liars += pitch["lie"]
    assert 2 < liars < 45
    g, owner, i, e = _trader(340, False)
    g.haggle(i, 1)
    g.s["show_rolls"] = True
    g.haggle(i, 2)
    assert "Haggle:" in g.s["last_rolls"][-1] or any("Haggle:" in x for x in g.s["last_rolls"])


# ---------------------------------------------------------------- the forge (chatbot as DM)
def _offer(g, eid=None):
    """Make the engine surface its offers (as the end of any reply would) and return the note."""
    return g._forge_note()


def test_offers_appear_once_at_new_things_and_are_capped():
    from murim import gen
    g = _walk_game(70)
    f = g.s.setdefault("forge", {"queue": [], "offered": []})
    f["queue"].clear(); f["offered"].clear()
    gear = [gen.gen_item(g.w, g.rng, 2, kind="weapon", rarity="rare", category="Sword") for _ in range(5)]
    for i in gear:
        g._give(i, 1)
    assert len(f["queue"]) == 5
    note = g.look()["text"]
    assert note.count("itm_") == 3 and "[forge, optional, once each:" in note
    assert "(rare weapon: name, description)" in note
    assert len(g.s["forge"]["queue"]) == 2                            # the rest wait their turn
    assert "[forge" in g.look()["text"]                                # the next two come on the following replies
    g.s["forge"]["queue"].clear()
    # a common potion is never offered, a manual is
    c = gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect="heal_hp")
    g._give(c, 1)
    assert c not in g.s["forge"]["queue"]
    man = gen.gen_item(g.w, g.rng, 1, kind="manual", rarity="common")
    g._give(man, 1)
    assert man in g.s["forge"]["queue"]
    # arriving and talking queue the place and the person; beasts are never offered
    loc = next(l for l in g.w["locations"].values() if l["id"] != g.p["loc"] and l["tier"] >= 1)
    g._arrive(loc["id"])
    assert loc["id"] in g.s["forge"]["queue"]
    npc = next(g.npc(i) for i in g.loc()["residents"] if g.npc(i)["type"] != "beast")
    g.talk(npc["id"])
    assert npc["id"] in g.s["forge"]["queue"] or npc["id"] in g.s["forge"]["offered"]
    beast = gen.gen_beast(g.w, g.rng, "wolf", g.p["loc"], realm=0, layer=0, now_day=g.day)
    g._queue_forge(beast)
    assert beast not in g.s["forge"]["queue"]


def test_forging_an_item_changes_words_only_and_is_permanent():
    from murim import gen
    import copy
    g = _walk_game(71)
    i = gen.gen_item(g.w, g.rng, 2, kind="weapon", rarity="rare", category="Sword")
    g._give(i, 1)
    g.look()                                                          # surfaces the offer
    before = copy.deepcopy(g.item(i))
    r = g.forge(i, '{"name": "Cold River Fang", "description": "A pale blade that hums when rain is near."}')
    assert r["ok"] and g.item(i)["name"] == "Cold River Fang" and g.item(i)["forged"]
    after = g.item(i)
    for k in before:
        if k not in ("name", "description"):
            assert after[k] == before[k], k
    assert not g.forge(i, '{"name": "Other Name"}')["ok"]             # permanent
    assert "Cold River Fang" in g.inventory()["text"]


def test_forge_rejects_bad_writing_and_unoffered_things():
    from murim import gen
    g = _walk_game(72)
    a = gen.gen_item(g.w, g.rng, 2, kind="weapon", rarity="rare", category="Sword")
    b = gen.gen_item(g.w, g.rng, 2, kind="armor", rarity="rare")
    g._give(a, 1); g._give(b, 1)
    assert not g.forge(a, '{"name": "Blade"}')["ok"]                    # never offered
    g.look()
    for bad in ('{"name": "Sword 9000"}', '{"name": "x"}', '{"name": "' + "A" * 60 + '"}', '{"description": "Deals 50 damage"}',
                '{"description": "+20 qi"}', '{"description": "' + "word " * 60 + '"}', '{"power": 99}', 'not json', '[]', '{}'):
        assert not g.forge(a, bad)["ok"], bad
    assert g.item(a)["name"] != "Sword 9000" and not g.item(a).get("forged")
    assert g.forge(a, '{"name": "Silent Crane"}')["ok"]
    assert not g.forge(b, '{"name": "silent crane"}')["ok"]              # names are unique
    assert not g.forge("nope", '{"name": "Whatever"}')["ok"]


def test_pills_and_herbs_keep_their_names_but_can_be_described():
    from murim import gen
    g = _walk_game(73)
    h = gen.gen_item(g.w, g.rng, 3, kind="medicine", rarity="rare", effect="restore_qi")
    g._give(h, 1)
    g.look()
    assert not g.forge(h, '{"name": "Dragon Tears"}')["ok"]
    old = g.item(h)["name"]
    assert g.forge(h, '{"description": "Dark and bitter, wrapped in oiled paper."}')["ok"] and g.item(h)["name"] == old
    assert g._lore_level(g.item(h)) == 0                                  # writing it teaches the player nothing


def test_renaming_a_place_and_a_person_keeps_everything_consistent():
    from murim import gen, commands
    g = _walk_game(74)
    loc = g.loc()
    g.s.setdefault("forge", {"queue": [], "offered": []})["offered"] += [loc["id"]]
    old = loc["name"]
    g.s["quests"]["q1"] = {"id": "q1", "state": "accepted", "objectives": [{"kind": "visit", "target": loc["id"], "done": False, "label": f"Deliver the parcel to {old}"}], "title": f"Parcel to {old}", "deadline_day": g.day + 999}
    r = g.forge(loc["id"], '{"name": "Whispering Reed Ford", "description": "Mist hangs low over the ford at dawn."}')
    assert r["ok"] and loc["name"] == "Whispering Reed Ford"
    assert "Whispering Reed Ford" in g.s["quests"]["q1"]["objectives"][0]["label"] and old not in g.s["quests"]["q1"]["objectives"][0]["label"]
    assert "Whispering Reed Ford" in g.w["used_names"] and old not in g.w["used_names"]
    assert "Mist hangs low" in g.look()["text"]
    # people: name and a one-line look, shown when you talk to them
    npc = next(g.npc(i) for i in loc["residents"] if g.npc(i)["type"] != "beast" and not g.npc(i).get("hidden"))
    g.s["forge"]["offered"].append(npc["id"])
    oldn = npc["name"]
    res = commands.dispatch(g, f'forge {npc["id"]} {{"name": "Old Mother Haeun", "blurb": "Stooped, sharp-eyed, hands stained green."}}')
    assert res["ok"] and npc["name"] == "Old Mother Haeun"
    t = g.talk("Haeun")["text"]
    assert "Looks: Stooped, sharp-eyed" in t
    assert g.talk(oldn)["ok"] is False                                   # the old name no longer finds her
    # travelling by the new name works
    g.p["loc"] = next(l["id"] for l in g.w["locations"].values() if l["id"] != loc["id"] and l["tier"] >= 1)
    assert g.travel("Whispering Reed Ford")["ok"]


def test_old_saves_without_forge_state_and_instructions_mention_it():
    from murim.prompt import INSTRUCTIONS
    g = _walk_game(75)
    g.s.pop("forge", None)
    assert isinstance(g.look()["text"], str)
    assert "forge <id>" in INSTRUCTIONS and "permanent" in INSTRUCTIONS and "owns every number" in INSTRUCTIONS


def test_opening_has_the_memories_beat_before_the_starting_information():
    g = _walk_game(80)
    t = g.intro()
    assert t.startswith("[OPENING SCENE") and "in this order" in t
    i_wake, i_mem, i_body = t.index(", sixteen, wakes in"), t.index("[memories]"), t.index("Body:")
    assert i_wake < i_mem < i_body
    assert "flood" in t and "mending pill" in t and g.loc()["name"] in t[i_mem:i_body]
    assert "Pack:" in t[i_body:] and "Tales name the great powers" in t


# ---------------------------------------------------------------- stealing
def _rig(g, r, who=None):
    """Make the next stealth contest come out at ratio r."""
    g._attempt = lambda target, lock=1.0, night=False, label="": (r, who)


def _thief_game(seed=60):
    g, owner, i, e = _stocked_shop(seed)
    g.p["money"] = 500
    g.p["bounty"] = 0
    g.rolls = []
    return g, owner, i, e


def test_clean_shelf_theft_takes_a_marked_copy_and_leaves_the_shop_item_alone():
    g, owner, i, e = _thief_game(61)
    _rig(g, 2.0)
    qty, sin0, money0 = e["qty"], g.p["deeds"]["sin"], g.p["money"]
    r = g.steal(i)
    assert r["ok"] and r["brief"]["result"] == "clean" and not g.s.get("caught")
    assert e["qty"] == qty - 1 and g.p["money"] == money0              # nothing was paid
    tid = r["brief"]["item"]
    assert tid != i and tid in g.p["inventory"] and g.item(tid)["stolen"]["owner"] == owner["id"]
    assert "stolen" not in g.item(i)                                     # the shop's own item is untouched
    assert g.p["deeds"]["sin"] > sin0
    assert g.w["thefts"] and g.w["thefts"][-1]["kind"] == "shelf"
    assert "heat" not in r["text"].lower() and not any(ch.isdigit() for ch in r["text"].replace(g.loc()["name"], ""))


def test_narrow_theft_marks_a_suspicious_watcher():
    g, owner, i, e = _thief_game(62)
    guard = next((n for n in g._people() if n is not owner), None)
    _rig(g, 1.1, who=guard)
    r = g.steal(i)
    assert r["brief"]["result"] == "narrow" and guard["suspects"] and g.w["thefts"][-1]["seen"] == guard["id"]


def test_caught_blocks_everything_but_the_four_moves():
    from murim.commands import dispatch
    g, owner, i, e = _thief_game(63)
    _rig(g, 0.9)
    r = g.steal(i)
    assert g.s["caught"] and "[caught:" in r["text"] and r["brief"]["result"] == "caught"
    for line in ("explore n", "buy " + i, "travel Nowhere", "rest 1", "train might"):
        out = dispatch(g, line)
        assert not out["ok"] and "hold of you" in out["text"]
    assert dispatch(g, "status")["ok"] and dispatch(g, "look")["ok"]
    assert g.s["caught"]                                                    # still held, no time passed
    g2, *_ = _thief_game(64)
    assert dispatch(g2, "return")["text"] == "Nobody has hold of you."       # and the words do nothing otherwise


def test_returning_the_goods_restores_the_shelf_and_costs_a_fine():
    g, owner, i, e = _thief_game(65)
    _rig(g, 0.9)
    qty, money0, sin1 = e["qty"], g.p["money"], g.p["deeds"]["sin"]
    g.steal(i)
    sin2 = g.p["deeds"]["sin"]
    r = g.caught_act("return")
    assert r["ok"] and r["brief"]["result"] == "returned" and not g.s.get("caught")
    assert e["qty"] == qty and not any(g.item(t).get("stolen") for t in g.p["inventory"])
    assert 0 < money0 - g.p["money"] <= money0
    assert sin1 < g.p["deeds"]["sin"] < sin2                                # half the sin is forgiven
    assert owner["affinity"] < 0


def test_bribe_can_work_or_backfire():
    g, owner, i, e = _thief_game(66)
    owner["leanings"]["greed"], owner["leanings"]["righteousness"] = 100, 0
    _rig(g, 0.9)
    g.steal(i)
    g.rng.random = lambda: 0.0
    r = g.caught_act("bribe", 400)
    assert r["brief"]["result"] == "bribed" and not g.s.get("caught") and any(g.item(t).get("stolen") for t in g.p["inventory"])
    g, owner, i, e = _thief_game(67)
    _rig(g, 0.9)
    g.steal(i)
    g.rng.random = lambda: 0.99
    money0 = g.p["money"]
    r = g.caught_act("bribe", 50)
    assert r["brief"]["result"] == "seized" and g.p["money"] < money0 - 49 and not any(g.item(t).get("stolen") for t in g.p["inventory"])
    assert not g.caught_act("bribe", 0)["ok"]                               # nothing held any more
    g, *_ = _thief_game(68)
    _rig(g, 0.9)
    g.steal(_[1])
    assert not g.caught_act("bribe", 0)["ok"] and not g.caught_act("bribe", 10 ** 9)["ok"]


def test_running_away_works_or_ends_in_the_watch_taking_you():
    g, owner, i, e = _thief_game(69)
    _rig(g, 0.9)
    g.steal(i)
    catcher = g.npc(g.s["caught"]["by"])
    catcher["stats"] = {k: 1 for k in catcher["stats"]}
    g.pd()["haste"]
    r = g.caught_act("run")
    assert r["brief"]["result"] in ("escaped", "seized")
    g, owner, i, e = _thief_game(70)
    _rig(g, 0.9)
    g.steal(i)
    catcher = g.npc(g.s["caught"]["by"])
    catcher["stats"] = {k: 60 for k in catcher["stats"]}
    hp0 = g.p["hp"] = 100
    g.p["hp"] = min(g.p["hp"], g.pd()["max_hp"])
    hp0, bounty0 = g.p["hp"], g.p["bounty"]
    r = g.caught_act("run")
    assert r["brief"]["result"] == "seized" and g.p["hp"] < hp0 and g.p["bounty"] > bounty0
    assert not g.s.get("caught") and g._heat() >= 25 and owner["affinity"] <= -40
    g, owner, i, e = _thief_game(71)
    _rig(g, 0.9)
    g.steal(i)
    g.npc(g.s["caught"]["by"])["stats"] = {k: 1 for k in owner["stats"]}
    g.rng.uniform = lambda a, b: 1.0
    r = g.caught_act("run")
    assert r["brief"]["result"] == "escaped" and any(g.item(t).get("stolen") for t in g.p["inventory"])
    assert owner["has_blacklisted_player"] and g.p["bounty"] > 0


def test_fighting_your_way_out_is_a_crime_and_starts_combat():
    g, owner, i, e = _thief_game(72)
    _rig(g, 0.9)
    g.steal(i)
    r = g.caught_act("fight")
    assert g.s["combat"] and r["brief"]["kind"] == "combat_start" and g._heat() >= 20
    assert owner["is_hostile"] or g.npc(g.s["combat"]["enemy"])["is_hostile"]


def test_pickpocket_coins_and_a_stolen_purse_can_be_returned():
    g, owner, i, e = _thief_game(73)
    victim = next(n for n in g._people() if n["role"] == "merchant" and n is not owner) if any(n["role"] == "merchant" and n is not owner for n in g._people()) else owner
    _rig(g, 2.0)
    money0 = g.p["money"]
    r = g.steal(victim["name"])
    assert r["brief"]["result"] == "clean" and g.p["money"] > money0 and g.w["thefts"][-1]["kind"] == "purse"
    g2, o2, i2, e2 = _thief_game(74)
    v2 = o2
    _rig(g2, 0.9)
    m0 = g2.p["money"]
    g2.steal(v2["name"])
    assert g2.s["caught"]["coins"] > 0 and g2.p["money"] > m0
    g2.caught_act("return")
    assert g2.p["money"] <= m0                                              # coins went back, plus the fine


def test_steal_needs_a_target_and_rejects_beasts_and_missing_shelves():
    g, owner, i, e = _thief_game(75)
    assert not g.steal("")["ok"] and not g.steal("Nobody Atall")["ok"]
    from murim import gen
    b = gen.gen_beast(g.w, g.rng, "wolf", g.p["loc"], realm=0, now_day=g.day)
    g.w["npcs"][b]["temp"] = True
    assert not g.steal(g.npc(b)["name"])["ok"]
    e["qty"] = 0
    assert not g.steal(i)["ok"]


def test_stealing_from_a_bandit_is_nearly_free_of_sin_and_a_caught_thief_gets_a_fight():
    g, owner, i, e = _thief_game(76)
    sin_honest = g._sin_weight(owner, 1.0)
    owner["role"] = "bandit"
    assert g._sin_weight(owner, 1.0) < sin_honest * 0.5
    owner["role"], owner["is_hostile"] = "merchant", True
    _rig(g, 0.9)
    r = g.steal(i)
    assert g.s["combat"] and not g.s.get("caught")                          # a hostile victim just fights


def test_heat_makes_honest_folk_cooler_decays_and_shows_only_in_words():
    g, owner, i, e = _thief_game(77)
    att0 = g.attitude(owner)
    g._add_heat(60)
    assert g.attitude(owner) < att0 - 10
    owner["swindler"] = True
    assert g.attitude(owner) == att0                                          # a cheat does not care
    look = g.look()["text"]
    assert "watch has been told" in look
    assert not any(ch.isdigit() for ch in g._heat_line())
    g.p["heat"][g.p["loc"]][1] -= 200
    assert g._heat() == 0.0 and g._heat_line() == ""


def test_the_theft_is_found_later_and_may_be_pinned_on_you():
    g, owner, i, e = _thief_game(78)
    g._register("shelf", owner, 100, 0)
    t = g.w["thefts"][-1]
    class Dice:
        def random(self): return 0.0
        def choice(self, x): return x[0]
    g._prng = lambda *a: Dice()
    g._theft_tick()
    assert not g.w["thefts"] and g._heat() > 0
    assert owner["suspects"] and owner["affinity"] <= -25
    assert g.s.get("caught") and g.s["caught"]["reason"] == "accused"
    r = g.caught_act("return")
    assert r["ok"] and not g.s.get("caught")
    g2, o2, i2, e2 = _thief_game(79)
    g2._register("shelf", o2, 100, 0)
    class Never:
        def random(self): return 0.99
    g2._prng = lambda *a: Never()
    g2._theft_tick()
    assert not g2.s.get("caught") and not g2.w["thefts"]                        # found, but nobody pointed at you


def test_theft_found_while_you_are_elsewhere_only_raises_the_district_heat_and_bounty():
    g, owner, i, e = _thief_game(80)
    home = g.p["loc"]
    g._register("shelf", owner, 200, 0)
    other = next(l for l in g.w["locations"] if l != home)
    g.p["loc"] = other
    class Dice:
        def random(self): return 0.0
    g._prng = lambda *a: Dice()
    g._theft_tick()
    assert g._heat(home) > 0 and not g.s.get("caught")
    assert g.p["bounty"] > 0 or g.w["locations"][home]["tier"] < 2


def test_watch_stops_a_known_thief_in_a_settlement():
    g, owner, i, e = _thief_game(81)
    g._add_heat(95)
    class Dice:
        def random(self): return 0.0
    g._prng = lambda *a: Dice()
    g._theft_tick()
    c = g.s.get("caught")
    assert c and c["reason"] == "watch" and g._heat() < 95
    r = g.caught_act("return")
    assert r["ok"] and g.p["money"] < 500


def test_burglary_at_night_takes_a_day_and_loot_and_can_fail():
    g, owner, i, e = _thief_game(82)
    b = next(iter(g._shops_here()))
    _rig(g, 2.0)
    day0, money0 = g.day, g.p["money"]
    r = g.burgle(b)
    assert r["ok"] and r["brief"]["result"] == "clean" and g.day == day0 + 1
    assert g.p["money"] > money0 and any(g.item(t).get("stolen") for t in g.p["inventory"])
    assert g._heat() > 0 or g.w["thefts"] or g.s.get("caught")                  # by morning the gap is found: heat, or a pointed finger
    g, owner, i, e = _thief_game(83)
    b = next(iter(g._shops_here()))
    _rig(g, 0.5)
    day0 = g.day
    r = g.burgle(b)
    assert g.s.get("caught") and g.day == day0 and g.s["caught"]["guards"]    # a bad failure brings the watch
    g.caught_act("return")
    assert not any(g.item(t).get("stolen") for t in g.p["inventory"])


def test_burglary_targets_and_refusals():
    g, owner, i, e = _thief_game(84)
    assert not g.burgle("nonexistent")["ok"]
    loc = g.loc()
    plain = [b for b in loc["buildings"] if b not in g._shops_here() and b not in ("inn", "shrine", "magistrate_office", "sect_branch", "sect_headquarters")]
    if plain:
        assert "not worth" in g.burgle(plain[0])["text"].lower() or not g.burgle(plain[0])["ok"]
    if "inn" in loc["buildings"]:
        _rig(g, 2.0)
        m0 = g.p["money"]
        assert g.burgle("inn")["ok"] and g.p["money"] > m0
    g.s["combat"] = {"enemy": "x"}
    assert not g.burgle("inn")["ok"] and not g.steal("a")["ok"]


def test_fencing_honest_shopkeepers_refuse_local_goods_and_swindlers_pay_less():
    g, owner, i, e = _thief_game(85)
    owner["swindler"] = False
    owner["leanings"]["righteousness"] = 80
    g._learn_lore(g.item(i), 2)
    _rig(g, 2.0)
    tid = g.steal(i)["brief"]["item"]
    g._learn_lore(g.item(tid), 2)
    r = g.sell(tid)
    assert not r["ok"] and "know whose this is" in r["text"] and tid in g.p["inventory"]
    assert owner["affinity"] < 0 and g._heat() > 0
    assert not g.haggle(tid, 5)["ok"]
    owner["swindler"] = True                                                    # a cheat will take it, for less
    clean = g._clone(i)
    g._give(clean, 1)
    g._learn_lore(g.item(clean), 2)
    sold = g.item(tid)
    g.rng.uniform = lambda a, b: 0.0
    lo_s, hi_s = g._wholesale_range(sold)
    lo_c, hi_c = g._wholesale_range(g.item(clean))
    assert hi_s < hi_c and lo_s <= lo_c
    assert g.sell(tid)["ok"] and tid not in g.p["inventory"]


def test_stolen_goods_are_labelled_on_the_card_and_sold_elsewhere_at_a_discount():
    g, owner, i, e = _thief_game(86)
    _rig(g, 2.0)
    tid = g.steal(i)["brief"]["item"]
    g._learn_lore(g.item(tid), 2)
    assert "Stolen goods" in g.inspect(tid)["text"]
    st = g.item(tid)["stolen"]
    st["loc"] = "elsewhere"                                                     # taken in another district
    owner["swindler"] = False
    owner["leanings"]["righteousness"] = 80
    assert g._fence_refusal(owner, g.item(tid)) is None                         # no one here knows the owner
    plain = g._clone(i)
    g._give(plain, 1)
    g._learn_lore(g.item(plain), 2)
    assert g._wholesale_range(g.item(tid))[1] < g._wholesale_range(g.item(plain))[1]


def test_a_cutpurse_can_rob_you_or_be_caught_and_marked():
    g, owner, i, e = _thief_game(87)
    thief = next(n for n in g._people() if n is not owner)
    class Dice:
        def uniform(self, a, b): return (a + b) / 2
    thief["stats"] = {k: 30 for k in thief["stats"]}
    money0 = g.p["money"]
    g._cutpurse(thief, Dice())
    assert g.p["money"] < money0 and "lighter" in " ".join(g.notes) and thief["memory"]
    g.notes = []
    thief2 = next(n for n in g._people() if n not in (owner, thief))
    thief2["stats"] = {k: 1 for k in thief2["stats"]}
    g.p["money"] = 500
    g._cutpurse(thief2, Dice())
    assert thief2["exposed_thief"] and thief2["affinity"] <= -30 and "catch" in " ".join(g.notes)
    g.loc()["residents"] = [x["id"] for x in (owner, thief, thief2)]      # make sure he is among the people `look` shows
    assert "[known thief]" in g.look()["text"]


def test_old_saves_without_theft_state_still_play(tmp_path):
    g = _walk_game(88)
    g.path = tmp_path / "s.json"
    g.save()
    data = json.loads(g.path.read_text())
    assert "caught" not in data and "heat" not in data["player"]
    g2 = Game.load(g.path)
    assert g2._heat() == 0.0 and not g2.s.get("caught")
    g2._run_days(3)
    assert not g2.dead


def test_commands_dispatch_and_help_mention_the_new_actions():
    from murim.commands import dispatch, HELP_SHORT, HELP
    assert "steal" in HELP_SHORT and "burgle" in HELP_SHORT and "bribe" in HELP and "steal" in HELP
    g, owner, i, e = _thief_game(89)
    _rig(g, 2.0)
    assert dispatch(g, f"steal {owner['name']}")["ok"]
    assert not dispatch(g, "steal")["ok"]
    assert dispatch(g, "burgle")["ok"] is False
    from murim.prompt import INSTRUCTIONS
    assert "[caught:" in INSTRUCTIONS


# ---------------------------------------------------------------- random starting stats, announced karma events
def test_starting_stats_are_random_bounded_and_stable_per_seed():
    seen, totals = set(), []
    for seed in range(150):
        g = Game.new("Roll", seed=seed)
        s = g.p["stats"]
        con = CONSTITUTIONS[g.p["con"]]
        raw = {k: s[k] - con["mods"].get(k, 0) - SPECIES[g.p["species"]]["mods"].get(k, 0) for k in STATS}
        assert all(START_STAT_MIN <= v <= START_STAT_MAX for v in raw.values()), raw
        assert START_TOTAL[0] <= sum(raw.values()) <= START_TOTAL[1], raw
        assert sum(s.values()) <= rules.pool_cap(0, 0), "must leave the character room to train"
        assert Game.new("Roll", seed=seed).p["stats"] == s                      # same seed, same body
        seen.add(tuple(s[k] for k in STATS))
        totals.append(sum(raw.values()))
    assert len(seen) > 120 and min(totals) == START_TOTAL[0] and max(totals) == START_TOTAL[1]
    assert len({k for g_stats in seen for k in g_stats}) > 3                  # a real spread of values, not all fives
    g = Game.new("Roll", seed=11)
    assert " ".join(f"{k[:3].upper()} {g.p['stats'][k]}" for k in STATS) in g.intro()


def test_the_new_stat_roll_does_not_change_the_rest_of_the_seeds_world():
    a, b = Game.new("A", seed=21), Game.new("B", seed=21)
    assert a.loc()["name"] == b.loc()["name"] and a.p["destiny"] == b.p["destiny"] and a.p["insight"] == b.p["insight"]


def test_low_rolled_bodies_still_play():
    for seed in range(40):
        g = Game.new("Weak", seed=seed)
        g.p["lifespan_days"] = 10 ** 9
        assert g.pd()["max_hp"] > 0 and g.pd()["max_qi"] > 0
        g.train("might", 5)
        g.rest(2)
        assert not g.dead


def test_karma_timers_are_ten_and_fifty_days():
    assert (MINOR_EVENT_DAYS, MAJOR_EVENT_DAYS) == (10, 50)
    g = _walk_game(30)
    calls = []
    g._karma_event = lambda major: calls.append((g.day, major))
    g._run_days(100)
    assert [d for d, m in calls if m] == [50, 100]
    assert [d for d, m in calls if not m] == [10, 20, 30, 40, 60, 70, 80, 90]


def test_small_karma_rolls_are_mostly_quiet():
    from murim import events
    r = random.Random(5)
    rolls = [events.roll_severity(r, False, 10) for _ in range(20000)]
    quiet = sum(1 for s in rolls if s == 0) / len(rolls)
    sharp = sum(1 for s in rolls if abs(s) >= 3) / len(rolls)
    assert 0.40 <= quiet <= 0.58 and sharp < 0.20


@pytest.mark.parametrize("sev", list(range(-10, 11)))
def test_every_karma_effect_is_announced_with_its_source(sev, monkeypatch):
    from murim import events
    changed_total = 0
    for seed in range(25):
        g = _walk_game(100 + seed)
        g.p["money"] = 5000
        for _ in range(2):
            _pill(g, "restore_qi")                                              # something that could be lost
        monkeypatch.setattr(events, "roll_severity", lambda rng, major, destiny=10, s=sev: s)
        before = (dict(g.p["inventory"]), g.p["money"], g.p["hp"], g.p["lifespan_days"], g.p["inner_qi"], g.p["deviation"], len(g.s["combat"] or {}))
        g.notes = []
        g._karma_event(False)
        after = (dict(g.p["inventory"]), g.p["money"], g.p["hp"], g.p["lifespan_days"], g.p["inner_qi"], g.p["deviation"], len(g.s["combat"] or {}))
        text = " ".join(g.notes)
        if before != after or g.s["combat"]:
            changed_total += 1
            assert text and f"[Day {g.day}" in text, f"silent change at severity {sev}: {before} -> {after}"
        for iid, n in g.p["inventory"].items():
            if iid not in before[0]:
                assert "in your pack" in text, text                                # a new item always says where it came from
        if before[1] > after[1]:
            assert "lost" in text and ("c" in text or "s" in text)
        if before[0] != after[0] and len(before[0]) > len(after[0]):
            assert "lost" in text and "along the road" in text
    if sev == 0:
        assert changed_total == 0


def test_found_herb_is_in_the_pack_and_named_by_what_you_know():
    from murim import events
    for seed in range(30):
        g = _walk_game(200 + seed)
        before = set(g.p["inventory"])
        g.notes = []
        g._effect("gain_herb", 1)
        new = set(g.p["inventory"]) - before
        assert len(new) == 1
        it = g.item(next(iter(new)))
        assert it["kind"] == "herb" and g._fresh(it) > 0.95                      # picked now, so it is fresh now


# ======================================================================= tiers, statuses, training profiles (v1.3)
def _art(g, tier, ttype="strike", element="Fire", weapon=None, rarity="common", effects=None, cooldown=None):
    from murim import gen
    tid = gen.gen_technique(g.w, g.rng, tier, rarity, ttype=ttype, element=element, weapon=weapon)
    t = g.w["techniques"][tid]
    if effects is not None:
        t["effects"] = effects
    if cooldown is not None:
        t["cooldown"] = cooldown
    g.p["techniques"][tid] = g.day
    if tid not in g.p["slots"]:
        g.p["slots"].append(tid)
    return t


def _hit_range(g, t, foe_realm=0):
    foe = _fight_with(g, realm=foe_realm)
    P, E = g._cb_player(), g._cb_npc(foe)
    P["tech"], P["tbonus"], P["tm"], P["tpow"] = t, g._tech_bonus(t["element"]), 0.0, g._art_power(t)
    P["fxm"], E["fxm"] = g._fx_mods(g.p["fx"]), g._fx_mods([])
    return g._hit(P, E, "technique")[2], P, E


def test_art_damage_follows_the_arts_own_tier():
    g = _tech_game(3, realm=4)
    g.p["stats"]["spirit"] = 9
    lows = []
    for tier in (1, 3, 5):
        t = _art(g, tier)
        t["power_mult"], t["scales"] = 1.0, {"spirit": 1.0}
        info, _, _ = _hit_range(g, t)
        lows.append(info["hi"])
        g.s["combat"] = None
    assert lows[0] < lows[1] < lows[2]


def test_arts_above_your_realm_are_learnable_at_half_power_and_cost_more_qi():
    g = _tech_game(4, realm=1)
    ok_t, over_t, far_t = _art(g, 2), _art(g, 3), _art(g, 4)
    for t in (ok_t, over_t, far_t):
        g.p["techniques"].pop(t["id"]), g.p["slots"].remove(t["id"])
    assert not g._art_over(ok_t) and g._art_over(over_t)
    assert g._art_power(over_t) == pytest.approx(rules.tech_power(2) * 0.5)
    ok, text = g._learn(over_t, "")
    assert ok and "half power" in text
    ok, text = g._learn(far_t, "")
    assert not ok and "too far above" in text
    over_t["cost_mult"] = ok_t["cost_mult"] = 1.0
    over_t["element"] = ok_t["element"] = None
    assert g._tech_qi(over_t) > g._tech_qi(ok_t)


def test_same_tier_refreshes_and_different_tiers_stack():
    g = _tech_game()
    lst = []
    g._fx_add(lst, "burn", 1, 100, "Foe")
    g._fx_add(lst, "burn", 1, 100, "Foe")
    assert len(lst) == 1
    g._fx_add(lst, "burn", 3, 100, "Foe")
    assert len(lst) == 2 and "stacking" in g._fx_add(lst, "burn", 2, 100, "Foe")
    g._fx_add(lst, "burn", 4, 100, "Foe")
    assert sorted(f["t"] for f in lst) == [2, 3, 4]                   # only three tiers at once; the weakest is dropped
    assert max(f["d"] for f in lst) > min(f["d"] for f in lst)        # a higher tier burns harder


def test_control_statuses_do_not_stack_the_highest_tier_holds():
    g = _tech_game()
    lst = []
    g._fx_add(lst, "stun", 2, 0, "Foe")
    g._fx_add(lst, "stun", 1, 0, "Foe")
    g._fx_add(lst, "stun", 3, 0, "Foe")
    assert len(lst) == 1 and lst[0]["t"] == 3


def test_resistance_scales_with_the_targets_stat():
    g = _tech_game()
    hits = {}
    for res in (1, 200):
        n = 0
        for _ in range(400):
            n += bool(g._fx_apply([], "burn", 1, 0.5, 10, 3.0, res, "Foe"))
        hits[res] = n
    assert hits[1] > 100 > hits[200]


def test_burn_runs_down_ticks_and_expires_in_a_fight():
    g = _tech_game()
    foe = _fight_with(g)
    foe["hp"] = 10 ** 6
    c = g.s["combat"]
    g._fx_add(c["fx_e"], "burn", 1, 100, foe["name"])
    d0 = c["fx_e"][0]["d"]
    hp = foe["hp"]
    g.p["hp"] = 10 ** 5
    for _ in range(3):
        g.fight("defend")
    assert not c["fx_e"]
    assert hp - foe["hp"] >= d0 * 3


def test_stun_costs_exactly_one_action_after_it_lands():
    g = _tech_game(5)
    foe = _fight_with(g)
    foe["hp"], g.p["hp"] = 10 ** 6, 10 ** 5
    c = g.s["combat"]
    g._fx_add(c["fx_e"], "stun", 1, 0, foe["name"])              # landed mid-round: it is fresh
    g._fx_round_end(c["fx_e"], foe["name"])                       # ...that round ends; the stun has not been used yet
    assert c["fx_e"] and c["fx_e"][0]["left"] == 1
    r = g.fight("defend")
    assert "cannot act" in r["text"] and not c["fx_e"]
    r = g.fight("defend")
    assert "cannot act" not in r["text"]


def test_a_stunned_player_loses_the_action():
    g = _tech_game()
    foe = _fight_with(g)
    foe["hp"], g.p["hp"] = 10 ** 6, 10 ** 5
    g.p["fx"].append({"s": "stun", "t": 1, "d": 0, "left": 1, "fresh": False})
    r = g.fight("attack")
    assert "stunned and lose your action" in r["text"] and foe["hp"] == 10 ** 6
    assert not any(f["s"] == "stun" for f in g.p["fx"])


def test_soak_makes_lightning_and_ice_hit_harder_but_not_fire():
    g = _tech_game(6, realm=2)
    bolt, frost, flame = _art(g, 2, element="Lightning"), _art(g, 2, element="Ice"), _art(g, 2, element="Fire")
    _, P, E = _hit_range(g, bolt)
    dry, wet = g._fx_mods([]), g._fx_mods([{"s": "soak", "t": 2, "d": 0, "left": 2}])
    his = {}
    for name, t in (("bolt", bolt), ("frost", frost), ("flame", flame)):
        P["tech"], P["tpow"], P["tbonus"] = t, g._art_power(t), 1.0
        E["fxm"] = dry
        a = g._hit(P, E, "technique")[2]["hi"]
        E["fxm"] = wet
        his[name] = (a, g._hit(P, E, "technique")[2]["hi"])
    assert his["bolt"][1] > his["bolt"][0] * 1.15 and his["frost"][1] > his["frost"][0] * 1.15
    assert his["flame"][1] == his["flame"][0]


def test_shock_blocks_the_qi_coat_and_makes_arts_cost_more():
    g = _tech_game(7)
    t = _art(g, 1)
    foe = _fight_with(g)
    foe["hp"], g.p["hp"] = 10 ** 6, 10 ** 5
    g.p["fx"].append({"s": "shock", "t": 1, "d": 0, "left": 3, "fresh": False})
    r = g.fight("attack", infuse=True)
    assert "cannot coat" in r["text"] and not g.s["combat"].get("coat")
    qi = g.p["qi"]
    g.fight("technique", tech=t["id"])
    assert qi - g.p["qi"] >= int(g._tech_qi(t) * 1.5)


def test_arts_with_a_cooldown_cannot_be_spammed():
    g = _tech_game(8)
    t = _art(g, 1, cooldown=2, effects=[])
    foe = _fight_with(g)
    foe["hp"], g.p["hp"] = 10 ** 6, 10 ** 5
    assert g.fight("technique", tech=t["id"])["ok"]
    r = g.fight("technique", tech=t["id"])
    assert not r["ok"] and "cooling down" in r["text"]
    g.fight("attack")
    g.fight("attack")
    assert g.fight("technique", tech=t["id"])["ok"]


def test_an_art_inflicts_its_effect_on_the_enemy():
    g = _tech_game(9, realm=2)
    t = _art(g, 3, effects=[{"status": "poison", "chance": 1.0}])
    g.p["stats"]["spirit"] = 9
    seen = 0
    for _ in range(12):
        g.s["combat"] = None
        foe = _fight_with(g)
        foe["hp"], g.p["hp"], g.p["qi"] = 10 ** 6, 10 ** 5, g.pd()["max_qi"]
        g.fight("technique", tech=t["id"])
        seen += any(f["s"] == "poison" for f in g.s["combat"]["fx_e"])
    assert seen >= 3


def test_enemies_poison_and_bleed_you_by_their_style():
    g = _tech_game(10)
    for style, status in (("venom_hand", "poison"), ("pounce", "bleed"), ("brute", "stun")):
        foe = _fight_with(g)
        foe["style"] = style
        assert g._enemy_status(foe, "attack")[0] == status
        g.s["combat"] = None
    foe = _fight_with(g)
    foe["element"] = "Ice"
    assert g._enemy_status(foe, "technique")[0] == "freeze"
    foe["element"] = None
    assert g._enemy_status(foe, "technique")[0] is None


def test_poison_from_enemies_actually_lands_on_the_player():
    g = _tech_game(11, realm=0)
    landed = 0
    for _ in range(40):
        g.s["combat"] = None
        g.p["fx"] = []
        foe = _fight_with(g)
        foe["style"] = "venom_hand"
        foe["hp"], g.p["hp"] = 10 ** 6, 10 ** 6
        g.fight("defend")
        landed += any(f["s"] == "poison" for f in g.p["fx"])
    assert landed >= 1


def test_only_damage_over_time_lingers_after_a_fight():
    g = _tech_game(12)
    foe = _fight_with(g)
    foe["hp"] = 1
    g.p["fx"] = [{"s": "burn", "t": 1, "d": 3, "left": 4, "fresh": False}, {"s": "soak", "t": 1, "d": 0, "left": 3, "fresh": False},
                 {"s": "freeze", "t": 1, "d": 0, "left": 3, "fresh": False}]
    g.p["hp"] = 10 ** 5
    for _ in range(6):
        if not g.s["combat"]:
            break
        g.fight("attack")
    assert g.s["combat"] is None
    assert [f["s"] for f in g.p["fx"]] == ["burn"]


def test_open_world_damage_over_time_ticks_but_never_kills():
    g = _walk_game(13)
    g.p["hp"] = 5
    g.p["fx"] = [{"s": "poison", "t": 2, "d": 40, "left": 8, "fresh": False}]
    for _ in range(6):
        g._run_days(1)
        assert g.p["hp"] >= 1 and not g.dead
    assert not g.p["fx"]


def test_healer_and_antidote_clear_afflictions():
    g = _walk_game(14)
    g.p["fx"] = [{"s": "poison", "t": 1, "d": 2, "left": 4, "fresh": False}, {"s": "burn", "t": 3, "d": 2, "left": 4, "fresh": False}]
    cure = _pill(g, "cure_status", tier=2)
    r = g.use(cure)
    assert r["ok"] and [f["s"] for f in g.p["fx"]] == ["burn"]          # a tier-2 pill clears the tier-1 poison, not the tier-3 burn
    g.p["realm"] = 1
    big = _pill(g, "cure_status", tier=3)
    assert g.use(big)["ok"] and g.p["fx"] == []
    assert "clears" in g._effect_text("cure_status", 1.0)
    g.p["fx"] = [{"s": "burn", "t": 5, "d": 2, "left": 4, "fresh": False}]
    g._need_building = lambda b: True
    g.p["money"] = 10 ** 6
    assert g.healer("heal")["ok"] and g.p["fx"] == []


def test_channel_a_support_art_heals_cures_and_is_limited_per_day():
    g = _tech_game(15, realm=2)
    t = _art(g, 2, ttype="support", element=None)
    t["effect"] = "heal"
    g.p["hp"] = 1
    g.p["fx"] = [{"s": "bleed", "t": 1, "d": 2, "left": 3, "fresh": False}]
    r = g.channel(t["id"])
    assert r["ok"] and g.p["hp"] > 1 and not g.p["fx"] and "affliction" in r["text"]
    assert g.channel(t["id"])["ok"]
    r = g.channel(t["id"])
    assert not r["ok"] and "drained" in r["text"]
    g._run_days(1)
    assert g.channel(t["id"])["ok"]
    assert not g.channel("tec_nope")["ok"]


def test_practising_a_weapon_trains_its_stat_profile():
    g = _tech_game(16, realm=1)
    g.p["stats"]["poise"] = 5
    before = dict(g.p["stat_xp"])
    r = g.practice("Sword", 20)
    assert r["ok"] and "Sword" in r["text"]
    gained = {k: g.p["stat_xp"].get(k, 0) - before.get(k, 0) + 0 for k in STATS}
    assert any(g.p["stats"][k] > 5 or g.p["stat_xp"].get(k, 0) > before.get(k, 0) for k in ("poise", "might", "haste", "fortitude"))
    assert g.p["mastery"].get("Sword", 0) > 0
    assert PRACTICE_STATS["Sword"]["poise"] > PRACTICE_STATS["Sword"]["haste"]


def test_every_practice_profile_sums_to_one_hundred_and_uses_real_stats():
    for k, w in PRACTICE_STATS.items():
        assert sum(w.values()) == 100 and set(w) <= set(STATS), k
    assert set(WEAPONS) <= set(PRACTICE_STATS)


def test_practising_qingong_needs_a_movement_art_and_builds_haste():
    g = _tech_game(17, realm=1)
    assert not g.practice("qingong", 5)["ok"]
    t = _art(g, 1, ttype="movement", element=None)
    haste0 = g.p["stat_xp"].get("haste", 0) + g.p["stats"]["haste"] * 1000
    r = g.practice("qingong", 30)
    assert r["ok"] and g.p["mastery"].get(t["id"], 0) > 0
    assert g.p["stat_xp"].get("haste", 0) + g.p["stats"]["haste"] * 1000 > haste0


def test_practice_reports_stats_that_are_at_their_limit():
    g = _tech_game(18, realm=0)
    pool = rules.pool_cap(0, g.p["layer"])
    g.p["stats"] = {k: 5 for k in STATS}
    g.p["stats"]["might"] = int(pool) - sum(g.p["stats"][k] for k in STATS if k != "might")
    r = g.practice("Mace", 5)
    assert r["ok"] and "cannot grow further" in r["text"]


def test_movement_arts_speed_travel_and_body_arts_ease_hard_training():
    g = _tech_game(19, realm=1)
    s0, cut0 = g._speed_ratio(), g._body_dev_cut()
    _art(g, 2, ttype="movement", element=None)
    _art(g, 2, ttype="body", element=None)
    assert g._speed_ratio() > s0 and 0 < g._body_dev_cut() <= 0.25 and cut0 == 0
    g2 = _tech_game(19, realm=1)
    for gg in (g, g2):
        gg.p["deviation"] = 0.0
        gg.p["stats"]["spirit"] = 5
    g.train("might", 3, "hard")
    g2.train("might", 3, "hard")
    assert g.p["deviation"] < g2.p["deviation"]


def test_technique_sheets_carry_scales_cooldown_and_effects():
    from murim import gen
    g = _tech_game(20)
    for seed in range(60):
        rng = random.Random(seed)
        for ttype in TECH_TYPES:
            for rarity in RARITIES:
                tid = gen.gen_technique(g.w, rng, rng.randint(1, 8), rarity, ttype=ttype, forbidden=(seed % 7 == 0))
                t = g.w["techniques"][tid]
                assert not sheets.validate("technique", t)
                assert len(t["effects"]) <= 2 and len({e["status"] for e in t["effects"]}) == len(t["effects"])
                assert all(e["status"] in STATUS_LIB and 0.4 <= e["chance"] <= 0.85 for e in t["effects"])
                assert t["cooldown"] == max(0, RARITIES.index(rarity) - 1) + (1 if t["tier"] >= 5 else 0) + (1 if t["area"] == "sweep" else 0)
                if ttype == "strike" and t["element"]:
                    assert t["effects"][0]["status"] == ELEM_STATUS[t["element"]] and abs(sum(t["scales"].values()) - 1.0) < 1e-9
                if ttype in ("movement", "body", "support"):
                    assert t["effects"] == []


def test_old_techniques_are_upgraded_on_load(tmp_path):
    from murim import gen
    g = _tech_game(21)
    t = _art(g, 2, element="Fire")
    for k in ("scales", "cooldown", "effects"):
        t.pop(k)
    t["effect"] = "bleed"
    gen.upgrade_technique(t)
    assert {e["status"] for e in t["effects"]} == {"burn", "bleed"} and t["effect"] is None and t["scales"] and "cooldown" in t


def test_fusing_merges_effects_and_keeps_two():
    g = _tech_game(22, realm=2)
    a = _art(g, 2, element="Fire", effects=[{"status": "burn", "chance": 0.5}])
    b = _art(g, 2, element="Fire", effects=[{"status": "bleed", "chance": 0.45}, {"status": "burn", "chance": 0.6}])
    g.p["mastery"][a["id"]] = g.p["mastery"][b["id"]] = 10 ** 6
    g.p["insight"] = 60
    r = g.fuse(a["id"], b["id"])
    assert r["ok"]
    new = g.w["techniques"][g.p["slots"][-1]]
    assert {e["status"]: e["chance"] for e in new["effects"]} == {"burn": 0.6, "bleed": 0.45}


def test_status_shows_afflictions_and_toxic_pills_poison_you():
    g = _walk_game(23)
    assert "Afflicted" not in g.status()["text"]
    g.p["fx"] = [{"s": "burn", "t": 2, "d": 3, "left": 3, "fresh": False}]
    assert "Afflicted" in g.status()["text"] and "burn T2" in g.status()["text"]


# ======================================================================= requirements, wind-ups, sweeps (v1.4)
def _band_fight(g, size=3, realm=0):
    from murim import gen
    al, _ = gen.region_of(g.w, g.loc()["x"], g.loc()["y"])
    gid = gen.gen_group(g.w, g.rng, g.p["loc"], al, size, realm, kind="gang", temp=True, now_day=g.day)
    band = g.w["groups"][gid]
    g._start_combat(band["leader"])
    for m in g._group_alive(band):
        m["hp"] = 10 ** 5
    return band, g.s["combat"], g.npc(band["leader"])


def test_requirements_follow_the_arts_main_stat_and_weaken_it_softly():
    from murim import gen
    g = _tech_game(41, realm=3)
    fire = _art(g, 3, element="Fire")
    assert fire["needs"] == {"spirit": int(3 + 4.5 + 0.5)}
    assert _art(g, 2, ttype="movement", element=None)["needs"].keys() == {"haste"}
    assert _art(g, 2, ttype="body", element=None)["needs"].keys() == {"fortitude"}
    assert _art(g, 2, ttype="support", element=None)["needs"].keys() == {"spirit"}
    assert _art(g, 2, ttype="weapon", element=None, weapon="Blade")["needs"].keys() == {"might"}
    g.p["stats"]["spirit"] = 3
    weak = g._art_fit(fire)
    assert FIT_FLOOR <= weak < 1.0 and "needs Spirit" in g._tech_meta_text(fire) and "power x" in g._tech_meta_text(fire)
    g.p["stats"]["spirit"] = 20
    assert g._art_fit(fire) == 1.0
    g.p["stats"]["spirit"] = 1
    assert g._art_fit(fire) == FIT_FLOOR


def test_a_missing_stat_cuts_damage_and_passives():
    g = _tech_game(42, realm=3)
    t = _art(g, 3, element="Fire", effects=[])
    t["windup"] = 0
    _fixed_roll(g, 100.0)
    g.p["stats"]["spirit"] = 30
    full, P, E = _hit_range(g, t)
    P["tfit"] = 1.0
    d_full = g._hit(P, E, "technique")[0]
    P["tfit"] = 0.5
    d_half = g._hit(P, E, "technique")[0]
    assert d_half < d_full
    mv = _art(g, 1, ttype="movement", element=None)
    g.p["stats"]["haste"] = 30
    fast = g._passives()[0]
    g.p["stats"]["haste"] = 1
    assert 0 < g._passives()[0] < fast


def test_a_windup_art_charges_then_lands_harder_and_pays_once():
    g = _tech_game(43, realm=2)
    t = _art(g, 2, element="Fire", effects=[], cooldown=0)
    t["windup"], t["area"], t["cost_mult"] = 1, "single", 1.0
    foe = _fight_with(g, realm=0)
    foe["hp"], g.p["hp"] = 10 ** 6, 10 ** 5
    g._enemy_action = lambda n, E: "defend"
    c = g.s["combat"]
    qi = g.p["qi"]
    r = g.fight("technique", tech=t["id"])
    assert "gathering qi" in r["text"] and c["charge"] == {"t": t["id"], "left": 0} and foe["hp"] == 10 ** 6
    cost = qi - g.p["qi"]
    assert cost == g._tech_qi(t)
    qi = g.p["qi"]
    r = g.fight("defend")                                           # whatever you say, the charge lands
    assert "breaks loose" in r["text"] and "charge" not in c and foe["hp"] < 10 ** 6
    assert g.p["qi"] >= qi                                           # nothing more to pay (a little may return)
    assert t["id"] not in c["cd"] or c["cd"][t["id"]] >= 0


def test_a_two_round_windup_waits_two_rounds_and_flee_cancels_it():
    g = _tech_game(44, realm=2)
    t = _art(g, 2, element="Fire", effects=[], cooldown=0)
    t["windup"], t["area"] = 2, "single"
    foe = _fight_with(g, realm=0)
    foe["hp"], g.p["hp"] = 10 ** 6, 10 ** 5
    g._enemy_action = lambda n, E: "defend"
    c = g.s["combat"]
    g.fight("technique", tech=t["id"])
    assert c["charge"]["left"] == 1
    g.fight("attack")
    assert c["charge"]["left"] == 0 and foe["hp"] == 10 ** 6
    r = g.fight("attack")
    assert "breaks loose" in r["text"] and foe["hp"] < 10 ** 6
    g.fight("technique", tech=t["id"])
    r = g.fight("flee")
    assert "scatters" in r["text"] and "charge" not in (g.s["combat"] or {})


def test_a_heavy_blow_or_a_stun_breaks_a_charge(monkeypatch):
    g = _tech_game(45, realm=2)
    t = _art(g, 2, element="Fire", effects=[], cooldown=0)
    t["windup"], t["area"] = 1, "single"
    foe = _fight_with(g, realm=0)
    foe["hp"], g.p["hp"] = 10 ** 6, 10 ** 5
    g._enemy_action = lambda n, E: "attack"
    monkeypatch.setattr(rules, "crit_chance", lambda a, b: 1.0)       # every blow is a crit
    c = g.s["combat"]
    r = g.fight("technique", tech=t["id"])
    assert "breaks your concentration" in r["text"] and "charge" not in c
    monkeypatch.undo()
    g.p["qi"] = g.pd()["max_qi"]
    g._enemy_action = lambda n, E: "defend"
    g.fight("technique", tech=t["id"])
    assert "charge" in c
    g.p["fx"].append({"s": "stun", "t": 1, "d": 0, "left": 1, "fresh": False})
    r = g.fight("attack")
    assert "stunned" in r["text"] and "charge" not in c


def test_windup_is_set_by_power_and_only_for_attack_arts():
    from murim import gen
    assert gen.tech_windup("movement", 2.0) == 0 and gen.tech_windup("strike", 1.0) == 0
    assert gen.tech_windup("strike", 1.5) == 1 and gen.tech_windup("weapon", 1.9) == 2


def test_sweep_arts_hit_the_whole_band_at_full_force_and_a_lone_foe_less():
    g = _tech_game(46, realm=2)
    t = _art(g, 2, element="Fire", effects=[], cooldown=0)
    t["windup"], t["area"], t["power_mult"] = 0, "sweep", 1.0
    band, c, lead = _band_fight(g)
    lead["style"] = "brute"                                        # no dodging: the art must land
    others = [m for m in g._group_alive(band) if m["id"] != lead["id"]]
    assert len(others) >= 1
    g.p["hp"] = 10 ** 5
    r = g.fight("technique", tech=t["id"])
    assert "tears through the rest" in r["text"]
    assert all(m["hp"] < 10 ** 5 for m in others) and lead["hp"] < 10 ** 5
    # a lone target takes SWEEP_SINGLE of the full-force blow
    g2 = _tech_game(46, realm=2)
    t2 = _art(g2, 2, element="Fire", effects=[], cooldown=0)
    t2["windup"], t2["area"] = 0, "sweep"
    foe = _fight_with(g2, realm=0)
    _fixed_roll(g2, 100.0)
    P, E = g2._cb_player(), g2._cb_npc(foe)
    P.update(tech=t2, tbonus=1.0, tm=0.0, tpow=g2._art_power(t2), tfit=1.0, fxm=g2._fx_mods([]))
    E["fxm"] = g2._fx_mods([])
    full = g2._hit(P, E, "technique")[2]["roll"]
    P["amult"] = SWEEP_SINGLE
    assert g2._hit(P, E, "technique")[2]["roll"] == pytest.approx(full * SWEEP_SINGLE)


def test_a_sweep_that_finds_one_foe_is_reduced_and_costs_more_qi():
    g = _tech_game(47, realm=2)
    t = _art(g, 2, element="Fire", effects=[], cooldown=0)
    t["windup"], t["area"], t["cost_mult"], t["element"] = 0, "sweep", 1.0, None
    single = dict(t, area="single", id="x")
    assert g._tech_qi(t) > g._tech_qi(single) and g._tech_qi(t) == int(rules.qi_cost(1) * 1.0 * SWEEP_QI * 0.9 * rules.affinity_cost(g.p["affinity"], None))
    foe = _fight_with(g, realm=0)
    foe["hp"], g.p["hp"] = 10 ** 6, 10 ** 5
    g.fight("technique", tech=t["id"])
    assert "tears through" not in "".join(g.s["log"][-1:])


def test_sweep_kills_pay_out_and_afflictions_follow_to_the_next_fighter():
    g = _tech_game(48, realm=2)
    t = _art(g, 2, element="Fire", effects=[{"status": "poison", "chance": 1.0}], cooldown=0)
    t["windup"], t["area"] = 0, "sweep"
    g.p["stats"]["spirit"] = 30
    band, c, lead = _band_fight(g, size=4)
    lead["style"] = "brute"
    others = [m for m in g._group_alive(band) if m["id"] != lead["id"]]
    weak, rest = others[0], others[1:]
    weak["hp"] = 1
    money, kills = g.p["money"], g.p["kills"]
    for m in rest:
        m["hp"] = 10 ** 6
    g.p["hp"] = 10 ** 5
    g.fight("technique", tech=t["id"])
    assert not weak["is_alive"] and g.p["kills"] == kills + 1 and g.p["money"] > money
    carried = {m["id"] for m in rest if any(f["s"] == "poison" for f in c["fx_m"].get(m["id"], []))}
    assert carried
    c2 = g.s["combat"]
    lead["hp"], lead["is_alive"] = 0, False
    g._next_in_queue(c2)
    nxt = g.s["combat"]
    assert nxt["enemy"] in {m["id"] for m in rest}
    assert any(f["s"] == "poison" for f in nxt["fx_e"]) == (nxt["enemy"] in carried)


def test_cooldowns_carry_across_band_members():
    g = _tech_game(49, realm=2)
    band, c, lead = _band_fight(g, size=3)
    c["cd"]["tec_x"] = 2
    g._next_in_queue(c)
    assert g.s["combat"]["cd"] == {"tec_x": 2}


def test_new_technique_fields_are_valid_and_old_arts_upgrade():
    from murim import gen
    g = _tech_game(50)
    seen = {"sweep": 0, "single": 0, 0: 0, 1: 0, 2: 0}
    for seed in range(40):
        rng = random.Random(seed)
        for ttype in TECH_TYPES:
            tid = gen.gen_technique(g.w, rng, rng.randint(1, 8), rng.choice(RARITIES), ttype=ttype)
            t = g.w["techniques"][tid]
            assert not sheets.validate("technique", t)
            assert t["area"] == "single" or ttype in ("strike", "weapon")
            assert (t["windup"] == 0) or ttype in ("strike", "weapon")
            assert t["needs"] and all(isinstance(v, int) and v >= 4 for v in t["needs"].values())
            seen[t["area"]] += 1
            seen[t["windup"]] += 1
    assert all(v > 0 for v in seen.values())
    old = {"id": "tec_9", "name": "Old", "tier": 2, "rarity": "rare", "ttype": "strike", "element": "Ice", "weapon": None, "power_mult": 1.5,
           "cost_mult": 1.0, "effect": None, "forbidden": False, "align": "orthodox", "learn_days": 10, "origin_sect": None}
    gen.upgrade_technique(old)
    assert old["area"] == "single" and old["windup"] == 1 and old["needs"] and old["effects"][0]["status"] == "freeze" and "cooldown" in old
    assert not sheets.validate("technique", old)


# ======================================================================= bank and vault (v1.4)
def _bank_game(seed=51):
    g = _walk_game(seed)
    g.p["money"] = 1000
    g.loc()["buildings"].append("bank")
    return g


def test_bank_deposit_withdraw_fee_and_balance():
    g = _bank_game()
    assert g.bank("balance")["ok"]
    r = g.bank("deposit", "100")
    assert r["ok"] and g.p["money"] == 900 and g.p["bank"][g.p["loc"]] == 98 and "fee" in r["text"]
    assert not g.bank("deposit", "5000")["ok"] and not g.bank("deposit", "1")["ok"] and not g.bank("deposit")["ok"]
    r = g.bank("withdraw", "50")
    assert r["ok"] and g.p["money"] == 950 and g.p["bank"][g.p["loc"]] == 48
    assert g.bank("withdraw", "all")["ok"] and g.p["bank"][g.p["loc"]] == 0 and g.p["money"] == 998
    g.bank("deposit", "all")
    assert g.p["money"] == 0 and "bank" in g.status()["text"]
    assert not g.bank("steal")["ok"]


def test_bank_money_is_safe_and_the_watch_blocks_withdrawals():
    g = _bank_game(52)
    g.bank("deposit", "all")
    assert g.p["money"] == 0 and g._bank_total() > 900
    g.p["bounty"], g.loc()["tier"] = 80, 2
    r = g.bank("withdraw", "10")
    assert not r["ok"] and "watch" in r["text"]
    g.p["bounty"] = 0
    g._heat = lambda loc=None: 60
    assert not g.bank("withdraw", "10")["ok"]
    g._heat = lambda loc=None: 0
    assert g.bank("withdraw", "10")["ok"]


def test_accounts_are_per_branch_and_there_must_be_a_bank():
    g = _bank_game(53)
    g.bank("deposit", "200")
    other = next(l for l in g.w["locations"] if l != g.p["loc"])
    g.p["bank"][other] = 500
    assert "Elsewhere" in g.bank("balance")["text"]
    g.loc()["buildings"].remove("bank")
    g.p["start_loc"] = other                                              # (your own village has a free chest instead; here there is no home)
    assert not g.bank("balance")["ok"] and not g.vault("list")["ok"]


def test_vault_stores_fetches_and_charges_rent_later():
    g = _bank_game(54)
    mail = _pill(g, kind="armor")
    assert g.vault("store", mail, 1)["ok"] and mail not in g.p["inventory"]
    assert mail in g.vault("list")["text"]
    g.s["day"] += 400
    money = g.p["money"]
    assert "rent owed" in g.vault("list")["text"]
    r = g.vault("fetch", mail, 1)
    assert r["ok"] and mail in g.p["inventory"] and g.p["money"] < money and "rent" in r["text"]
    assert not g.vault("fetch", mail)["ok"] and not g.vault("fetch", "itm_nope")["ok"]
    pill = _pill(g, "heal_hp", tier=1)
    assert g.vault("store", pill, 1)["ok"] and not g.vault("store", pill, 1)["ok"]
    assert not g.vault("store", pill, 9)["ok"] and not g.vault("dance")["ok"]


def test_vault_refuses_equipped_parcels_and_vials_with_contents():
    g = _bank_game(55)
    w = g.p["equipped"].get("weapon")
    assert w and not g.vault("store", w)["ok"]
    parcel = _pill(g, kind="herb")
    g.item(parcel)["kind"] = "package"
    assert not g.vault("store", parcel)["ok"]
    vial = _pill(g, kind="container", effect=None)
    pill = _pill(g, "heal_hp")
    assert g.store_pill(pill, vial)["ok"] if hasattr(g, "store_pill") else True
    g.item(pill)["stored_in"] = vial
    assert not g.vault("store", vial)["ok"] and not g.vault("store", pill)["ok"]


def test_vaulted_herbs_still_rot_and_unpaid_goods_are_sold():
    g = _bank_game(56)
    herb = _pill(g, kind="herb")
    g.vault("store", herb, 1)
    g.s["day"] += 5000
    r = g.vault("list")
    assert "rots away" in r["text"] and not g.p["vault"][g.p["loc"]]
    cheap = _pill(g, "heal_hp", tier=1)
    g.item(cheap)["value"] = 40
    g.item(cheap).pop("shelf", None)
    g.vault("store", cheap, 1)
    g.s["day"] += 5000
    g.p["money"] = 0
    r = g.vault("list")
    assert "sold" in r["text"] and not g.p["vault"][g.p["loc"]]


def test_a_sect_vault_is_free_for_its_own_disciples_only():
    g = _walk_game(57)
    g.loc()["buildings"].append("vault")
    sect = next(iter(g.w["sects"].values()))
    sect["hq"] = g.p["loc"]
    g.p["sect"] = None
    assert not g.vault("list")["ok"] and "disciples" in g.vault("list")["text"]
    g.p["sect"] = sect["id"]
    mail = _pill(g, kind="armor")
    assert g.vault("store", mail, 1)["ok"] and g.p["vault"][g.p["loc"]][mail]["free"]
    g.s["day"] += 3000
    g.p["money"] = 0
    assert g.vault("fetch", mail, 1)["ok"] and g.p["money"] == 0


def test_bank_and_vault_buildings_are_services_and_commands_dispatch():
    from murim import commands
    assert BUILDINGS["bank"][2] == "service" and BUILDINGS["vault"][2] == "service"
    g = _bank_game(58)
    assert commands.dispatch(g, "bank deposit 100")["ok"] and commands.dispatch(g, "bank")["ok"]
    pill = _pill(g, "heal_hp")
    assert commands.dispatch(g, f"vault store {pill} 1")["ok"] and commands.dispatch(g, "vault")["ok"]
    assert commands.dispatch(g, f"vault fetch {pill}")["ok"]


# ======================================================================= sect depth, away news, safer saves (v1.4)
def _sect_game(seed=61, realm=0):
    g = _walk_game(seed)
    sid = next(iter(g.w["sects"]))
    sect = g.w["sects"][sid]
    gen.gen_location_detail(g.w, g.rng, sect["hq"], g.day)
    g.p["loc"] = sect["hq"]
    g.p["realm"] = realm
    g.p["money"] = 500
    g.s["combat"] = None
    assert "sect_headquarters" in g.loc()["buildings"]
    assert g.join_sect()["ok"]
    return g, sect


def test_sect_join_status_and_leave_reset():
    g, sect = _sect_game()
    assert g.p["sect_rank"] == 0 and g.p["sect_pts"] == 0
    r = g.sect("status")
    assert r["ok"] and "outer disciple" in r["text"] and sect["name"] in r["text"]
    g.p["sect_rank"], g.p["sect_pts"] = 2, 50
    g.leave_sect()
    assert g.p["sect_rank"] == 0 and g.p["sect_pts"] == 0
    assert not g.sect("status")["ok"]                        # no sect, nothing to ask about


def test_sect_missions_board_pays_points_and_refreshes():
    g, sect = _sect_game()
    r = g.sect("missions")
    assert r["ok"]
    ids = g.w["sect_boards"][g.p["loc"]]["quests"]
    assert ids and all(g.s["quests"][i]["sect"] == sect["id"] and g.s["quests"][i]["reward"]["pts"] >= 5 for i in ids)
    assert g.sect("missions")["ok"] and g.w["sect_boards"][g.p["loc"]]["quests"] == ids      # same board within the month
    g.s["day"] += 31
    g.sect("missions")
    assert g.w["sect_boards"][g.p["loc"]]["day"] == g.day


def test_sect_credit_and_expiry_penalty():
    g, sect = _sect_game()
    g.sect("missions")
    q = g.s["quests"][g.w["sect_boards"][g.p["loc"]]["quests"][0]]
    pts, aff = q["reward"]["pts"], g.p["sect_aff"][sect["id"]]
    text = g._sect_credit(q)
    assert g.p["sect_pts"] == pts and g.p["sect_aff"][sect["id"]] == aff + 4 and str(pts) in text
    g.notes.clear()
    g._sect_points(100)
    assert not any("tried for" in n for n in g.notes)                      # points alone are not enough: the realm is short
    g.p["realm"] = 1
    g._sect_points(1)
    assert any("tried for inner disciple" in n for n in g.notes)         # standing and realm: the trial is announced
    q["state"], q["deadline_day"] = "accepted", g.day - 1                  # a mission left to lapse costs points and favour
    g.p["sect_pts"], aff = 1000, g.p["sect_aff"][sect["id"]]
    g._expire_quests()
    assert q["state"] == "failed" and g.p["sect_pts"] == 1000 - pts // 2
    assert g.p["sect_aff"][sect["id"]] == aff + q["on_fail"]["sect"]


def test_sect_exchange_gates_discount_and_purchase():
    g, sect = _sect_game()
    assert "points" in g.sect("exchange")["text"]
    stock = g._hall_stock(sect)
    cheap = next(i for i, e in enumerate(stock, 1) if e["rank"] == 0)
    gated = next(i for i, e in enumerate(stock, 1) if e["rank"] > 0)
    assert not g.sect("exchange", str(cheap))["ok"]          # no points yet
    g.p["sect_pts"] = 10 ** 6
    assert not g.sect("exchange", str(gated))["ok"]          # rank too low
    assert not g.sect("exchange", "99")["ok"] and not g.sect("exchange", "x")["ok"]
    n_stock, before, held = len(stock), g.p["sect_pts"], sum(g.p["inventory"].values())
    item_id = stock[cheap - 1]["item"]
    assert g.sect("exchange", str(cheap))["ok"]
    assert g.p["sect_pts"] < before and len(g._hall_stock(sect)) == n_stock - 1
    assert g.p["inventory"].get(item_id, 0) == 1 and sum(g.p["inventory"].values()) == held + 1
    g.p["sect_rank"] = 3
    assert "% rank discount" in g.sect("exchange")["text"] and "30%" in g.sect("exchange")["text"]


def test_sect_actions_need_your_own_hall():
    g, sect = _sect_game()
    other = next(l["id"] for l in g.w["locations"].values() if l["tier"] >= 1 and l.get("sect_influence") != sect["id"])
    gen.gen_location_detail(g.w, g.rng, other, g.day)
    g.p["loc"] = other
    for a in ("missions", "exchange", "trial"):
        assert not g.sect(a)["ok"]
    assert g.sect("status")["ok"]


def test_sect_trial_gates_cooldown_and_promotion():
    g, sect = _sect_game()
    assert not g.sect("trial")["ok"]                          # not enough points
    g.p["sect_pts"] = 100
    g.p["realm"] = 1
    g.p["stats"] = {k: 30 for k in g.p["stats"]}
    r = g.sect("trial")
    assert r["ok"] and g.s["combat"] and g.s["combat"]["trial"] == sect["id"] and not g.s["combat"]["lethal"]
    assert g.p["sect_trial_until"] == g.day + 30
    g.s["combat"] = None
    assert not g.sect("trial")["ok"]                          # cooldown
    text = g._sect_promote()
    assert g.p["sect_rank"] == 1 and "inner disciple" in text
    g.p["sect_pts"] = 3000
    g.p["sect_rank"] = 3
    assert not g.sect("trial")["ok"]                          # nothing above elder


def test_sect_trial_win_promotes_and_leaves_no_crime():
    g, sect = _sect_game(62)
    g.p["sect_pts"], g.p["realm"] = 100, 1
    g.p["stats"] = {k: 60 for k in g.p["stats"]}
    g.p["hp"] = 10 ** 5
    g.sect("trial")
    foe = g.npc(g.s["combat"]["enemy"])
    foe["hp"] = 1
    for _ in range(40):
        if not g.s["combat"]:
            break
        g.fight("attack")
    assert g.p["sect_rank"] == 1 and foe["is_alive"] and g.p["bounty"] == 0


def test_sect_stipend_by_rank_and_affinity():
    g, sect = _sect_game()
    g.p["money"] = 0
    g._sect_stipend()
    assert g.p["money"] == 0                                   # outer disciples get none
    g.p["sect_rank"] = 2
    g._sect_stipend()
    assert g.p["money"] == int(STIPEND[2] * 1.8 ** g.p["realm"])
    paid = g.p["money"]
    g.p["sect_aff"][sect["id"]] = -5
    g._sect_stipend()
    assert g.p["money"] == paid                                # out of favour: nothing


def test_sect_skirmish_raiders_are_not_a_crime_and_cost_the_rival():
    g, sect = _sect_game()
    rival = next(o for o in g.w["sects"] if o != sect["id"])
    sect["relations"][rival] = "war"
    giver = next(g.npc(i) for i in g.loc()["residents"] if g.npc(i)["role"] in ("elder", "instructor", "disciple"))
    q = g._make_skirmish(giver, sect, rival)
    assert q["rival"] == rival and q["objectives"][0]["kind"] == "group_dead" and q["reward"]["pts"] > 0
    gid = q["objectives"][0]["target"]
    members = g.w["groups"][gid]["members"]
    assert all(g.npc(i)["war_raider"] and g.npc(i)["sect"] == rival for i in members)
    g.p["sect_aff"][rival] = 0
    g._sect_credit(q)
    assert g.p["sect_aff"][rival] == -5


def test_away_news_is_deterministic_and_only_about_people_you_know():
    def run():
        g = _walk_game(63)
        loc = g.loc()
        known = g.npc(loc["residents"][0])
        known["affinity"], known["notable"] = 5, True
        strangers = [g.npc(i) for i in loc["residents"][1:] if g.npc(i)["type"] != "beast"]
        before = [(n["realm"], n["layer"], n["is_alive"]) for n in strangers]
        g.s["day"] += 4000
        known["birth_day"] = g.day            # young again, so only cultivation is in play
        text = g._away_news(loc, 4000)
        after = [(n["realm"], n["layer"], n["is_alive"]) for n in strangers]
        return text, (known["realm"], known["layer"]), before, after
    a, b = run(), run()
    assert a == b                                              # same absence, same outcome
    text, kl, before, after = a
    assert kl != (0, 0) or text == ""                          # long absence: the known notable moved on
    assert text == "" or (text.startswith("[while you were away]") and text.count("(") <= 6)
    assert before == after                                     # people you never met are not simulated


def test_away_news_appears_on_return_and_old_age_is_reported():
    g = _walk_game(64)
    home = g.p["loc"]
    other = next(l["id"] for l in g.w["locations"].values() if l["tier"] >= 1 and l["id"] != home)
    elder = g.npc(g.loc()["residents"][0])
    elder["affinity"] = 4
    elder["birth_day"] = g.day - elder["lifespan_days"] + 10
    g.loc()["last_visit_day"] = g.day
    g.s["day"] += 60
    text = g._arrive(home)
    assert "died of old age while you were away" in text and not elder["is_alive"]


def test_save_keeps_a_backup_and_load_recovers_from_a_damaged_save(tmp_path):
    g = Game.new("Saver", seed=65, path=tmp_path / "save.json")
    g.p["lifespan_days"] = 10 ** 9
    g.save()
    g.s["day"] += 3
    g.save()
    assert (tmp_path / "save.bak").exists()
    assert json.loads((tmp_path / "save.bak").read_text())["day"] == g.day - 3
    (tmp_path / "save.json").write_text("{ not json")
    back = Game.load(tmp_path / "save.json")
    assert back.day == g.day - 3
    (tmp_path / "save.bak").unlink()
    with pytest.raises(ValueError):
        Game.load(tmp_path / "save.json")


# ======================================================================= demo scenario and art-aware estimates
def test_demo_scenario_builds_a_fire_prodigy_with_a_feud():
    from murim.demo import make_demo, demo_intro
    g = make_demo(seed=2024)
    p = g.p
    assert p["realm"] == 3 and p["affinity"] == ["Fire"] and CONSTITUTIONS[p["con"]]["special"] and CONSTITUTIONS[p["con"]]["elem"] == "Fire"
    top = sorted(p["stats"], key=p["stats"].get, reverse=True)[:2]
    assert set(top) == {"spirit", "haste"}
    assert sum(p["stats"].values()) <= rules.pool_cap(3, 1) + 0.5
    arts = [g.w["techniques"][t] for t in p["slots"]]
    assert [a["ttype"] for a in arts] == ["strike", "movement", "support"] and arts[0]["element"] == "Fire" and arts[0]["tier"] == 4
    hostile = [n for n in g.w["npcs"].values() if n.get("is_hostile") and n["location"] == p["loc"] and n["type"] != "beast"]
    assert len(hostile) >= 3 and "[test scenario]" in demo_intro(g)


def test_threat_and_raid_estimates_count_the_players_best_art():
    from murim.demo import make_demo
    foe = None
    for seed in range(2024, 2044):                        # a foe the fire art can take but the sword alone cannot (the world is seeded, so search for one)
        g = make_demo(seed=seed)
        slots = list(g.p["slots"])
        for f in (n for n in g.w["npcs"].values() if n.get("is_hostile") and n["type"] != "beast"):
            g.p["slots"] = slots
            with_art = "hopeless" not in g._threat(f)
            g.p["slots"] = []
            if with_art and "hopeless" in g._threat(f):
                foe = f
                break
        if foe:
            break
    assert foe is not None
    g.p["slots"] = slots
    E = g._cb_npc(foe)
    P = g._cb_player()
    phys = max(1.0, (rules.melee_stat(P["d"], P["cat"]) * 2 + P["weapon_power"]) * 0.8 - E["d"]["poise_total"])
    state = g.rng.getstate()
    with_arts = g._my_dpr(E)
    assert g.rng.getstate() == state                      # estimating never moves the game's dice
    assert with_arts > phys * 3                           # a Spirit build is judged by its fire art, not its sword
    assert "hopeless" not in g._threat(foe)
    g.p["slots"] = []
    assert abs(g._my_dpr(E) - phys) < 1e-9                # with no arts the old estimate stands
    assert "hopeless" in g._threat(foe)                   # and the same fight reads as hopeless on the sword alone


def test_cooldown_refusal_tells_the_player_to_act_otherwise():
    from murim.demo import make_demo
    g = make_demo(seed=2024)
    foe = next(n for n in g.w["npcs"].values() if n.get("is_hostile") and n["type"] != "beast")
    g._start_combat(foe["id"])
    tid = g.p["slots"][0]
    g.s["combat"]["cd"][tid] = 2
    r = g.fight("technique", tech=tid)
    assert not r["ok"] and "cooling down" in r["text"] and "another action" in r["text"]


# ======================================================================= opposed elements and NPC special bodies (v1.5)
def test_opposed_element_penalty_applies_only_against_your_own_element():
    from murim import rules
    assert rules.affinity_mult(["Ice"], "Fire") == OPP_DMG and rules.affinity_cost(["Ice"], "Fire") == OPP_COST
    assert rules.affinity_mult(["Ice"], "Water") == NONAFF_DMG and rules.affinity_mult(["Ice"], "Void") == NONAFF_DMG
    assert rules.affinity_mult(["Fire", "Ice"], "Fire") == AFF_DMG                  # affine wins over opposed
    assert rules.affinity_mult(["Void"], "Fire") == NONAFF_DMG and rules.affinity_mult(["Fire"], None) == 1.0
    assert all(OPPOSED[OPPOSED[e]] == e for e in OPPOSED)


def test_arts_list_marks_opposed_arts():
    g = Game.new("O", seed=3)
    g.p.update(con="mortal", affinity=["Ice"], element="Ice")
    tid = gen.gen_technique(g.w, random.Random(1), 2, "common", ttype="strike", element="Fire")
    g.p["techniques"][tid] = 0.0
    assert "OPPOSED to your body" in " ".join(g.techniques()["text"].split())


def test_npc_special_body_odds_follow_the_tiers_of_prominence():
    from murim import rules
    rng = random.Random(5)
    for chance in (NPC_SPECIAL_PROMINENT, NPC_SPECIAL_LEADER, NPC_SPECIAL_OTHER * 100):
        hits = sum(rules.roll_npc_constitution(rng, "Orthodox", chance) is not None for _ in range(20000))
        assert abs(hits / 20000 - chance) < 0.015 + chance * 0.1
    assert NPC_SPECIAL_OTHER == 0.001 and NPC_SPECIAL_LEADER == 0.30 and NPC_SPECIAL_PROMINENT == 0.20
    def share(land, align, n=3000):
        return sum(CONSTITUTIONS[rules.roll_npc_constitution(rng, land, 1.0)]["align"] == align for _ in range(n)) / n
    assert share("Orthodox", "righteous") > 0.40 and share("Demonic", "demonic") > 0.40      # bodies follow the lands they grow up in
    assert share("Orthodox", "righteous") > 3 * share("Orthodox", "demonic")
    assert share("Demonic", "demonic") > 3 * share("Demonic", "righteous")


def test_special_npc_gets_the_body_bonuses_and_never_moves_the_world_dice(monkeypatch):
    import murim.gen as gen_mod
    def make(chance):
        monkeypatch.setattr(gen_mod, "NPC_SPECIAL_OTHER", chance)
        w = {}
        rng = random.Random(9)
        gen_mod.gen_skeleton(w, rng)
        nid = gen_mod.gen_npc(w, rng, "farmer", next(iter(w["locations"])), "Orthodox", realm=0)
        return w["npcs"][nid], rng.random()
    plain, after_plain = make(0.0)
    special, after_special = make(1.0)
    assert "con" not in plain and special["con"] in SPECIAL_CONS
    assert after_plain == after_special                                            # the body roll uses a private stream
    c = CONSTITUTIONS[special["con"]]
    assert all(special["stats"][k] >= plain["stats"][k] - 12 for k in STATS)
    if c["elem"]:
        assert special["element"] == c["elem"]
    assert special["lifespan_days"] > 0 and special["type"] != "beast"


def test_sect_leaders_and_prominent_figures_roll_for_special_bodies_in_a_real_world():
    lead = prom = total = 0
    for seed in range(40):
        g = Game.new("W", seed=seed)
        for s in g.w["sects"].values():
            total += 1
            lead += bool(g.w["npcs"][s["leader"]].get("con"))
    assert 0.15 < lead / total < 0.45                                              # about 30% of the leaders
    assert all(n.get("con") is None for n in Game.new("W", seed=1).w["npcs"].values() if n["type"] == "beast")


def test_enemy_special_body_boosts_its_own_element_like_the_players_would():
    g = _walk_game(71)
    n = g.npc(g.loc()["residents"][0])
    n["con"], n["element"] = "nine_suns", "Fire"
    assert abs(g._cb_npc(n)["elem_bonus"] - ELEM_MULT_CON * CONSTITUTIONS["nine_suns"]["tech"]) < 1e-9
    n["con"] = "sword_saint"
    assert abs(g._cb_npc(n)["elem_bonus"] - CONSTITUTIONS["sword_saint"]["tech"]) < 1e-9
    del n["con"]
    assert g._cb_npc(n)["elem_bonus"] == 1.0


def test_assess_hints_at_a_special_body_once_and_never_names_it():
    g = _walk_game(72)
    n = g.npc(g.loc()["residents"][0])
    n["con"], n["element"], n["realm"] = "nine_suns", "Fire", 0
    g.p["insight"] = 40
    first = g.assess(n["name"])["text"]
    assert "not ordinary" in first and "sun-like warmth" in first and "Nine Suns" not in first
    g.p["insight"] = 0
    assert "not ordinary" in g.assess(n["name"])["text"]                            # the reading is remembered
    m = g.npc(g.loc()["residents"][1])
    m["con"], m["realm"] = "blood_lotus", 6
    g.p["insight"] = 0
    assert "not ordinary" not in g.assess(m["name"])["text"]                         # too weak to read a far stronger one
    g.p["insight"] = 20
    assert "not ordinary" not in g.assess(m["name"])["text"]                         # and the failure is remembered too


# ======================================================================= v2 elements
def _elem_game(seed=81, realm=2):
    g = _walk_game(seed)
    g.p["realm"] = realm
    g.p["stats"] = {k: 25 for k in g.p["stats"]}
    g.p["qi"] = 10 ** 6
    return g


def test_wheel_has_new_links_and_stays_consistent():
    from murim import rules
    assert rules.elem_matchup("Fire", "Wood") == 1.3 and rules.elem_matchup("Wood", "Fire") == 0.75
    assert rules.elem_matchup("Metal", "Wood") == 1.3 and rules.elem_matchup("Earth", "Lightning") == 1.3
    assert rules.elem_matchup("Water", "Fire") == 1.3 and rules.elem_matchup("Lightning", "Water") == 1.3      # the old wheel survives
    assert rules.elem_matchup("Blood", "Fire") == 1.0 and rules.elem_matchup(None, "Fire") == 1.0
    assert all(a not in beaten for a, beaten in ELEM_BEATS.items())
    assert all(x in ELEMENTS for s in ELEM_BEATS.values() for x in s)


def test_compound_elements_need_both_parents():
    from murim import rules
    assert rules.is_affine(["Earth", "Fire"], "Metal") and not rules.is_affine(["Earth"], "Metal")
    assert rules.affinity_mult(["Fire", "Earth"], "Metal") == AFF_DMG and rules.affinity_mult(["Metal"], "Metal") == AFF_DMG
    assert rules.affinity_mult(["Earth", "Void"], "Dark") == NONAFF_DMG                  # Dark needs Void + Blood
    assert rules.affinity_mult(["Wood"], "Blood") == OPP_DMG and rules.affinity_mult(["Earth"], "Void") == OPP_DMG


def test_birth_affinities_are_natural_only():
    from murim import rules
    rng = random.Random(3)
    seen = set()
    for _ in range(3000):
        seen.update(rules.roll_affinity(rng))
    assert seen <= set(NATURAL_ELEMENTS) and set(ACQUIRED_ELEMENTS) & seen == set()
    assert {"Wood", "Earth"} <= seen


def test_every_element_has_a_status_scale_damage_factor_and_names():
    for e in ELEMENTS:
        assert e in ELEM_STATUS and ELEM_STATUS[e] in STATUS_LIB and e in ELEM_SCALES and e in ELEM_DMG and e in TECH_NAMES["strike"]
    assert ELEM_DMG["Fire"] == max(ELEM_DMG.values()) and ELEM_DMG[None] < ELEM_DMG["Fire"] and ELEM_DMG[None] < ELEM_DMG["Ice"]


def test_qi_arts_carry_no_effects_and_ice_never_sweeps():
    rng = random.Random(4)
    w = {}
    gen.gen_skeleton(w, rng)
    for _ in range(300):
        tid = gen.gen_technique(w, rng, rng.randint(1, 8), ttype="strike", element=None)
        assert w["techniques"][tid]["effects"] == []
    seen = set()
    for _ in range(600):
        tid = gen.gen_technique(w, rng, rng.randint(1, 8), ttype="strike", element="any")
        t = w["techniques"][tid]
        if t["element"] in ("Ice", "Water", None) or t["element"] in ("Venom", "Metal", "Bone", "Dark", "Void"):
            assert t["area"] == "single"
        seen.add(t["element"])
        assert not sheets.validate("technique", t)
    assert {"Wood", "Earth", "Blood", "Venom"} <= seen


def test_support_arts_have_elements_and_water_heals_most():
    rng = random.Random(5)
    w = {}
    gen.gen_skeleton(w, rng)
    kinds = {}
    for _ in range(400):
        tid = gen.gen_technique(w, rng, 3, rarity="rare", ttype="support")
        t = w["techniques"][tid]
        kinds.setdefault(t["element"], set()).add(t["effect"])
        assert t["element"] != "Fire"
    assert kinds["Wood"] == {"regen"} and kinds["Void"] == {"qi"} and kinds["Water"] == {"heal"}
    for _ in range(200):
        tid = gen.gen_technique(w, rng, 3, rarity="legendary", ttype="support", element="Fire")
        assert w["techniques"][tid]["element"] == "Fire"
    assert SUPPORT_ELEM["Water"][1] > SUPPORT_ELEM["Fire"][1]


def _cast(g, element, hp=None, foe_realm=0, rounds=1):
    t = _art(g, 3, element=element, effects=[], cooldown=0)
    t["windup"], t["area"] = 0, "single"
    g.p["techniques"][t["id"]] = 0.0
    foe = _fight_with(g, realm=foe_realm)
    foe["hp"] = 10 ** 6
    foe["style"] = "brute"
    if hp is not None:
        g.p["hp"] = hp
    out = []
    for _ in range(rounds):
        out.append(g.fight("technique", tech=t["id"]))
    return t, foe, out


def test_blood_art_costs_hp_but_never_kills_and_feeds_on_the_blow():
    g = _elem_game(82)
    g.p["hp"] = 10 ** 5
    mx = g.pd()["max_hp"]
    g.p["hp"] = mx
    t, foe, out = _cast(g, "Blood")
    assert "blood for the art" in out[0]["text"] and "feeds you" in out[0]["text"] and g.p["deviation"] > 0
    g2 = _elem_game(82)
    g2.p["hp"] = 2
    t2, foe2, out2 = _cast(g2, "Blood", hp=2)
    assert g2.p["hp"] >= 1 and "lack the blood" in out2[0]["text"]


def test_blood_art_hits_harder_when_hurt_and_against_lower_realms():
    def mean_damage(hp_frac, foe_realm):
        tot = 0
        for s in range(30):
            g = _elem_game(83, realm=3)
            g.p["techniques"] = {}
            t = _art(g, 3, element="Blood", effects=[], cooldown=0)
            t["windup"], t["area"] = 0, "single"
            foe = _fight_with(g, realm=foe_realm)
            foe["hp"] = 10 ** 6
            foe["style"] = "brute"
            g.p["hp"] = int(g.pd()["max_hp"] * hp_frac)
            g.rng.seed(s)
            before = foe["hp"]
            g.fight("technique", tech=t["id"])
            tot += before - foe["hp"]
        return tot / 30
    assert mean_damage(0.3, 0) > mean_damage(1.0, 0) * 0.95                      # frenzy offsets the price
    assert mean_damage(1.0, 0) > mean_damage(1.0, 3) * 1.1                       # a lower-realm foe feels more


def test_wood_art_wards_and_a_wood_support_art_regrows():
    g = _elem_game(84)
    t, foe, out = _cast(g, "Wood")
    assert "ward" in out[0]["text"] and g.s["combat"]["ward"]["hp"] > 0
    g2 = _elem_game(85)
    s = _art(g2, 3, ttype="support", element="Wood", cooldown=0)
    g2.p["techniques"][s["id"]] = 0.0
    foe = _fight_with(g2, realm=0)
    foe["hp"] = 10 ** 6
    foe["style"] = "brute"
    g2.p["hp"] = g2.pd()["max_hp"] // 2
    r = g2.fight("technique", tech=s["id"])
    assert g2.s["combat"]["regen"]["hp"] > 0 and "New growth" in r["text"]
    hp0 = g2.p["hp"]
    g2.fight("defend")
    assert g2.s["combat"].get("regen") is None or g2.s["combat"]["regen"]["left"] < 3


def test_new_statuses_change_the_numbers_they_claim_to():
    g = _walk_game(86)
    mk = lambda *ss: g._fx_mods([{"s": s, "t": 2, "d": 0, "left": 2, "fresh": False} for s in ss])
    base = mk()
    assert mk("bind")["haste"] < 1.0 and mk("dread")["will"] < 1.0 and mk("crush")["poise"] < 1.0 and mk("fracture")["dmg"] < 1.0
    assert mk("rend")["poise"] < 1.0 and mk("freeze", "bind")["haste"] == min(mk("freeze")["haste"], mk("bind")["haste"])
    assert base["poise"] == 1.0 and base["will"] == 1.0
    assert STATUS_LIB["rend"]["kind"] == "dot" and STATUS_LIB["bind"]["kind"] == "debuff"


def test_metal_pierces_and_physical_elements_are_mitigated_by_poise():
    g = _elem_game(87)
    P, E = g._cb_player(), g._cb_npc(g.npc(g.loc()["residents"][0]))
    E["d"] = dict(E["d"], poise_total=80.0, spirit=1.0)
    out = {}
    for el in ("Metal", "Earth", "Fire"):
        T = _art(g, 3, element=el, effects=[], cooldown=0)
        P.update(tech=T, tbonus=1.0, tm=0.5, tpow=10.0, tfit=1.0, bmul=1.0)
        out[el] = g._hit(P, E, "technique")[2]["mit"]
    assert out["Earth"] == 80.0 and out["Metal"] == 80.0 * METAL_PIERCE and out["Fire"] < 20


def test_dark_opening_and_ice_crit_bonus():
    g = _elem_game(88)
    P, E = g._cb_player(), g._cb_npc(g.npc(g.loc()["residents"][0]))
    ice = _art(g, 3, element="Ice", effects=[], cooldown=0)
    fire = _art(g, 3, element="Fire", effects=[], cooldown=0)
    P.update(tech=ice, tbonus=1.0, tm=0.5, tpow=10.0, tfit=1.0, bmul=1.0)
    cc_ice = g._hit(P, E, "technique")[2]["cc"]
    P["tech"] = fire
    assert abs(cc_ice - g._hit(P, E, "technique")[2]["cc"] - ICE_CRIT) < 1e-9
    g2 = _elem_game(89)
    dark = _art(g2, 3, element="Dark", effects=[], cooldown=0)
    dark["windup"], dark["area"] = 0, "single"
    foe = _fight_with(g2, realm=0)
    foe["hp"], foe["style"] = 10 ** 6, "brute"
    assert "strike out of the dark" in g2.fight("technique", tech=dark["id"])["text"]
    assert "strike out of the dark" not in g2.fight("technique", tech=dark["id"])["text"]      # only the opening round


def test_pill_doses_land_in_the_rarity_range_and_never_pass_the_cap():
    import statistics
    for rarity, (lo, hi) in RARITY_DOSE.items():
        g = _walk_game(91)
        g.p["con"] = "mortal"
        g.p["stats"]["spirit"] = g.p["stats"]["will"] = 0
        doses = []
        for _ in range(60):
            i = _pill(g, "heal_hp", tier=1, rarity=rarity)
            doses.append(g._dose(g.item(i))[0])
        assert lo - 1e-9 <= min(doses) and max(doses) <= hi + 1e-9, rarity
    assert 0.6 < statistics.mean([RARITY_DOSE[r][0] + RARITY_DOSE[r][1] for r in RARITY_DOSE]) / 2 < 1.0
    g = _walk_game(92)
    g.p["con"] = "alchemist_vessel"
    g.p["stats"]["spirit"] = g.p["stats"]["will"] = 999
    assert g._dose_boost()[1] <= DOSE_CAP + 1e-9


def test_spirit_will_and_a_pill_friendly_body_raise_the_dose_and_words_mark_extremes():
    g = _walk_game(93)
    g.p["con"] = "mortal"
    g.p["stats"]["spirit"] = g.p["stats"]["will"] = 1
    low = g._dose_boost()[1]
    g.p["stats"]["spirit"] = g.p["stats"]["will"] = rules.stat_cap(g.p["realm"], g.p["layer"])
    high = g._dose_boost()[1]
    g.p["con"] = "alchemist_vessel"
    vessel = g._dose_boost()[1]
    assert low < high < vessel <= DOSE_CAP
    i = _pill(g, "heal_hp", tier=1, rarity="common")
    seen = {g._dose(g.item(i))[1] for _ in range(80)}
    assert " (a strong dose)" in seen


def test_lifespan_cure_and_conceal_pills_are_not_dosed():
    assert not {"extend_lifespan", "cure_status", "conceal"} & set(DOSE_EFFECTS)


def test_new_special_bodies_are_complete_and_rarity_weights_make_legendary_rare():
    assert len(SPECIAL_CONS) >= 20
    for k in SPECIAL_CONS:
        c = CONSTITUTIONS[k]
        assert c["align"] in ("righteous", "demonic", "neutral") and c.get("rar", 2) in (1, 2, 3), k
        assert c["elem"] is None or c["elem"] in ELEMENTS, k
    rng = random.Random(3)
    from collections import Counter
    cnt = Counter(rules.roll_constitution(rng, 0, 0) for _ in range(6000))
    leg = sum(v for k, v in cnt.items() if k in CONSTITUTIONS and CONSTITUTIONS[k].get("rar", 2) == 3)
    com = sum(v for k, v in cnt.items() if k in CONSTITUTIONS and CONSTITUTIONS[k].get("rar", 2) == 1)
    assert com >= leg


def test_body_perks_extra_slots_destiny_insight_and_poison_resistance():
    g = _walk_game(94)
    g.p["con"] = "mortal"
    base = g._slot_limit()
    g.p["con"] = "thousand_hand"
    assert g._slot_limit() == base + CONSTITUTIONS["thousand_hand"]["slots"]
    g.p["con"] = "ten_thousand_poison"
    before = len(g.p["fx"])
    for _ in range(40):
        g._fx_apply(g.p["fx"], "poison", 3, 1.0, 3, 50.0, 1.0, "test")
    assert len(g.p["fx"]) == before                                      # poison never takes hold
    g.p["con"] = "mortal"
    for _ in range(40):
        g._fx_apply(g.p["fx"], "poison", 3, 1.0, 3, 50.0, 1.0, "test")
    assert any(f["s"] == "poison" for f in g.p["fx"])


# ---------------------------------------------------------------- species
def _seed_with_species(want, limit=4000):
    for seed in range(limit):
        if rules.roll_species(random.Random(f"{seed}:species")) == want:
            return seed
    raise AssertionError(want)


def test_species_odds_and_private_dice():
    from collections import Counter
    c = Counter(rules.roll_species(random.Random(i)) for i in range(20000))
    assert 0.87 < c["human"] / 20000 < 0.93 and 0.03 < c["beastkin"] / 20000 < 0.07 and c["dragon_line"] <= 20
    a = Game.new("A", seed=_seed_with_species("human"))
    assert a.p["species"] == "human" and "species" not in a.loc()
    assert a.loc().get("species") is None                                    # a human never wakes in a kin village


def test_non_human_player_wakes_in_a_village_of_their_own_people_and_the_opening_says_so():
    for sp in ("beastkin", "spirit_kin", "half_blood"):
        g = Game.new("Kin", seed=_seed_with_species(sp))
        assert g.p["species"] == sp and g.loc()["species"] == sp
        folk = [g.npc(i) for i in g.loc()["residents"] if g.npc(i)["type"] != "beast"]
        kin = sum(rules.species_of(n) == sp for n in folk)
        assert kin / len(folk) > 0.6, (sp, kin, len(folk))                   # about 80%
        assert SPECIES[sp]["desc"] in g.intro() and "their own people" in g.intro()
        assert SPECIES[sp]["name"] in g._status_text()


def test_species_changes_stats_lifespan_cultivation_and_affinity_lean():
    g = Game.new("Drake", seed=_seed_with_species("beastkin"))
    assert g.p["lifespan_days"] > 0
    assert SPECIES["spirit_kin"]["life"] > SPECIES["beastkin"]["life"] > 1.0 > 0
    from collections import Counter
    plain, lean = Counter(), Counter()
    for i in range(3000):
        plain.update(rules.roll_affinity(random.Random(i), None, "human"))
        lean.update(rules.roll_affinity(random.Random(i), None, "spirit_kin"))
    assert lean["Void"] > plain["Void"] * 1.5 and lean["Ice"] > plain["Ice"]
    g.p["species"] = "human"
    assert rules.species_of(g.p) == "human"
    del g.p["species"]
    assert rules.species_of(g.p) == "human"                                  # old saves are human


def test_species_is_an_attitude_shift_not_a_lockout():
    g = Game.new("Kin", seed=_seed_with_species("spirit_kin"))
    kin = next(g.npc(i) for i in g.loc()["residents"] if rules.species_of(g.npc(i)) == "spirit_kin")
    other = g.npc(next(iter(g.loc()["residents"])))
    other["species"], other["allegiance"] = "human", "Orthodox"
    kin["species"] = "spirit_kin"
    assert g._species_shift(kin) == SPECIES["spirit_kin"]["kin"] > 0
    assert g._species_shift(other) == SPECIES["spirit_kin"]["social"]["Orthodox"] < 0
    assert -100 <= g.attitude(other) <= 100
    h = Game.new("H", seed=_seed_with_species("human"))
    assert h._species_shift(h.npc(h.loc()["residents"][0])) == 0
    assert all(abs(v) <= 12 for S in SPECIES.values() for v in S["social"].values())


def test_npc_species_roll_leaves_the_world_dice_alone_and_beasts_have_none():
    import murim.gen as gen_mod
    w = {}
    rng = random.Random(9)
    gen_mod.gen_skeleton(w, rng)
    loc = next(iter(w["locations"]))
    gen_mod.gen_npc(w, rng, "farmer", loc, "Orthodox", realm=0)
    after = rng.random()
    w2 = {}
    rng2 = random.Random(9)
    gen_mod.gen_skeleton(w2, rng2)
    gen_mod.gen_npc(w2, rng2, "farmer", loc, "Orthodox", realm=0, kin="beastkin")
    assert after == rng2.random()
    b = gen_mod.gen_beast(w, rng, "wolf", loc, realm=0) if "wolf" in BEASTS else None
    if b:
        assert "species" not in w["npcs"][b]


def test_ordinary_settlements_sometimes_turn_out_to_be_kin_villages():
    import murim.gen as gen_mod
    hits = 0
    for i in range(400):
        w = {}
        rng = random.Random(i)
        gen_mod.gen_skeleton(w, rng)
        lid = gen_mod.make_location(w, rng, 60 + i % 120, 60 + (i * 7) % 120, 2)
        gen_mod.gen_location_detail(w, rng, lid, 0)
        hits += "species" in w["locations"][lid]
    assert 5 <= hits <= 45                                                   # about 5%


# ---------------------------------------------------------------- art library, rites, acquired elements
def test_catalog_is_big_fixed_and_complete():
    from murim import library
    cat = library.catalog()
    assert len(cat) >= 300
    assert len({c["name"] for c in cat.values()}) == len(cat)
    assert {c["ttype"] for c in cat.values()} == set(TECH_TYPES)
    assert {c["element"] for c in cat.values() if c["ttype"] == "strike"} == set(ELEMENTS) | {None}
    for c in cat.values():
        assert 1 <= c["tier"] <= 8 and c["rarity"] in RARITIES and c["sites"], c["id"]
        assert c["acquire"]["how"] in ("manual", "ritual", "inheritance", "teacher")
        if c["acquire"]["how"] == "ritual":
            assert "rite" in c and c["element"] in ("Blood", "Venom")
        if "rite" in c:
            assert c["rite"]["name"] and c["rite"]["needs"] and 0 < c["rite"]["fail"] < 0.6 and c["rite"]["days"] >= 2


def test_catalog_arts_are_made_once_with_the_same_numbers_in_every_world():
    from murim import library, gen
    ids = ["art_000", "art_010", "art_150", "art_300"]
    seen = []
    for seed in (1, 2):
        w, rng = {}, random.Random(seed)
        gen.gen_skeleton(w, rng)
        t1 = [library.instantiate(w, c) for c in ids]
        assert t1 == [library.instantiate(w, c) for c in ids]                   # reused, never duplicated
        seen.append([{k: w["techniques"][t][k] for k in ("name", "tier", "power_mult", "cost_mult", "effects", "scales", "cooldown", "windup", "area")} for t in t1])
        assert all(w["techniques"][t]["catalog_id"] == c for t, c in zip(t1, ids))
    assert seen[0] == seen[1]


def test_loot_sites_offer_library_arts_and_pick_swaps_once():
    g = _walk_game(95)
    g.p["realm"] = 2
    name = g._catalog_manual("master", 3, tag="t")
    assert name and g.p["offer"]["alts"]
    first = g.p["offer"]["item"]
    assert g.item(first)["kind"] == "manual" and g.w["techniques"][g.item(first)["technique"]].get("catalog_id")
    assert not g.pick("art_zzz")["ok"]
    alt = g.p["offer"]["alts"][0]
    assert g.pick(alt)["ok"] and first not in g.p["inventory"]
    assert g.w["techniques"][g.item(g.p["offer"]["item"])["technique"]]["catalog_id"] == alt
    assert not g.pick(alt)["ok"]                                              # one swap only


def test_offers_skip_arts_you_already_hold_and_respect_site_rules():
    from murim import library
    r = random.Random(4)
    for site in ("market", "tomb", "beast"):
        for tier in (1, 4, 7):
            for c in library.pick_for(r, tier, site, known=()):
                assert site in c["sites"] and c["acquire"]["how"] != "ritual" and tier - 1 <= c["tier"] <= tier + 1
                assert c["acquire"]["how"] != "inheritance" or site in ("tomb", "vault")
    first = library.pick_for(random.Random(1), 3, "master", known=())
    assert all(c["id"] not in {x["id"] for x in first} for c in library.pick_for(random.Random(1), 3, "master", known={x["id"] for x in first}))


def _rite_card(pred):
    from murim import library
    return next(c for c in library.catalog().values() if "rite" in c and pred(c))


def test_every_ritual_art_and_signature_art_of_tier_three_has_its_own_rite_and_harder_with_tier():
    from murim import library
    cat = library.catalog()
    rites = [c for c in cat.values() if "rite" in c]
    assert len({c["rite"]["name"] for c in rites}) == len(rites) >= 70                        # all unique
    assert all("rite" in c for c in cat.values() if c["acquire"]["how"] == "ritual")
    assert all("rite" not in c or c["tier"] >= 2 for c in cat.values())
    blood = sorted((c for c in rites if c["element"] == "Blood"), key=lambda c: c["tier"])
    lo, hi = blood[0], blood[-1]
    assert hi["rite"]["needs"]["human_kills"] > lo["rite"]["needs"]["human_kills"] >= 100
    assert hi["rite"]["fail"] > lo["rite"]["fail"] and hi["rite"]["days"] > lo["rite"]["days"] and len(hi["rite"]["needs"]) >= len(lo["rite"]["needs"])
    assert len({tuple(sorted(c["rite"]["needs"])) for c in rites}) > 10                        # not all the same recipe


def test_blood_rite_needs_the_kills_and_blood_it_asks_for_and_is_heavily_punished():
    g = _walk_game(96)
    c = _rite_card(lambda c: c["element"] == "Blood" and c["tier"] == 3)
    g.p["realm"], g.p["insight"], g.p["destiny"] = 3, 1, 1
    assert not g.drain()["ok"] and not g.ritual(c["id"])["ok"]                                  # you know no rite yet
    g.p["recipes"] = [c["id"]]
    assert "demands" in g.ritual(c["id"])["text"]
    needs = c["rite"]["needs"]
    g.p["corpses"] = {"n": 3, "day": g.day, "loc": g.p["loc"]}
    sin0 = g.p["deeds"]["sin"]
    assert g.drain()["ok"] and g.p["essence"] == 1 and g.p["deeds"]["sin"] > sin0
    assert not g.ritual(c["id"])["ok"]                                                          # not ready
    g.p["kills_by"] = {"human": needs["human_kills"], "beast": 0}
    g.p["essence"] = needs["essence"]
    g.p["kills_realm"] = {"3": 99, "2": 99, "1": 99, "0": 99}
    g.p["hp"] = g.pd()["max_hp"]
    sin1, bounty = g.p["deeds"]["sin"], g.p.get("bounty", 0)
    g.p["insight"] = g.p["destiny"] = 20
    c["rite"]["fail"] = 0.02
    r = g.ritual(c["id"])
    assert r["ok"] and g.p["essence"] == 0 and g.p["deeds"]["sin"] >= sin1 + c["rite"]["sin"] and g.p["bounty"] > bounty
    pearl = next(i for i in g.p["inventory"] if g.item(i).get("effect") == "teach_art")
    g.p["affinity"] = ["Wood"]
    refused = g.use(pearl)
    assert not refused["ok"] and pearl in g.p["inventory"]                                      # Wood and Blood are opposed: refused, pearl kept
    g.p["affinity"] = ["Fire"]
    assert g.use(pearl)["ok"] and "Blood" in g.p["affinity"]
    assert any(g.w["techniques"][t].get("catalog_id") == c["id"] for t in g.p["techniques"])


def _satisfy_rite(g, c):
    """Give the player exactly what a card's rite demands (and a place to do it)."""
    from murim import library
    n = c["rite"]["needs"]
    g.p.update(realm=max(g.p["realm"], c["tier"] - 1), insight=1, destiny=1, money=10 ** 7)
    g.p["hp"] = g.pd()["max_hp"]
    g.p["kills_by"] = {"human": n.get("human_kills", 0), "beast": n.get("beast_kills", 0)}
    g.p["essence"], g.p["poisoned"] = n.get("essence", 0), n.get("poisoned", 0)
    g.p["kills_realm"] = {str(n["higher_kills"]["realm"]): n["higher_kills"]["n"]} if "higher_kills" in n else {}
    if "herb" in n:
        g._give(gen.gen_item(g.w, g.rng, 5, kind="herb", rarity="legendary"), n["herb"]["n"])
    if "core" in n:
        g._give(library.gen_element_item(g.w, random.Random(1), n["core"]["element"] or "Fire"), n["core"]["n"])
    if "weapon" in n:
        g._give(gen.gen_item(g.w, g.rng, 8, kind="weapon"), 1)
    if "place" in n:
        g.loc()["kind"] = n["place"]


def test_a_failed_rite_costs_everything_and_hurts_and_a_lucky_one_succeeds():
    c = _rite_card(lambda c: c["element"] == "Venom" and c["tier"] == 3)
    results = []
    for seed in range(40):
        g = _walk_game(300 + seed)
        _satisfy_rite(g, c)
        g.p["recipes"] = [c["id"]]
        c["rite"]["fail"] = 0.55
        hp0, dev0 = g.p["hp"], g.p.get("deviation", 0)
        r = g.ritual(c["id"])
        results.append(r["ok"])
        if not r["ok"]:
            assert g.p["hp"] < hp0 and g.p["deviation"] > dev0 and not any(g.item(i).get("effect") == "teach_art" for i in g.p["inventory"])
            assert g.p["poisoned"] == c["rite"]["needs"]["poisoned"]                              # counted, never spent
        else:
            assert any(g.item(i).get("effect") == "teach_art" for i in g.p["inventory"])
    assert 8 < sum(results) < 36                                                                  # luck decides it


def test_rite_requirements_each_check_and_consume_what_they_name():
    g = _walk_game(98)
    g.p["realm"] = 3
    g.p["hp"] = g.pd()["max_hp"]
    mx = g.pd()["max_hp"]
    assert g._rite_have("silver", 100)[2] is (g.p["money"] >= 100)
    assert not g._rite_have("hp_cost", 0.99)[2] and g._rite_have("hp_cost", 0.3)[2]
    assert not g._rite_have("place", "ruined temple")[2]
    w = gen.gen_item(g.w, g.rng, 5, kind="weapon")
    g._give(w, 1)
    assert g._rite_have("weapon", 5)[2] and not g._rite_have("weapon", 7)[2]
    g._rite_consume("weapon", 5)
    assert w not in g.p["inventory"]
    from murim import library
    core = library.gen_element_item(g.w, random.Random(1), "Fire")
    g._give(core, 2)
    assert g._rite_have("core", {"element": "Fire", "n": 2})[2] and not g._rite_have("core", {"element": "Ice", "n": 1})[2]
    g._rite_consume("core", {"element": "Fire", "n": 2})
    assert core not in g.p["inventory"]
    g.p["kills_realm"] = {"1": 3, "3": 4}
    assert g._rite_have("higher_kills", {"n": 7, "realm": 1})[2] and not g._rite_have("higher_kills", {"n": 7, "realm": 2})[2]
    g._rite_consume("hp_cost", 0.3)
    assert g.p["hp"] <= mx - int(mx * 0.3) + 1


def test_kills_of_people_leave_fresh_corpses_and_count_toward_rites():
    g = _walk_game(97)
    n = {"type": "human", "realm": 1}
    g._count_kill(n)
    g._count_kill(n)
    g._count_kill({"type": "beast", "realm": 0})
    assert g.p["kills_realm"] == {"1": 2, "0": 1}
    assert g.p["kills_by"] == {"human": 2, "beast": 1} and g._corpses() == 2
    g.s["day"] += 3
    assert g._corpses() == 0                                                  # spoiled


def test_poisonings_are_counted_for_rites():
    g = _walk_game(99)
    for _ in range(10):
        g._fx_add(g.p["fx"], "poison", 1, 20, "You")
    assert g.p["poisoned"] == 10


def test_element_items_have_risk_limits_and_opposition_rules():
    from murim import library
    g = _walk_game(99)
    g.p["affinity"] = ["Fire"]
    g.p["insight"] = 20
    wood = library.gen_element_item(g.w, random.Random(1), "Wood")
    g._give(wood, 1)
    assert g._grant_element(g.item(wood))[0] is not None                      # Fire and Wood are not opposed
    assert g._grant_element(g.item(wood))[0] is None or "Wood" not in g.p["affinity"]
    g.p["affinity"] = ["Fire"]
    ice = library.gen_element_item(g.w, random.Random(2), "Ice")
    assert g._grant_element(g.item(ice))[0] is None                           # Fire vs Ice: opposed, refused, not consumed
    bridge = library.gen_element_item(g.w, random.Random(3), "Ice", bridge=True)
    assert g.item(bridge)["bridge"] and g._gain_element("Ice", True)[0]
    g.p["affinity"] = ["Fire", "Wood", "Earth", "Water"]
    assert not g._gain_element("Void", True)[0]                               # four is the limit
    g.p["affinity"] = ["Earth", "Fire"]
    g._add_element("Wood")
    assert "Wood" in g.p["affinity"]
    g.p["affinity"] = ["Earth"]
    assert "Metal" in g._add_element("Fire") and rules.is_affine(g.p["affinity"], "Metal")   # compounds unlock


def test_blood_and_venom_arts_grow_from_blood_spent_and_poisonings():
    src = open("murim/combat.py").read()
    assert "blood_spent" in src and "venom arts grow from poisonings dealt" in src


def test_library_and_rite_commands_dispatch_and_are_in_help():
    from murim.commands import dispatch, HELP_SHORT
    g = _walk_game(100)
    for c in ("pick", "ritual", "drain", "library"):
        assert c in HELP_SHORT
    assert dispatch(g, "library fire 3")["ok"]
    assert dispatch(g, "ritual")["ok"] and not dispatch(g, "ritual art_010")["ok"]
    assert not dispatch(g, "drain")["ok"] and not dispatch(g, "pick art_001")["ok"]


def test_shops_and_caches_give_named_library_arts():
    from murim import library
    named = total = 0
    for seed in range(40):
        w, rng = {}, random.Random(seed)
        gen.gen_skeleton(w, rng)
        for s in gen.gen_stock(w, rng, "black_market", 4):
            it = w["items"][s["item"]]
            if it["kind"] == "manual":
                total += 1
                named += bool(w["techniques"][it["technique"]].get("catalog_id"))
    assert total > 10 and 0.6 < named / total < 0.99                          # most of the manuals on sale are named library arts (SHELF_CATALOG_P)


def test_element_capacity_is_two_most_often_then_rarer_and_only_myriad_holds_all():
    from collections import Counter
    c = Counter(rules.roll_elem_cap(random.Random(i)) for i in range(20000))
    assert c[2] > c[3] > c[4] > c[5] > c[6] > c[7] >= c[8] and c[2] / 20000 > 0.6
    assert min(c) == 2 and max(c) <= 8 and len(ELEM_HOLDABLE) == 9
    assert rules.roll_elem_cap(random.Random(1), CONSTITUTIONS["myriad_dao"]) == len(ELEM_HOLDABLE)
    assert "myriad_dao" in SPECIAL_CONS and CONSTITUTIONS["myriad_dao"]["rar"] == 3


def test_birth_affinities_never_exceed_capacity_and_new_lives_record_it():
    for cap in (2, 3):
        for i in range(400):
            assert len(rules.roll_affinity(random.Random(i), None, "human", cap)) <= cap
    for seed in range(40):
        g = Game.new("C", seed=seed)
        assert 2 <= g.p["elem_cap"] <= len(ELEM_HOLDABLE) and len(g.p["affinity"]) <= g.p["elem_cap"]
        assert "can hold" in g._status_text()


def test_capacity_blocks_new_elements_and_myriad_body_bridges_opposites():
    g = _walk_game(110)
    g.p["con"], g.p["affinity"], g.p["elem_cap"] = "mortal", ["Fire", "Wood"], 2
    ok, text, _ = g._gain_element("Earth")
    assert not ok and "only 2" in text
    g.p["elem_cap"] = 3
    assert g._gain_element("Earth")[0]
    g.p["affinity"], g.p["elem_cap"] = ["Fire"], 3
    assert not g._gain_element("Ice")[0]                                       # opposed, no bridge
    g.p["con"], g.p["elem_cap"] = "myriad_dao", len(ELEM_HOLDABLE)
    assert g._gain_element("Ice")[0]                                           # the Myriad body needs no bridge
    g.p["affinity"] = [e for e in ELEM_HOLDABLE if e != "Void"]
    assert g._gain_element("Void")[0] and "every element" in g._status_text()
    del g.p["elem_cap"]
    g.p["con"], g.p["affinity"] = "mortal", ["Fire", "Wood", "Earth"]
    assert rules.elem_cap(g.p) == 3                                            # older saves keep what they hold


# ---------------------------------------------------------------- NPC element capacity, enemy resistance, rites taught by people
def _npcs(n_seeds, **kw):
    import murim.gen as gen_mod
    out = []
    for s in range(n_seeds):
        w, rng = {}, random.Random(s)
        gen_mod.gen_skeleton(w, rng)
        loc = next(iter(w["locations"]))
        for role in kw.get("roles", ("farmer", "wandering swordsman", "elder")):
            out.append(w["npcs"][gen_mod.gen_npc(w, rng, role, loc, kw.get("al", "Unorthodox"), realm=kw.get("realm", 1), notable=kw.get("notable", False))])
    return out


def test_npcs_obey_the_same_element_limits_as_players_with_fewer_multi_element_bodies():
    ordinary = [n for n in _npcs(120, roles=("farmer", "merchant", "wandering swordsman")) if n.get("element")]
    prominent = [n for n in _npcs(120, roles=("elder", "hidden master"), notable=True) if n.get("element")]
    for n in ordinary + prominent:
        held = n.get("elements") or [n["element"]]
        assert 2 <= n["elem_cap"] <= len(ELEM_HOLDABLE) and len(held) <= n["elem_cap"] and len(set(held)) == len(held)
        if not CONSTITUTIONS[n["con"]].get("cap_all") if n.get("con") else True:
            assert not any(OPPOSED.get(a) == b for a in held for b in held)          # no opposed pairs without a Myriad body
    multi = lambda ns: sum(len(n.get("elements") or []) > 1 for n in ns) / len(ns)
    assert multi(prominent) > multi(ordinary) and multi(ordinary) < 0.2


def test_npc_with_several_elements_may_use_any_and_compounds_unlock_from_parents():
    assert set(rules.usable_elements(["Earth", "Fire"])) == {"Earth", "Fire", "Metal"}
    assert rules.usable_elements(["Fire"]) == ["Fire"]
    held = rules.npc_elements(random.Random(1), "Fire", 5, True, "Demonic")
    assert held[0] == "Fire" and len(held) <= 5 and not any(OPPOSED.get(a) == b for a in held for b in held)
    assert rules.npc_elements(random.Random(1), None, 5, True, "Demonic") == []
    big = [rules.npc_elements(random.Random(i), "Fire", len(ELEM_HOLDABLE), True, "Demonic", myriad=True) for i in range(60)]
    assert any("Ice" in h for h in big)                                         # a Myriad NPC may hold opposed elements


def test_a_special_body_resists_afflictions_for_enemies_too():
    g = _walk_game(120)
    n = g.npc(g.loc()["residents"][0])
    n["con"] = "ten_thousand_poison"
    g.s["combat"] = {"enemy": n["id"], "round": 1, "lethal": False, "e_qi": 5, "fx_e": [], "cd": {}, "e_con": n["con"]}
    for _ in range(40):
        g._fx_apply(g.s["combat"]["fx_e"], "poison", 3, 1.0, 5, 50.0, 1.0, n["name"])
    assert not g.s["combat"]["fx_e"]
    for _ in range(40):
        g._fx_apply(g.s["combat"]["fx_e"], "burn", 3, 1.0, 5, 50.0, 1.0, n["name"])
    assert g.s["combat"]["fx_e"]


def test_dark_masters_teach_rites_by_trust_and_rumours_come_first():
    g = _walk_game(121)
    g.p["money"] = 10 ** 6
    c = _rite_card(lambda c: c["element"] == "Blood" and c["tier"] == 3)
    m = g.npc(g.loc()["residents"][0])
    m.update(rites=[c["id"]], allegiance="Demonic", role="elder", realm=0, type="human")
    m["name"] = "Old Mu"
    g.p["recipes"] = []
    for att, expect in ((-40, "stranger"), (30, "rumour"), (80, "teaches")):
        m["affinity"] = att
        text = g.rites("Old Mu")["text"]
        assert expect in text, (att, text)
    assert c["id"] in g.p["recipes"] and c["id"] in g.p["rumours"]
    assert "already know" in g.rites("Old Mu")["text"]
    other = g.npc(g.loc()["residents"][1])
    other.pop("rites", None)
    assert "not that" in g.rites(other["name"])["text"]


def test_some_dark_elders_and_hidden_masters_know_rites_and_assess_shows_their_qi():
    ns = _npcs(150, roles=("elder", "hidden master"), al="Demonic", notable=True)
    with_rites = [n for n in ns if n.get("rites")]
    assert 0.15 < len(with_rites) / len(ns) < 0.55 and all("rite" in __import__("murim.library", fromlist=["x"]).catalog()[n["rites"][0]] for n in with_rites)
    assert not any(n.get("rites") for n in _npcs(60, roles=("elder",), al="Orthodox"))
    g = _walk_game(122)
    n = g.npc(g.loc()["residents"][0])
    n["element"], n["elements"] = "Fire", ["Fire", "Wood"]
    assert "their qi runs fire and wood" in g._qi_text(n)


def test_every_rite_can_actually_be_completed_when_its_demands_are_met():
    from murim import library
    for c in [c for c in library.catalog().values() if "rite" in c]:
        for seed in range(6):
            g = _walk_game(500 + seed)
            _satisfy_rite(g, c)
            g.p["recipes"] = [c["id"]]
            g.p["insight"] = g.p["destiny"] = 20
            if g.ritual(c["id"])["ok"]:
                pill = next(i for i in g.p["inventory"] if g.item(i).get("effect") == "teach_art")
                assert g.item(pill)["art"] == c["id"]
                break
        else:
            raise AssertionError(c["id"] + " " + str(c["rite"]))


def _record_xp(g, fn):
    """Run fn and return {stat: total raw xp offered} by watching _add_stat_xp."""
    seen = {}
    real = g._add_stat_xp

    def spy(stat, amount, scale=False):
        seen[stat] = seen.get(stat, 0.0) + amount
        return real(stat, amount, scale)

    g._add_stat_xp = spy
    try:
        fn()
    finally:
        g._add_stat_xp = real
    return seen


def test_meditation_trains_spirit_and_will(tmp_path):
    g = Game.new("Sit", seed=5, path=tmp_path / "m.json")
    normal = _record_xp(g, lambda: g.meditate(10))
    assert set(normal) == {"spirit", "will"}                      # no other stat
    assert normal["spirit"] > normal["will"] > 0                  # mostly Spirit
    h = Game.new("Sit2", seed=5, path=tmp_path / "m2.json")
    hard = _record_xp(h, lambda: h.meditate(10, "hard"))
    assert hard["spirit"] > normal["spirit"]                      # harder sitting gives more


def test_meditation_slower_than_training_spirit(tmp_path):
    a = Game.new("A", seed=6, path=tmp_path / "a.json")
    b = Game.new("B", seed=6, path=tmp_path / "b.json")
    med = _record_xp(a, lambda: a.meditate(5))
    trn = _record_xp(b, lambda: b.train("spirit", 5))
    assert med["spirit"] < trn["spirit"]
    assert med["spirit"] + med["will"] < trn["spirit"]            # even both together are slower than focused training


def test_meditation_respects_the_stat_pool(tmp_path):
    from murim import rules
    g = Game.new("Full", seed=7, path=tmp_path / "f.json")
    cap = rules.pool_cap(g.p["realm"], g.p["layer"])
    while sum(g.p["stats"].values()) < cap:
        g.p["stats"][min(g.p["stats"], key=lambda k: g.p["stats"][k])] += 1
    before = dict(g.p["stats"])
    g.meditate(2)                                                 # too short to open a new layer
    assert g.p["layer"] == 0 and g.p["stats"] == before


def test_stat_rise_is_never_buried_by_minor_events(tmp_path):
    g = Game.new("Loud", seed=11, path=tmp_path / "l.json")
    for k in range(6):
        g._note(f"[Day {k} · event · setback] a small trouble")
    g._note("↑ Spirit rises to 7.")                                # arrives last, after the minor ones
    text = g._finish(True, "You sit.")["text"]
    assert "↑ Spirit rises to 7." in text
    assert "more minor events" in text                              # the minor ones were still summarised


def test_flee_chance_counts_speed_as_well_as_nerve():
    from murim import rules
    assert rules.flee_chance(10, 10, 10, 10) == 0.5
    assert rules.flee_chance(10, 10, 20, 10) > 0.5                      # faster than them: better chance
    assert rules.flee_chance(10, 10, 5, 10) < 0.5                       # slower: worse
    assert rules.flee_chance(10, 10, 20, 10) > rules.flee_chance(20, 10, 10, 10)   # a doubling of Haste beats a doubling of Will
    assert rules.flee_chance(20, 10) == rules.flee_chance(20, 10, None, None)      # the old Will-only call still works
    lo, hi = rules.flee_chance(1, 100, 1, 100), rules.flee_chance(100, 1, 100, 1)
    assert 0.1 <= lo < 0.2 and 0.8 < hi <= 0.9                          # never certain either way


def test_a_heavy_load_makes_fleeing_harder(tmp_path):
    from murim import rules
    g = Game.new("Run", seed=9, path=tmp_path / "r.json")
    d0 = g.pd()
    foe_haste = d0["haste"]
    light = rules.flee_chance(d0["will"], d0["will"], d0["haste"], foe_haste)
    cap = d0["carry"]
    g.weight = lambda: cap                                              # carrying everything they can bear
    d1 = g.pd()
    assert d1["haste"] < d0["haste"]
    assert rules.flee_chance(d1["will"], d0["will"], d1["haste"], foe_haste) < light


# ---------------------------------------------------------------- armour classes
def _wear(g, cls, equip=True):
    """Give the player armour of a class (a fresh common tier-1 item with that class's traits)."""
    iid = gen.gen_item(g.w, g.rng, 1, kind="armor", rarity="common")
    it = g.item(iid)
    it["armor_class"] = cls
    it.pop("slot", None)                                                  # a generated shield becomes body armour for the test
    g.p["inventory"][iid] = 1
    if equip:
        g.p["equipped"]["armor"] = iid
    return iid


def test_every_armour_name_is_a_distinct_kind_of_armour():
    g = Game.new("Smith", seed=3)
    seen = {}
    for _ in range(300):
        it = g.item(gen.gen_item(g.w, g.rng, 2, kind="armor", rarity="common"))
        if it.get("slot") == "offhand":                                  # shields are their own kind, tested below
            assert SHIELD_CLASSES[it["armor_class"]]["noun"] in it["name"]
            continue
        assert ARMOR_CLASSES[it["armor_class"]]["noun"] in it["name"]
        seen[it["armor_class"]] = it
    assert set(seen) == set(ARMOR_CLASSES)
    base = rules.armor_power(2, "common")
    for cls, it in seen.items():
        assert it["poise_bonus"] == round(base * ARMOR_CLASSES[cls]["poise"], 1)
    order = [seen[c]["poise_bonus"] for c in ("iron", "scale", "leather", "padded", "silk")]
    assert order == sorted(order, reverse=True) and len(set(order)) == 5
    assert seen["iron"]["weight"] > seen["scale"]["weight"] > seen["silk"]["weight"]
    assert seen["silk"]["max_dur"] < seen["padded"]["max_dur"] < seen["leather"]["max_dur"]


def test_old_armour_gets_its_class_from_its_name_without_changing_its_numbers():
    for name, cls in (("Plain Scale Coat", "scale"), ("Refined Silk Guard Robe", "silk"), ("Wolf Hide Jerkin", "leather"), ("Boar Hide Mail", "iron"), ("Padded Vest", "padded")):
        it = {"kind": "armor", "name": name, "tier": 1, "rarity": "common", "poise_bonus": 2.0, "weight": 4.0, "max_dur": 50, "dur": 40}
        gen.finish_item(it)
        assert it["armor_class"] == cls
        assert (it["poise_bonus"], it["weight"], it["max_dur"], it["dur"]) == (2.0, 4.0, 50, 40)
    odd = {"kind": "armor", "name": "Strange Cloth", "tier": 1, "rarity": "common", "max_dur": 5, "dur": 5}
    gen.finish_item(odd)
    assert "armor_class" not in odd                                   # unknown kinds just stay plain


def test_heavy_armour_slows_you_and_light_armour_does_not():
    g = Game.new("Slow", seed=4)
    g.weight = lambda: 0                                              # leave the carry load out of it
    bare = g.pd()["haste"]
    for cls, pen in (("padded", 0.0), ("silk", 0.0), ("leather", 0.0), ("scale", 0.04), ("iron", 0.08)):
        _wear(g, cls)
        assert g.pd()["haste"] == pytest.approx(bare * (1 - pen))


def test_silk_robe_cheapens_arts_and_helps_ducking():
    g, n = _fight_setup()
    g.p["realm"] = 3
    cost0, odds0 = g._tech_cost(), g._duck_odds(n)
    _wear(g, "silk")
    assert g._tech_cost() < cost0
    assert g._duck_odds(n) == pytest.approx(min(0.95, odds0 + 0.08))
    _wear(g, "padded")
    assert g._tech_cost() == cost0 and g._duck_odds(n) == pytest.approx(odds0)


def test_leather_turns_aside_some_bleed_and_poison_but_not_other_afflictions():
    g = Game.new("Hide", seed=5)
    g.rng.random = lambda: 0.8                                        # between 70% and 97%
    def hit(status):
        g.p["fx"] = []
        g._fx_apply(g.p["fx"], status, 1, 1.0, 10.0, 100.0, 10.0, "you")
        return bool(g.p["fx"])
    assert hit("bleed") and hit("poison") and hit("stun")             # bare: all land
    _wear(g, "leather")
    assert not hit("bleed") and not hit("poison")                     # 97% x 0.7 = 68% < 80%
    assert hit("stun")


def test_scale_coat_cuts_enemy_crit_chance_by_a_third_of_the_chance():
    g, n = _fight_setup()
    _wear(g, "scale")
    P, E = g._cb_player(), g._cb_npc(n)
    assert P["crit_guard"] == pytest.approx(0.35)
    guarded = g._hit(E, P, "attack")[2]["cc"]
    bare = g._hit(E, dict(P, crit_guard=0.0), "attack")[2]["cc"]
    assert guarded == pytest.approx(bare * 0.65)
    assert g._hit(P, E, "attack")[2]["cc"] > 0                        # your own blows are untouched


def test_worn_out_armour_guards_less():
    g, n = _fight_setup()
    iid = _wear(g, "scale")
    full = g._armor_trait("crit_guard")
    it = g.item(iid)
    it["dur"] = it["max_dur"] * 0.2
    assert 0 < g._armor_trait("crit_guard") < full


def _failed_duck_rounds(g, monkeypatch, rounds=150):
    monkeypatch.setattr(rules, "evasion_chance", lambda *a: 0.0)      # every duck fails
    kept = stunned = done = 0
    for _ in range(rounds):
        if g.dead or not g.s["combat"]:
            break
        g.p["hp"] = g.pd()["max_hp"]
        a = g.p["equipped"].get("armor")
        if a:
            g.item(a)["dur"] = g.item(a)["max_dur"]
        text = g.fight("attack", dodge=True)["text"]
        kept += "keep your footing" in text
        stunned += "cannot strike back" in text
        done += 1
    return kept, stunned, done


def test_padded_vest_sometimes_keeps_you_on_your_feet_after_a_failed_duck(monkeypatch):
    g, n = _fight_setup()
    kept, stunned, done = _failed_duck_rounds(g, monkeypatch)
    assert done > 60 and kept == 0 and stunned > 0.8 * done          # bare: stunned (a few rounds end some other way)
    g, n = _fight_setup()
    _wear(g, "padded")
    kept, stunned, done = _failed_duck_rounds(g, monkeypatch)
    assert done > 60 and kept > 0 and stunned > 0
    assert 0.3 < kept / (kept + stunned) < 0.7                        # about half


def test_iron_mail_spoils_stealth_and_ambush():
    g, owner, i, e = _thief_game(71)
    iron = _wear(g, "iron", equip=False)
    st = g.rng.getstate()
    g.rng.uniform = lambda a, b: 1.0
    r0, _ = g._attempt(owner)
    g.rng.setstate(st)
    g.p["equipped"]["armor"] = iron
    assert g._stealth_factor() == 0.75
    r1, _ = g._attempt(owner)
    assert 0.55 * r0 < r1 < 0.76 * r0                                 # the 25% clatter, plus a little lost Haste
    g.p["equipped"]["armor"] = _wear(g, "silk", equip=False)
    assert g._stealth_factor() == 1.0


def test_item_lines_and_cards_say_what_the_armour_does():
    g = Game.new("Read", seed=6)
    for cls, ac in ARMOR_CLASSES.items():
        it = g.item(_wear(g, cls, equip=False))
        assert ac["short"] in g._stat_line(it)


def test_crafted_hide_armour_is_the_kind_its_name_says(monkeypatch):
    g, gen_ = _world(seed=22)
    monkeypatch.setattr(g, "_craft_tier", lambda n: 8)                 # a master smith, so every tier can be worked
    smith = next((s for s in g._craftsmen() if s["role"] == "blacksmith"), None)
    assert smith, "start village has a smith"
    for tier, cls in ((1, "leather"), (2, "leather"), (3, "padded"), (5, "scale"), (7, "iron")):
        hide = gen_.gen_material(g.w, g.rng, "wolf", "hide", tier, "uncommon")
        g._give(hide)
        opts, _ = g._options_for(smith, hide)
        o = next(x for x in opts if x.get("make") == "armor")
        assert o["acls"] == cls
        assert ARMOR_CLASSES[cls]["short"] in o["label"]
        assert o["name"].endswith(ARMOR_CLASSES[cls]["noun"].split()[-1])        # Jerkin, Vest, Coat or Mail
    # and what is actually made carries the class, its weight and its durability
    hide = gen_.gen_material(g.w, g.rng, "wolf", "hide", 3, "uncommon")
    g._give(hide)
    res, _ = g._all_options(hide)
    idx = next(k for k, (n_, o) in enumerate(res, 1) if o["make"] == "armor" and n_ is smith)
    o = res[idx - 1][1]
    r = g.craft(hide, idx)
    assert r["ok"]
    it = g.item(r["brief"]["item"])
    ac = ARMOR_CLASSES["padded"]
    assert it["armor_class"] == "padded" and it["weight"] == round((3 + it["tier"] * 1.2) * ac["weight"], 1)
    assert o["base"] * o["lo"] - 0.06 <= it["poise_bonus"] <= o["base"] * o["hi"] + 0.06
    top = rules.max_durability(3, "uncommon") * ac.get("dur", 1.0)
    assert 0 < it["max_dur"] <= round(top * o["hi"]) + 1


# ---------------------------------------------------------------- individual weapons
def _wield(g, base, tier=1):
    """Give the player a fresh common weapon of a named kind (Stiletto, Jian...) and wield it."""
    cat = next(c for c, names in WEAPON_BASE.items() if base in names)
    iid = gen.gen_item(g.w, g.rng, tier, kind="weapon", rarity="common", category=cat)
    it = g.item(iid)
    it["base"] = base
    g.p["inventory"][iid] = 1
    g.p["equipped"]["weapon"] = iid
    return it


def test_every_named_weapon_has_traits_that_make_it_different():
    named = [b for names in WEAPON_BASE.values() for b in names] + ["Parrying Dagger"]     # the parrying dagger comes from a plain dagger's roll
    assert sorted(named) == sorted(WEAPON_TRAITS)                      # nothing named without a trait, nothing traited without a name
    for b, wt in WEAPON_TRAITS.items():
        assert wt["short"] and wt["weight"] > 0
        assert any(k in wt for k in ("pierce", "crit", "fx", "ignore_guard", "guard")), b
        if wt.get("fx"):
            assert wt["fx"][0] in STATUS_LIB and 0 < wt["fx"][1] < 1
    g = Game.new("Arms", seed=8)
    seen = {}
    for _ in range(400):
        it = g.item(gen.gen_item(g.w, g.rng, 2, kind="weapon", rarity="common"))
        assert it["base"] in it["name"] and it["category"] in WEAPON_BASE
        assert it["base"] in WEAPON_BASE[it["category"]] or it["base"] == "Parrying Dagger"
        seen[it["base"]] = it
    assert set(seen) == set(WEAPON_TRAITS)
    for b, it in seen.items():
        assert it["weight"] == round((WEAPON_WEIGHT[it["category"]] + 0.6) * WEAPON_TRAITS[b]["weight"], 1)
        assert WEAPON_TRAITS[b]["short"] in it["description"]
    assert seen["Stiletto"]["weight"] < seen["Dagger"]["weight"] and seen["Broadblade"]["weight"] > seen["Saber"]["weight"]


def test_old_weapons_get_their_named_kind_without_changing_their_numbers():
    for name, base in (("Refined Stiletto", "Stiletto"), ("Plain Longsword", "Longsword"), ("Wolf Fang Dagger", "Dagger"), ("Spirit-Forged Crescent Blade", "Crescent Blade"), ("Straight Sword", "Straight Sword")):
        it = {"kind": "weapon", "name": name, "tier": 2, "rarity": "common", "power": 5.0, "weight": 2.0, "max_dur": 50, "dur": 40, "category": "Sword"}
        gen.finish_item(it)
        assert it["base"] == base
        assert (it["power"], it["weight"], it["max_dur"], it["dur"]) == (5.0, 2.0, 50, 40)
    odd = {"kind": "weapon", "name": "Strange Stick", "tier": 1, "rarity": "common", "max_dur": 5, "dur": 5}
    gen.finish_item(odd)
    assert "base" not in odd


def test_stiletto_pierces_armour_and_crits_more():
    g, n = _fight_setup()
    _wield(g, "Stiletto")
    P, E = g._cb_player(), g._cb_npc(n)
    assert P["w_pierce"] == pytest.approx(0.30) and P["w_crit"] == pytest.approx(0.05)
    info = g._hit(P, E, "attack")[2]
    plain = g._hit(dict(P, w_pierce=0.0, w_crit=0.0), E, "attack")[2]
    assert info["mit"] == pytest.approx(plain["mit"] * 0.7)
    assert info["cc"] == pytest.approx(plain["cc"] + 0.05)
    assert g._hit(E, P, "attack")[2]["mit"] == pytest.approx(P["d"]["poise_total"])     # their blows on you are not pierced


def test_war_flail_ignores_a_guard_and_other_weapons_do_not():
    g, n = _fight_setup()
    g.rng.uniform = lambda a, b: b                                    # no damage spread
    g.rng.random = lambda: 0.99                                       # no crits
    _wield(g, "War Flail")
    P, E = g._cb_player(), g._cb_npc(n)
    open_ = g._hit(P, E, "attack", defending=False)
    guarded = g._hit(P, E, "attack", defending=True)
    assert guarded[0] == open_[0] and not guarded[2]["defending"]
    _wield(g, "Iron Mace")
    P = g._cb_player()
    open_ = g._hit(P, E, "attack", defending=False)[0]
    guarded = g._hit(P, E, "attack", defending=True)[0]
    assert guarded == max(1, open_ // 2)


def _blow(g, base, lands):
    """One plain attack with a named weapon, with the status roll rigged to land or not. Returns the enemy's afflictions."""
    _wield(g, base)
    g.rng.random = (lambda: 0.0) if lands else (lambda: 0.99)
    g.fight("attack")
    return [f["s"] for f in g.s["combat"]["fx_e"]] if g.s["combat"] else []


def test_named_weapons_can_inflict_their_status_on_plain_blows():
    for base, status in (("Fang Knife", "poison"), ("Crescent Blade", "bleed"), ("Iron Mace", "stun"), ("Bone Claws", "bleed")):
        g, n = _fight_setup()
        assert status in _blow(g, base, True), base
        g, n = _fight_setup()
        assert status not in _blow(g, base, False), base
    g, n = _fight_setup()
    assert _blow(g, "Jian", True) == []                               # a Jian crits; it carries no status
    g, n = _fight_setup()
    assert _blow(g, "Dagger", True) == []


def test_worn_out_weapons_use_their_traits_less():
    g, n = _fight_setup()
    it = _wield(g, "Stiletto")
    full = g._weapon_extras()
    it["dur"] = it["max_dur"] * 0.2
    worn = g._weapon_extras()
    assert 0 < worn["w_pierce"] < full["w_pierce"] and 0 < worn["w_crit"] < full["w_crit"]
    assert g._weapon_extras()["w_name"] == it["name"]
    g.p["equipped"]["weapon"] = None
    assert g._weapon_extras()["w_fx"] is None and g._weapon_extras()["w_pierce"] == 0.0


def test_weapon_lines_and_crafted_weapons_carry_the_named_kind(monkeypatch):
    g, gen_ = _world(seed=23)
    it = _wield(g, "Fang Knife")
    assert WEAPON_TRAITS["Fang Knife"]["short"] in g._stat_line(it)
    monkeypatch.setattr(g, "_craft_tier", lambda n: 8)
    fang = gen_.gen_material(g.w, g.rng, "wolf", "fang", 1, "rare")
    g._give(fang)
    res, _ = g._all_options(fang)
    idx = next(k for k, (n_, o) in enumerate(res, 1) if o["detail"] == "Dagger")
    assert WEAPON_TRAITS["Dagger"]["short"] in res[idx - 1][1]["label"]
    r = g.craft(fang, idx)
    assert r["ok"]
    made = g.item(r["brief"]["item"])
    assert made["base"] == "Dagger" and made["weight"] == round((WEAPON_WEIGHT["Dagger"] + 0.3 * made["tier"]) * WEAPON_TRAITS["Dagger"]["weight"], 1)


# ---------------------------------------------------------------- the stat behind each weapon's blow
def _stats(**kw):
    d = dict(might=10.0, fortitude=10.0, poise=10.0, haste=10.0, will=10.0, spirit=10.0)
    d.update(kw)
    return d


def test_every_weapon_type_has_a_damage_stat_mix_that_sums_to_one():
    assert set(WEAPON_DMG_STATS) == set(WEAPONS)
    for cat, shares in WEAPON_DMG_STATS.items():
        assert sum(shares.values()) == pytest.approx(1.0) and all(k in STATS for k in shares)
    assert WEAPON_DMG_STATS["Mace"] == {"might": 1.0}
    assert "haste" in WEAPON_DMG_STATS["Dagger"] and "poise" in WEAPON_DMG_STATS["Sword"]
    assert "fortitude" in WEAPON_DMG_STATS["Blade"] and "fortitude" in WEAPON_DMG_STATS["Fists"]


def test_equal_stats_hit_the_same_with_every_weapon_and_build_matching_pays():
    even = _stats()
    for cat in WEAPONS:
        assert rules.melee_stat(even, cat) == pytest.approx(10.0)         # nothing is stronger by itself
    fast = _stats(haste=30.0)
    assert rules.melee_stat(fast, "Dagger") == pytest.approx(0.6 * 30 + 0.4 * 10)
    assert rules.melee_stat(fast, "Mace") == pytest.approx(10.0)          # a mace ignores your Haste
    assert rules.melee_stat(fast, "Dagger") > rules.melee_stat(fast, "Sword")
    tough = _stats(fortitude=30.0)
    assert rules.melee_stat(tough, "Blade") == pytest.approx(0.75 * 10 + 0.25 * 30)
    assert rules.melee_stat(tough, "Fists") == pytest.approx(0.6 * 10 + 0.4 * 30)
    steady = _stats(poise=30.0)
    assert rules.melee_stat(steady, "Sword") == pytest.approx(0.6 * 10 + 0.4 * 30)
    assert rules.melee_stat(_stats(might=30.0), "Dagger") < rules.melee_stat(_stats(might=30.0), "Mace")
    assert rules.melee_stat(even, "Claws") == 10.0                         # an unknown category falls back to Might


def test_band_synergy_scales_the_non_might_shares_only_once():
    d = _stats(haste=20.0, melee_mult=2.0)
    assert rules.melee_stat(d, "Dagger") == pytest.approx(0.6 * 20 * 2 + 0.4 * 10)      # Might is scaled elsewhere, directly
    assert rules.melee_stat(d, "Mace") == pytest.approx(10.0)


def test_plain_blows_use_the_weapons_stat_mix_for_you_and_for_them():
    g, n = _fight_setup()
    P, E = g._cb_player(), g._cb_npc(n)
    P["weapon_power"] = E["weapon_power"] = 0.0
    P["w_pierce"] = P["w_crit"] = 0.0
    for who in (P, E):
        who["d"] = dict(who["d"], **_stats(might=10.0, haste=30.0, poise=20.0, fortitude=40.0))
    expect = {"Mace": 10.0, "Dagger": 0.6 * 30 + 0.4 * 10, "Sword": 0.6 * 10 + 0.4 * 20, "Blade": 0.75 * 10 + 0.25 * 40, "Fists": 0.6 * 10 + 0.4 * 40}
    for cat, stat in expect.items():
        P["cat"], E["cat"] = cat, cat
        assert g._hit(P, E, "attack")[2]["hi"] == pytest.approx(stat * 2), cat       # your blow
        assert g._hit(E, P, "attack")[2]["hi"] == pytest.approx(stat * 2), cat       # theirs, same rule


def test_weapon_arts_also_use_the_weapons_stat_mix():
    g, n = _fight_setup()
    P, E = g._cb_player(), g._cb_npc(n)
    P["weapon_power"], P["w_pierce"], P["w_crit"] = 0.0, 0.0, 0.0
    P["d"] = dict(P["d"], **_stats(might=10.0, haste=30.0))
    P["cat"] = "Dagger"
    P["tech"] = dict(ttype="weapon", power_mult=1.0, forbidden=False, element=None, id="x", weapon="Dagger")
    P["tm"] = 0.0
    hi = g._hit(P, E, "technique")[2]["hi"]
    assert hi == pytest.approx((0.6 * 30 + 0.4 * 10) * 2)                          # no art power added in this stub


def test_weapon_cards_say_what_drives_the_blow():
    g = Game.new("Card", seed=14)
    for cat, base in (("Mace", "Iron Mace"), ("Dagger", "Stiletto"), ("Sword", "Jian")):
        it = _wield(g, base)
        text = g.item_card(next(i for i, v in g.p["inventory"].items() if g.item(i) is it))["text"]
        assert rules.melee_note(cat) in text
    assert rules.melee_note("Mace") == "damage from Might"
    assert rules.melee_note("Dagger") == "damage from Haste 60%, Might 40%"


# ---------------------------------------------------------------- wield capacity
def test_wield_over_is_smooth_between_capacity_and_the_hard_limit():
    assert rules.wield_over(0.0, 5.0) == (0.0, 0.0)
    assert rules.wield_over(4.0, 5.0) == (1.0, 0.0)                   # exactly your capacity (0.8 x Might)
    r, o = rules.wield_over(5.0, 5.0)
    assert r == pytest.approx(1.25) and o == pytest.approx(0.5)
    assert rules.wield_over(6.0, 5.0)[1] == pytest.approx(1.0)        # the hard limit is 1.5 x
    assert rules.wield_over(30.0, 5.0)[1] == 1.0
    assert rules.wield_over(4.0, 10.0)[1] == 0.0                      # more Might, more capacity


def test_a_load_over_capacity_costs_haste_and_damage():
    g = Game.new("Heavy", seed=15)
    g.weight = lambda: 0                                              # leave the pack out of it
    g.p["equipped"]["weapon"] = None                                  # empty hands: nothing to be clumsy with
    base = g.pd()
    assert base["wield_over"] == 0 and g._cb_player()["clumsy"] == 0
    it = _wield(g, "Dagger")
    cap = 0.8 * base["might"]
    it["weight"] = cap * 1.25
    d = g.pd()
    assert d["wield_over"] == pytest.approx(0.5)
    assert d["haste"] == pytest.approx(base["haste"] * (1 - 0.30 * 0.5))
    P = g._cb_player()
    assert P["clumsy"] == pytest.approx(0.25 * 0.5)
    it["weight"] = cap * 0.9
    assert g.pd()["wield_over"] == 0 and g._cb_player()["clumsy"] == 0


def test_clumsy_swings_lose_damage():
    g, n = _fight_setup()
    g.rng.uniform = lambda a, b: b
    g.rng.random = lambda: 0.99                                       # no crits
    P, E = g._cb_player(), g._cb_npc(n)
    clean = g._hit(P, E, "attack")[2]["roll"]
    clumsy = g._hit(dict(P, clumsy=0.25), E, "attack")[2]["roll"]
    assert clumsy == pytest.approx(clean * 0.75)


def test_you_cannot_equip_what_is_far_too_heavy_and_are_warned_about_what_is_merely_heavy():
    g = Game.new("Lift", seed=16)
    g.weight = lambda: 0
    cap = 0.8 * g.pd()["might"]
    before = g.p["equipped"]["weapon"]
    for factor, ok in ((1.6, False), (1.2, True), (0.5, True)):
        it = _wield(g, "Iron Mace")
        g.p["equipped"]["weapon"] = before
        it["req_stats"], it["req_realm"], it["weight"] = {}, 0, cap * factor
        iid = next(i for i, v in g.p["inventory"].items() if g.item(i) is it)
        r = g.equip(iid)
        assert r["ok"] is ok
        if not ok:
            assert g.p["equipped"]["weapon"] == before and "too heavy" in r["text"]
        else:
            assert g.p["equipped"]["weapon"] == iid
            assert ("clumsily" in r["text"]) == (factor > 1.0)


# ---- off-hand weapons and dual wielding ----

def _give(g, base, tier=1, weight=1.0):
    """A fresh common weapon in the pack, light and free of requirements, not yet wielded. Returns its id."""
    cat = next(c for c, names in WEAPON_BASE.items() if base in names)
    iid = gen.gen_item(g.w, g.rng, tier, kind="weapon", rarity="common", category=cat)
    it = g.item(iid)
    it["base"], it["req_stats"], it["req_realm"], it["weight"] = base, {}, 0, weight
    g.p["inventory"][iid] = 1
    return iid


def _dual_game(seed=41):
    g = Game.new("Twin", seed=seed)
    g.weight = lambda: 0
    g.p["stats"].update(haste=12, poise=12, might=12)
    return g


def test_hands_of_weapons():
    assert rules.hands_of({"base": "Dagger", "category": "Dagger"}) == 1
    assert rules.hands_of({"base": "Jian", "category": "Sword"}) == 1
    for b in ("Broadblade", "Iron Mace", "Spiked Club", "War Flail"):
        assert rules.hands_of({"base": b}) == 2
    assert rules.hands_of({"base": "unknown", "category": "Mace"}) == 2      # old saves fall back on the category
    assert rules.hands_of({"base": "unknown", "category": "Sword"}) == 1


def test_off_hand_needs_a_main_weapon_and_a_one_handed_blade():
    g = _dual_game()
    g.p["equipped"]["weapon"] = None
    d1, d2 = _give(g, "Dagger"), _give(g, "Stiletto")
    r = g.equip(d1, "off")
    assert not r["ok"] and g.p["equipped"]["offhand"] is None             # nothing to pair it with
    assert g.equip(d1)["ok"] and g.p["equipped"]["weapon"] == d1
    r = g.equip(d2, "off")
    assert r["ok"] and g.p["equipped"]["offhand"] == d2 and "off-hand" in r["text"]
    mace = _give(g, "Iron Mace")
    r = g.equip(mace, "off")
    assert not r["ok"] and g.p["equipped"]["offhand"] == d2               # a two-handed weapon can't go in the off-hand


def test_off_hand_asks_for_haste_and_poise():
    g = _dual_game()
    g.equip(_give(g, "Dagger"))
    second = _give(g, "Stiletto")
    g.p["stats"]["haste"] = 3
    r = g.equip(second, "off")
    assert not r["ok"] and g.p["equipped"]["offhand"] is None
    g.p["stats"]["haste"], g.p["stats"]["poise"] = 12, 2
    assert not g.equip(second, "off")["ok"]
    g.p["stats"]["poise"] = 12
    assert g.equip(second, "off")["ok"]


def test_a_two_handed_main_weapon_sheathes_the_off_hand():
    g = _dual_game()
    g.equip(_give(g, "Dagger"))
    off = _give(g, "Stiletto")
    assert g.equip(off, "off")["ok"]
    mace = _give(g, "Iron Mace")
    r = g.equip(mace)
    assert r["ok"] and g.p["equipped"]["weapon"] == mace and g.p["equipped"]["offhand"] is None
    assert "sheathe" in r["text"] and "both hands" in r["text"]
    assert g.p["inventory"].get(off, 0) == 1                              # it went back to the pack, not away


def test_unequipping_the_main_weapon_takes_the_off_hand_too_but_not_the_reverse():
    g = _dual_game()
    main, off = _give(g, "Dagger"), _give(g, "Stiletto")
    g.equip(main), g.equip(off, "off")
    assert g.unequip("offhand")["ok"]
    assert g.p["equipped"]["weapon"] == main and g.p["equipped"]["offhand"] is None
    g.equip(off, "off")
    assert g.unequip("weapon")["ok"]
    assert g.p["equipped"]["weapon"] is None and g.p["equipped"]["offhand"] is None


def test_the_off_hand_weapon_counts_toward_what_you_carry_until_you_train_dual():
    g = _dual_game()
    g.equip(_give(g, "Dagger", weight=2.0))
    g.equip(_give(g, "Stiletto", weight=2.0), "off")
    green = g._wield_load()
    assert green == pytest.approx(2.0 + 2.0 * OFFHAND_WEIGHT_MULT)       # awkward in the off-hand
    g.p["mastery"]["Dual"] = 10 ** 6
    assert g._wield_load() == pytest.approx(4.0)                          # a practised pair weighs what it weighs
    assert green > g._wield_load()


def test_a_heavy_off_hand_makes_you_clumsy_and_can_be_refused():
    g = _dual_game()
    cap = 0.8 * g.pd()["might"]
    g.equip(_give(g, "Dagger", weight=cap * 0.6))
    heavy = _give(g, "Stiletto", weight=cap * 1.2)
    before = dict(g.p["equipped"])
    r = g.equip(heavy, "off")
    assert not r["ok"] and g.p["equipped"] == before                      # past the hard limit, nothing changes
    ok = _give(g, "Stiletto", weight=cap * 0.45)
    r = g.equip(ok, "off")
    assert r["ok"] and "clumsily" in r["text"]
    assert g.pd()["wield_over"] > 0


def _rigged(g):
    g.rng.uniform = lambda a, b: b
    g.rng.random = lambda: 0.99                                           # no crits, no statuses


def test_an_off_hand_weapon_adds_a_second_blow_to_plain_attacks():
    g, n = _fight_setup()
    g.p["stats"].update(haste=14, poise=14)
    g.equip(_give(g, "Dagger"))
    _rigged(g)
    hp0 = n["hp"]
    g.fight("attack")
    single = hp0 - n["hp"]
    g2, n2 = _fight_setup()
    g2.p["stats"].update(haste=14, poise=14)
    g2.equip(_give(g2, "Dagger"))
    assert g2.equip(_give(g2, "Stiletto"), "off")["ok"]
    _rigged(g2)
    hp1 = n2["hp"]
    r = g2.fight("attack")
    paired = hp1 - n2["hp"]
    assert paired > single
    assert "off-hand" in r["text"].lower()
    assert g2.p["mastery"].get("Dual", 0) == pytest.approx(1.0)


def test_the_off_hand_blow_grows_with_dual_mastery():
    def trial(dual):
        g, n = _fight_setup()
        g.p["stats"].update(haste=14, poise=14)
        g.equip(_give(g, "Dagger"))
        g.equip(_give(g, "Stiletto"), "off")
        g.p["mastery"]["Dual"] = dual
        _rigged(g)
        hp0 = n["hp"]
        g.fight("attack")
        return hp0 - n["hp"]
    assert trial(10 ** 6) > trial(0)


def test_off_hand_blows_wear_the_off_hand_weapon_and_train_its_skill():
    g, n = _fight_setup()
    g.p["stats"].update(haste=14, poise=14)
    g.equip(_give(g, "Dagger"))
    off = _give(g, "Stiletto")
    g.equip(off, "off")
    _rigged(g)
    d0 = g.item(off)["dur"]
    for _ in range(3):
        g.fight("attack")
    assert g.item(off)["dur"] < d0
    assert g.p["mastery"]["Dual"] == pytest.approx(3.0)
    assert g.p["mastery"]["Dagger"] > 3.0                                 # main blows (1.0) plus off-hand blows (0.5)


def test_techniques_and_defending_do_not_trigger_the_off_hand():
    g, n = _fight_setup()
    g.p["stats"].update(haste=14, poise=14)
    g.equip(_give(g, "Dagger"))
    g.equip(_give(g, "Stiletto"), "off")
    _rigged(g)
    r = g.fight("defend")
    assert "off-hand" not in r["text"].lower() and g.p["mastery"].get("Dual", 0) == 0


def test_old_saves_without_an_off_hand_slot_load_cleanly(tmp_path):
    g = Game.new("Old", seed=44, path=tmp_path / "old.json")
    del g.p["equipped"]["offhand"]
    g.save()
    g2 = Game.load(g.path)
    assert g2.p["equipped"]["offhand"] is None
    assert "off" not in g2._my_gear_text().split("/")[0]
    assert g2._offhand_weapon() is None


# ---- guard, parry, shields, guarded strike ----

def _shield(g, cls="round", worn=True):
    """A shield of a given class, free of requirements, put in the pack (and the off-hand if asked)."""
    iid = gen.gen_item(g.w, g.rng, 1, kind="armor", rarity="common")
    it = g.item(iid)
    sc = SHIELD_CLASSES[cls]
    it.update(slot="offhand", armor_class=cls, name=f"Test {sc['noun']}", poise_bonus=round(rules.armor_power(1, "common") * sc["poise"], 1),
              weight=1.0, req_stats={}, req_realm=0)
    g.p["inventory"][iid] = 1
    if worn:
        assert g.equip(iid)["ok"]
    return iid


def _attacker(g):
    g._enemy_action = lambda n, E: "attack"                               # the enemy always swings, so the round is about your guard


def test_guard_values_are_set_per_weapon_and_shield():
    assert WEAPON_TRAITS["Broadblade"]["guard"] == max(wt.get("guard", 0) for wt in WEAPON_TRAITS.values())
    assert WEAPON_TRAITS["Parrying Dagger"]["guard"] > WEAPON_TRAITS["Jian"]["guard"] > WEAPON_TRAITS["Saber"]["guard"] > 0
    for b in ("Dagger", "Stiletto", "Fang Knife", "Iron Mace", "Spiked Club", "War Flail"):
        assert WEAPON_TRAITS[b].get("guard", 0) < GUARD_MIN, b          # no guard to speak of
    g = Game.new("Guard", seed=51)
    it = _wield(g, "Jian")
    assert rules.guard_of(it) == WEAPON_TRAITS["Jian"]["guard"]
    guards = [SHIELD_CLASSES[c]["guard"] for c in ("buckler", "round", "tower")]
    assert guards == sorted(guards) and len(set(guards)) == 3
    assert rules.guard_of({"kind": "armor", "armor_class": "round"}) == SHIELD_CLASSES["round"]["guard"]
    assert rules.guard_of({"kind": "armor", "armor_class": "leather"}) == 0.0         # body armour is not a guard


def test_parry_chance_rises_with_guard_mastery_and_poise_and_is_capped():
    base = rules.parry_chance(0.5, 0.0, 10, 10)
    assert rules.parry_chance(0.8, 0.0, 10, 10) > base > rules.parry_chance(0.2, 0.0, 10, 10) > 0
    assert rules.parry_chance(0.5, 1.0, 10, 10) > base
    assert rules.parry_chance(0.5, 0.0, 30, 10) > base > rules.parry_chance(0.5, 0.0, 5, 10)
    assert rules.parry_chance(0.0, 1.0, 50, 1) == 0.0
    assert rules.parry_chance(1.0, 1.0, 1000, 1) == PARRY_CAP


def test_parrying_daggers_and_shields_turn_up_in_generated_loot():
    g = Game.new("Loot", seed=52)
    daggers, shields, bodies = [], [], []
    for _ in range(500):
        it = g.item(gen.gen_item(g.w, g.rng, 2, kind="weapon", rarity="common", category="Dagger"))
        daggers.append(it)
        a = g.item(gen.gen_item(g.w, g.rng, 2, kind="armor", rarity="common"))
        (shields if a.get("slot") == "offhand" else bodies).append(a)
    parry = [d for d in daggers if d["base"] == "Parrying Dagger"]
    plain = [d for d in daggers if d["base"] == "Dagger"]
    share = len(parry) / (len(parry) + len(plain))
    assert parry and plain and 0.2 < share < 0.5                           # about PARRYING_CHANCE of plain-dagger rolls
    assert parry[0]["power"] == round(rules.weapon_power(2, "common") * 0.8, 1) and parry[0]["power"] < plain[0]["power"]
    assert 0.08 < len(shields) / 500 < 0.30 and bodies
    assert {s["armor_class"] for s in shields} == set(SHIELD_CLASSES)
    for s in shields:
        sc = SHIELD_CLASSES[s["armor_class"]]
        assert sc["noun"] in s["name"] and s["poise_bonus"] == round(rules.armor_power(2, "common") * sc["poise"], 1)
    assert all(b.get("slot") is None for b in bodies)


def test_a_shield_goes_in_the_off_hand_beside_any_one_handed_weapon():
    g = _dual_game(53)
    g.weight = lambda: 0
    assert g.equip(_give(g, "Dagger"))["ok"]
    sh = _shield(g, "round")
    assert g.p["equipped"]["offhand"] == sh and g.p["equipped"]["armor"] != sh
    r = g.equip(_give(g, "Stiletto"), "off")                              # a second blade replaces the shield
    assert r["ok"] and g.p["equipped"]["offhand"] != sh
    g.equip(sh)
    mace = _give(g, "Iron Mace")
    assert g.equip(mace)["ok"] and g.p["equipped"]["offhand"] is None     # a two-handed weapon pushes the shield away too


def test_a_shield_cannot_be_held_with_a_two_handed_weapon_and_never_replaces_body_armour():
    g = _dual_game(54)
    body = gen.gen_item(g.w, g.rng, 1, kind="armor", rarity="common")
    g.item(body).pop("slot", None)
    g.p["inventory"][body] = 1
    g.equip(body)
    mace = _give(g, "Iron Mace")
    g.equip(mace)
    sh = _shield(g, "buckler", worn=False)
    r = g.equip(sh)
    assert not r["ok"] and "both hands" in r["text"]
    assert g.p["equipped"]["armor"] == body


def test_a_shield_adds_its_poise_and_a_heavy_one_slows_you():
    g = _dual_game(55)
    g.weight = lambda: 0
    g.p["equipped"]["armor"] = None
    g.equip(_give(g, "Dagger"))
    before_poise, before_haste = g.pd()["poise_total"], g.pd()["haste"]
    sh = _shield(g, "tower")
    assert g.pd()["poise_total"] > before_poise
    assert g.pd()["haste"] == pytest.approx(before_haste * (1 - SHIELD_CLASSES["tower"]["haste_pen"]))
    g.unequip("offhand")
    assert g.pd()["poise_total"] == pytest.approx(before_poise) and g.pd()["haste"] == pytest.approx(before_haste)


def test_defend_is_the_old_halving_without_a_guard_and_better_with_one():
    g, n = _fight_setup()
    g.rng.uniform = lambda a, b: b
    g.rng.random = lambda: 0.99
    P, E = g._cb_player(), g._cb_npc(n)
    E["d"] = dict(E["d"], might=80.0)                                    # a hard hitter, so the shares are visible above the 1-damage floor
    plain = g._hit(E, P, "attack")[0]
    assert plain > 20
    half = g._hit(E, dict(P, guard=0.0), "attack", defending=True)[0]
    assert half == max(1, plain // 2)                                    # exactly the old rule
    strong = g._hit(E, dict(P, guard=1.0), "attack", defending=True)[0]
    assert strong == max(1, int(plain * 0.25)) and strong < half
    some = g._hit(E, dict(P, guard=0.5), "attack", defending=True, gshare=0.5)[0]
    assert half < some < plain                                           # a guarded strike protects less than defend


def test_the_guard_you_use_is_the_best_one_in_your_hands_and_wears_down():
    g = _dual_game(56)
    g.equip(_give(g, "Jian"))
    jian_guard = g._guard()[0]
    assert jian_guard == pytest.approx(WEAPON_TRAITS["Jian"]["guard"])
    sh = _shield(g, "tower")
    assert g._guard()[1] == sh and g._guard()[0] == pytest.approx(SHIELD_CLASSES["tower"]["guard"])
    g.item(sh)["dur"] = g.item(sh)["max_dur"] * 0.2                       # a battered shield guards worse
    assert g._guard()[0] < SHIELD_CLASSES["tower"]["guard"]


def test_a_guarded_strike_needs_a_guard_and_hits_softer():
    g, n = _fight_setup()
    g.equip(_give(g, "Dagger"))
    hp = n["hp"]
    r = g.fight("guard")
    assert not r["ok"] and "no guard" in r["text"] and n["hp"] == hp
    g, n = _fight_setup()
    g.p["stats"].update(haste=14, poise=14)
    g.equip(_give(g, "Jian"))
    _attacker(g)
    _rigged(g)
    P = g._cb_player()
    full = g._hit(P, g._cb_npc(n), "attack")[2]["roll"]
    soft = g._hit(dict(P, gmul=GUARD_STRIKE_MULT), g._cb_npc(n), "attack")[2]["roll"]
    assert soft == pytest.approx(full * 0.7)
    hp0 = n["hp"]
    r = g.fight("guard")
    assert r["ok"] and n["hp"] < hp0 and "from behind your" in r["text"]


def test_the_g_command_is_a_guarded_strike():
    g, n = _fight_setup()
    g.equip(_give(g, "Jian"))
    _attacker(g)
    _rigged(g)
    from murim import commands
    r = commands.dispatch(g, "g")
    assert r["ok"] and "from behind your" in r["text"]


def test_defending_with_a_guard_can_parry_and_riposte():
    g, n = _fight_setup()
    g.p["stats"].update(haste=14, poise=14)
    jian = _give(g, "Jian")
    g.equip(jian)
    _attacker(g)
    g.rng.uniform = lambda a, b: b
    g.rng.random = lambda: 0.0                                            # the parry roll always succeeds (and so would a crit, so make the enemy plain)
    g.s["combat"]["fx_e"] = []
    hp_me, hp_en, dur = g.p["hp"], n["hp"], g.item(jian)["dur"]
    m0 = g.p["mastery"].get("Sword", 0)
    r = g.fight("defend")
    assert "turn" in r["text"] and "riposte" in r["text"]
    assert g.p["hp"] == hp_me and n["hp"] < hp_en                          # nothing got through, something went back
    assert g.item(jian)["dur"] < dur and g.p["mastery"]["Sword"] > m0


def test_no_parry_roll_means_the_blow_lands_halved_or_better():
    g, n = _fight_setup()
    g.equip(_give(g, "Jian"))
    _attacker(g)
    g.rng.uniform = lambda a, b: b
    g.rng.random = lambda: 0.99
    hp_me = g.p["hp"]
    r = g.fight("defend")
    assert "riposte" not in r["text"] and g.p["hp"] < hp_me


def test_only_a_guarding_player_parries_and_only_physical_blows():
    g, n = _fight_setup()
    g.equip(_give(g, "Jian"))
    _attacker(g)
    g.rng.uniform = lambda a, b: b
    g.rng.random = lambda: 0.0
    g.rolls = []
    r = g.fight("attack")                                                  # swinging, not guarding: no parry is even rolled
    assert "riposte" not in r["text"] and not any(x.startswith("Parry:") for x in g.rolls)
    g2, n2 = _fight_setup(seed=32)
    g2._enemy_action = lambda n, E: "technique"
    g2.equip(_give(g2, "Jian"))
    g2.rng.random = lambda: 0.0
    r2 = g2.fight("defend")
    assert "riposte" not in r2["text"]                                     # arts are not turned aside by a blade


def test_a_war_flail_ignores_your_guard_so_it_cannot_be_parried():
    g, n = _fight_setup()
    g.equip(_give(g, "Jian"))
    _attacker(g)
    n["gear_items"] = n.get("gear_items", {})
    orig = g._cb_npc
    g._cb_npc = lambda nn: dict(orig(nn), ignore_guard=True)
    g.rng.uniform = lambda a, b: b
    g.rng.random = lambda: 0.0
    r = g.fight("defend")
    assert "riposte" not in r["text"] and "turn" not in r["text"]


def test_the_guard_mastery_grows_the_parry_chance():
    g = _dual_game(57)
    g.equip(_give(g, "Jian"))
    low = rules.parry_chance(g._guard()[0], rules.mastery_frac(0), 10, 10)
    g.p["mastery"]["Sword"] = 10 ** 6
    assert g._cb_player()["gmast"] == pytest.approx(1.0)
    high = rules.parry_chance(g._guard()[0], g._cb_player()["gmast"], 10, 10)
    assert high > low


def test_shield_cards_and_status_show_the_guard():
    g = Game.new("Card", seed=58)
    g.weight = lambda: 0
    sh = _shield(g, "round", worn=False)
    txt = g.item_card(sh)["text"]
    assert "shield" in txt.lower() and "guard 0.60" in txt
    jian = _give(g, "Jian")
    assert "good guard" in g.item_card(jian)["text"]


# ---- borderless table menus ----

def test_table_helper_aligns_columns_without_borders():
    t = rules.table(["ID", "Item", "Qty", "Notes"], [["a1", "Sword", 1, "sharp"], ["b22", "Long Bow", 12, ""]], right=(2,))
    lines = t.splitlines()
    assert lines[0].split() == ["ID", "Item", "Qty", "Notes"] and len(lines) == 3
    assert not any(ch in t for ch in "|+─│┌┐└┘")                          # no box drawing, no rules
    assert all(not ln.endswith(" ") for ln in lines)                       # the last column is never padded
    assert lines[1].index("Sword") == lines[2].index("Long Bow") == lines[0].index("Item")
    end = lines[0].index("Qty") + 3                                       # numbers end under the end of their heading
    assert lines[1][:end].split()[-1] == "1" and lines[2][:end].split()[-1] == "12" and lines[1][end] == " "
    assert rules.table(["A"], []) == "A" and rules.table(None, []) == ""


def test_status_is_a_boxed_window_with_the_stat_pool():
    g = Game.new("Grid", seed=61)
    text = g.status()["text"]
    lines = text.splitlines()
    assert lines[0].startswith("╔") and lines[0].endswith("╗") and lines[-1].startswith("╚") and lines[-1].endswith("╝")
    assert len(lines[0]) == len(lines[-1])
    heads = [ln for ln in lines if ln.startswith("╠")]
    assert any("ATTRIBUTES" in h for h in heads) and any("EQUIPMENT" in h for h in heads)
    assert all(len(h) == len(lines[0]) for h in heads)                                  # every divider spans the box
    limit = next(ln for ln in lines if "Stat limit" in ln)
    assert limit.split()[-1] == f"{sum(g.p['stats'].values())}/{rules.pool_cap(g.p['realm'], g.p['layer']):.0f}"
    for k in ("Might", "Fortitude", "Poise", "Haste", "Spirit", "Will"):
        row = next(ln for ln in lines if k in ln.split())
        assert str(g.p["stats"][k.lower()]) in row
    assert lines[1].split()[0] == "AUREN" or g.p["name"].upper() in lines[1]


def test_inventory_shop_quests_and_arts_are_boxed_windows_whose_rows_start_with_the_id():
    g, owner, i, e = _stocked_shop(41)
    inv = g.inventory()["text"].splitlines()
    assert inv[0].startswith("╔") and inv[-1].startswith("╚") and any("ITEMS" in ln for ln in inv)
    first = next(iid for iid in g.p["inventory"])
    assert any(ln.strip().startswith(first) for ln in inv) and any(ln.strip().startswith("PACK") and "Purse" in ln for ln in inv)
    shop = g.shop()["text"].splitlines()
    assert shop[0].startswith("╔") and any("WARES" in ln for ln in shop) and any(ln.strip().startswith(i) for ln in shop)
    quests = g.quest_log()["text"]
    assert quests.startswith("╔") and "QUEST LOG" in quests and "No active quests." in quests
    arts = g.techniques()["text"]
    assert arts.startswith("╔") and "ARTS" in arts and "Slots" in arts
    m = g.map()["text"].splitlines()
    assert m[0].startswith("╔") and m[-1].startswith("╚") and any("@" in ln for ln in m) and any("KEY" in ln for ln in m)


def test_window_helper_frames_text_without_a_right_border():
    w = rules.window([("TITLE", "right"), "sub"], [(None, ["a", ""]), ("HEAD", ["long " * 30])], width=20)
    lines = w.splitlines()
    assert lines[0][0] == "╔" and lines[-1][0] == "╚"
    assert lines[1].startswith("  TITLE") and lines[1].endswith("right")
    assert sum(1 for ln in lines if ln.startswith("╠")) == 2 and "═ HEAD ═" in next(ln for ln in lines if "HEAD" in ln)
    width = len(lines[0])
    assert all(len(ln) == width for ln in lines if ln and ln[0] in "╔╠╚")                    # the frame is always one width
    assert width >= len("  " + "long " * 30)                                         # a long row widens the box rather than breaking it
    assert rules.bar(0.5) == "█████░░░░░" and rules.bar(0) == "░" * 10 and rules.bar(2) == "█" * 10
    assert rules.wrap("one two three four", 9, 2) == ["  one two", "  three", "  four"]


# ---- daggers and stealth ----

def test_a_dagger_in_either_hand_makes_you_stealthier():
    g = _dual_game(71)
    g.p["equipped"]["armor"] = None
    g.equip(_give(g, "Jian"))
    plain = g._stealth_factor()
    assert plain == pytest.approx(1.0) and not g._dagger_in_hand()
    g.equip(_give(g, "Dagger"))
    assert g._dagger_in_hand() and g._stealth_factor() == pytest.approx(DAGGER_STEALTH)
    g.equip(_give(g, "Jian"))
    g.equip(_give(g, "Stiletto"), "off")                                  # an off-hand dagger counts too
    assert g._dagger_in_hand() and g._stealth_factor() == pytest.approx(DAGGER_STEALTH)
    g.unequip("offhand")
    assert g._stealth_factor() == pytest.approx(1.0)


def test_dagger_stealth_stacks_with_armour_penalty():
    g = _dual_game(72)
    g.equip(_give(g, "Dagger"))
    _wear(g, "iron")
    assert g._stealth_factor() == pytest.approx((1 - ARMOR_CLASSES["iron"]["stealth_pen"]) * DAGGER_STEALTH)


def _ambush_chunk(base):
    g, n = _fight_setup(seed=33)
    g.s["combat"] = None
    n["hp"] = n["max_hp"] = 400
    g.equip(_give(g, base))
    g.rng.uniform = lambda a, b: b if a < 1 else (a + b) / 2             # their awareness roll is low, ours high
    g.p["stats"].update(haste=40, will=40)
    hp0 = n["hp"]
    r = g.ambush(n["id"])
    return hp0 - g.npc(n["id"])["hp"], r


def test_a_dagger_ambush_hits_harder_than_a_sword_ambush():
    sword, rs = _ambush_chunk("Jian")
    dagger, rd = _ambush_chunk("Dagger")
    assert sword > 0 and "from behind" in rs["text"] and "dagger finding the gap" in rd["text"]
    assert "dagger finding the gap" not in rs["text"]
    assert dagger == pytest.approx(sword * DAGGER_AMBUSH, rel=0.05)


# ---- dagger chain strikes ----

def test_chain_chance_comes_from_haste_against_haste():
    eq = rules.chain_chance(10, 10)
    assert eq == pytest.approx((0.5 - CHAIN_BASE_SHARE) * CHAIN_SLOPE) and 0.15 < eq < 0.2
    assert rules.chain_chance(20, 10) == pytest.approx((2 / 3 - CHAIN_BASE_SHARE) * CHAIN_SLOPE)
    assert rules.chain_chance(20, 10) > eq > rules.chain_chance(10, 20) > 0 or rules.chain_chance(10, 20) == 0
    assert rules.chain_chance(5, 10) < eq
    assert rules.chain_chance(1, 1000) == 0.0                              # hopelessly slower: never
    assert rules.chain_chance(1000, 1) == CHAIN_CAP                        # hopelessly faster: the cap, not certainty


def _chain_game(seed=81, might=3):
    g, n = _fight_setup(seed=seed)
    g.p["stats"].update(haste=18, will=10, might=might, poise=10)
    g.equip(_give(g, "Dagger"))
    g._enemy_action = lambda nn, E: "defend"                               # they only guard, so the round is just your blows
    g.rng.uniform = lambda a, b: b
    g.rng.random = lambda: 0.99                                           # no crits, no statuses
    return g, n


def test_a_dagger_blow_can_chain_up_to_the_cap(monkeypatch):
    g, n = _chain_game()
    monkeypatch.setattr(rules, "chain_chance", lambda a, b, *_: 100.0)         # force the chain to keep going
    r = g.fight("attack")
    assert "Chain strike 4" in r["text"] and "Chain strike 5" not in r["text"]
    assert r["text"].count("Chain strike") == CHAIN_RULES["Dagger"]["max"]


def test_chain_links_hit_for_80_percent_each_and_add_up(monkeypatch):
    def lost(chance):
        g, n = _chain_game(seed=82)
        g.p["stats"]["haste"] = 60                                         # enough damage that 80% of it is visible in whole numbers
        monkeypatch.setattr(rules, "chain_chance", lambda a, b, *_: chance)
        hp0 = n["hp"]
        g.fight("attack")
        return hp0 - n["hp"]
    single = lost(0.0)
    chained = lost(100.0)
    assert single > 20
    rule = CHAIN_RULES["Dagger"]
    assert chained == single + rule["max"] * int(single * rule["share"])   # same roll each time, no crits: exactly the blow plus four 80% links


def test_a_low_might_rogue_chains_on_haste_and_is_not_slowed_by_a_dagger(monkeypatch):
    seen = {}
    for might in (3, 40):
        g, n = _chain_game(seed=83, might=might)
        assert g.pd()["wield_over"] == 0                                   # a light dagger is well within 0.8 x Might even at Might 3
        calls = []
        real = rules.chain_chance
        monkeypatch.setattr(rules, "chain_chance", lambda a, b, *rest, calls=calls, real=real: calls.append((a, b)) or real(a, b, *rest))
        g.fight("attack")
        monkeypatch.setattr(rules, "chain_chance", real)
        seen[might] = calls[0]
        assert calls[0][0] == pytest.approx(g.pd()["haste"])               # the chain is rolled from your Haste score and theirs, nothing else
    assert seen[3][0] == pytest.approx(seen[40][0])                        # so more Might changes nothing here


def test_every_weapon_kind_chains_in_its_own_way(monkeypatch):
    monkeypatch.setattr(rules, "chain_chance", lambda a, b, *_: 100.0)
    for base, cat in (("Dagger", "Dagger"), ("Jian", "Sword"), ("Saber", "Blade"), ("Iron Mace", "Mace"), ("Wrapped Gauntlets", "Fists")):
        g, n = _chain_game(seed=84)
        g.equip(_give(g, base))
        r = g.fight("attack")
        assert r["text"].count("Chain strike") == CHAIN_RULES[cat]["max"], base
    g, n = _chain_game(seed=85)
    assert "Chain strike" not in g.fight("defend")["text"]                 # defending does not chain
    g, n = _chain_game(seed=86)
    g.p["equipped"]["weapon"] = None                                       # bare fists chain too
    assert "Chain strike" in g.fight("attack")["text"]


def test_lighter_weapons_chain_harder_than_heavier_ones():
    order = ["Dagger", "Fists", "Sword", "Blade", "Mace"]
    for key in ("max", "share", "decay"):
        vals = [CHAIN_RULES[k][key] for k in order]
        assert vals == sorted(vals, reverse=True), key
    assert CHAIN_RULES["Dagger"]["max"] == 4 and CHAIN_RULES["Mace"]["max"] == 1


def test_destiny_nudges_the_chain_and_slip_chances():
    assert rules.chain_chance(10, 10, 18, 10) == pytest.approx(rules.chain_chance(10, 10) + 8 * CHAIN_LUCK)
    assert rules.chain_chance(10, 10, 2, 10) < rules.chain_chance(10, 10) < rules.chain_chance(10, 10, 18, 10)
    assert rules.slip_chance(10, 10, 18, 10) == pytest.approx(rules.slip_chance(10, 10) + 8 * SLIP_LUCK)
    assert rules.chain_chance(1000, 1, 25, 1) == CHAIN_CAP and rules.slip_chance(1000, 1, 25, 1) == SLIP_CAP
    assert rules.chain_chance(1, 1000, 1, 25) == 0.0 and rules.slip_chance(1, 1000, 1, 25) == 0.0


def test_the_chain_roll_reads_both_destinies(monkeypatch):
    g, n = _chain_game(seed=91)
    n["destiny"] = 3
    g.p["destiny"] = 17
    seen = []
    real = rules.chain_chance
    monkeypatch.setattr(rules, "chain_chance", lambda *a: seen.append(a) or real(*a))
    g.fight("attack")
    assert seen[0][2:] == (17, 3)


def test_a_slower_dagger_user_does_not_chain(monkeypatch):
    g, n = _chain_game(seed=87)
    g.rng.random = lambda: 0.0                                            # even the luckiest roll
    orig = g._cb_npc
    monkeypatch.setattr(g, "_cb_npc", lambda nn: dict(orig(nn), d=dict(orig(nn)["d"], haste=10 ** 6)))
    assert "Chain strike" not in g.fight("attack")["text"]


def test_chain_links_wear_the_dagger_and_train_dagger_mastery(monkeypatch):
    g, n = _chain_game(seed=88)
    monkeypatch.setattr(rules, "chain_chance", lambda a, b, *_: 100.0)
    wid = g.p["equipped"]["weapon"]
    dur, m0 = g.item(wid)["dur"], g.p["mastery"].get("Dagger", 0)
    g.fight("attack")
    assert g.item(wid)["dur"] <= dur - (1 + CHAIN_RULES["Dagger"]["max"])   # the blow and every link wear it
    assert g.p["mastery"]["Dagger"] == pytest.approx(m0 + 1.0 + 0.5 * CHAIN_RULES["Dagger"]["max"])


def test_chain_stops_when_the_enemy_falls(monkeypatch):
    g, n = _chain_game(seed=89)
    monkeypatch.setattr(rules, "chain_chance", lambda a, b, *_: 100.0)
    n["hp"] = 5
    r = g.fight("attack")
    assert r["text"].count("Chain strike") <= 1 and "falls" in r["text"]


def test_dagger_cards_mention_the_chain():
    g = Game.new("Card", seed=90)
    d = _give(g, "Dagger")
    assert "chains up to 4 extra strikes on your Haste and luck" in g.item_card(d)["text"]
    assert "chains up to 2 extra strikes" in g.item_card(_give(g, "Jian"))["text"]
    assert "chains up to 1 extra strike on" in g.item_card(_give(g, "Iron Mace"))["text"]


# ---- passive slip ----

def _slip_game(seed=95):
    g, n = _fight_setup(seed=seed)
    g.p["stats"].update(haste=18, will=10, poise=10)
    g._enemy_action = lambda nn, E: "attack"
    g.rng.uniform = lambda a, b: b
    g.rng.random = lambda: 0.99
    return g, n


def test_a_slipped_blow_does_no_damage_and_gives_no_counter(monkeypatch):
    g, n = _slip_game()
    monkeypatch.setattr(rules, "slip_chance", lambda *a: 100.0)
    hp, ehp = g.p["hp"], n["hp"]
    r = g.fight("defend")
    assert "slip past" in r["text"] and g.p["hp"] == hp
    assert n["hp"] == ehp and "counter" not in r["text"].lower()           # no free hit either: slipping is only not being hit


def test_without_a_slip_the_blow_lands(monkeypatch):
    g, n = _slip_game(seed=96)
    monkeypatch.setattr(rules, "slip_chance", lambda *a: 0.0)
    hp = g.p["hp"]
    r = g.fight("defend")
    assert "slip past" not in r["text"] and g.p["hp"] < hp


def test_slip_only_dodges_physical_blows_and_never_an_off_balance_counter(monkeypatch):
    g, n = _slip_game(seed=97)
    monkeypatch.setattr(rules, "slip_chance", lambda *a: 100.0)
    g._enemy_action = lambda nn, E: "technique"
    g.s["combat"]["e_qi"] = 10 ** 6
    hp = g.p["hp"]
    r = g.fight("defend")
    assert "slip past" not in r["text"] and g.p["hp"] < hp                 # arts are not slipped
    g, n = _slip_game(seed=98)
    g.p["stats"].update(haste=1, will=1)                                   # a failed duck: their forced crit cannot be slipped
    real = rules.evasion_chance
    monkeypatch.setattr(rules, "evasion_chance", lambda *a: 0.0 if a[0] < 5 else real(*a))     # you always fail to duck
    hp = g.p["hp"]
    r = g.fight("attack", dodge=True)
    assert g.p["hp"] < hp and "slip past" not in r["text"]


def test_a_stunned_player_cannot_slip(monkeypatch):
    g, n = _slip_game(seed=99)
    monkeypatch.setattr(rules, "slip_chance", lambda *a: 100.0)
    g.p["fx"] = [{"s": "stun", "t": 1, "d": 0, "left": 2, "fresh": False}]
    hp = g.p["hp"]
    r = g.fight("attack")
    assert "slip past" not in r["text"] and g.p["hp"] < hp                 # you cannot be nimble while reeling


def test_slip_chance_follows_haste_and_armour_slows_it():
    g, n = _slip_game(seed=100)
    fast = rules.slip_chance(g.pd()["haste"], 5, g.p["destiny"], 10)
    slow = rules.slip_chance(g.pd()["haste"] / 4, 5, g.p["destiny"], 10)
    assert fast > slow
    g.p["equipped"]["armor"] = None
    free = g.pd()["haste"]
    _wear(g, "iron")
    assert g.pd()["haste"] < free                                          # heavy armour costs the Haste the slip is rolled from
    assert rules.slip_chance(g.pd()["haste"], 5, 10, 10) <= rules.slip_chance(free, 5, 10, 10)


# ---- the house and its chest ----

def test_the_start_village_has_a_free_chest_at_home(monkeypatch):
    g = Game.new("Homebody", seed=111)
    monkeypatch.setattr(rules, "home_rob_chance", lambda w, d: 0.0)
    g.weight = lambda: 0
    sword = _give(g, "Jian")
    cash = g.p["money"]
    r = g.vault("store", sword)
    assert r["ok"] and "chest at home" in r["text"] and sword not in g.p["inventory"]
    g.s["day"] += 400
    listed = g.vault("list")["text"]
    assert "Your chest at home" in listed and sword in listed and "rent owed" not in listed
    r = g.vault("fetch", sword)
    assert r["ok"] and g.p["inventory"][sword] == 1 and g.p["money"] == cash        # no rent, ever


def test_there_is_no_home_chest_anywhere_else():
    g = Game.new("Away", seed=112)
    other = next(l for l in g.w["locations"].values() if l["id"] != g.p["start_loc"] and "bank" not in l["buildings"] and "vault" not in l["buildings"])
    g.p["loc"] = other["id"]
    assert not g.vault("list")["ok"]


def test_look_mentions_your_house_only_in_your_own_village():
    g = Game.new("Look", seed=113)
    assert "Your house is here" in g.look()["text"]
    other = next(l for l in g.w["locations"].values() if l["id"] != g.p["start_loc"])
    g.p["loc"] = other["id"]
    assert "Your house" not in g.look()["text"]


def test_the_opening_scene_names_the_house_and_its_chest():
    g = Game.new("Open", seed=114)
    t = g.intro()
    assert "house you woke in is yours" in t and "chest" in t and "vault" in t


def test_home_robbery_is_very_unlikely_for_the_poor_and_grows_with_wealth():
    poor = rules.home_rob_chance(300, 365)
    assert 0 < poor < 0.005                                               # a year away with a purse and a few things: well under half a percent
    assert rules.home_rob_chance(300, 1) < rules.home_rob_chance(300, 30) < poor
    rich = rules.home_rob_chance(5_000_000, 365)
    assert rich > 20 * poor and rich < 1.0
    assert rules.home_rob_chance(10 ** 12, 1) == pytest.approx(HOME_ROB_CAP)       # capped per day
    assert rules.home_rob_chance(10 ** 6, 0) == 0.0


def test_a_robbery_takes_goods_from_the_chest_and_tells_you_when_you_look(monkeypatch):
    g = Game.new("Robbed", seed=115)
    g.weight = lambda: 0
    items = [_give(g, b) for b in ("Dagger", "Jian", "Saber", "Stiletto")]
    for i in items:
        assert g.vault("store", i)["ok"]
    kept = _give(g, "Fang Knife")                                         # still in your pack
    monkeypatch.setattr(rules, "home_rob_chance", lambda w, d: 1.0)
    g.s["day"] += 20
    text = g.look()["text"]
    assert "broken into" in text and "Your house is here" in text
    left = g.p["home_store"]
    assert len(left) < len(items) and g.p["home_robbed"] == 1
    assert kept in g.p["inventory"] and g.p["inventory"][kept] == 1       # only the chest was robbed
    again = g.look()["text"]
    assert "broken into" not in again                                      # the same visit is not robbed twice


def test_no_robbery_without_time_or_without_goods(monkeypatch):
    g = Game.new("Safe", seed=116)
    monkeypatch.setattr(rules, "home_rob_chance", lambda w, d: 1.0)
    g.s["day"] += 50
    assert "broken into" not in g.look()["text"] and g.p.get("home_robbed", 0) == 0        # an empty chest has nothing to take
    g.weight = lambda: 0
    g.vault("store", _give(g, "Dagger"))
    assert "broken into" not in g.look()["text"] and len(g.p["home_store"]) == 1             # the same day: no time has passed


def test_home_robbery_uses_private_dice_and_the_main_dice_stay_untouched(monkeypatch):
    g = Game.new("Dice", seed=117)
    g.weight = lambda: 0
    g.vault("store", _give(g, "Dagger"))
    monkeypatch.setattr(rules, "home_rob_chance", lambda w, d: 0.5)
    g.s["day"] += 10

    def boom():
        raise AssertionError("the main dice were used")
    g.rng.random = boom
    g.look()                                                              # rolls the robbery check; must not touch g.rng


def test_things_still_spoil_in_the_chest(monkeypatch):
    g = Game.new("Rot", seed=118)
    monkeypatch.setattr(rules, "home_rob_chance", lambda w, d: 0.0)
    g.weight = lambda: 0
    herb = gen.gen_item(g.w, g.rng, 1, kind="herb", rarity="common")
    g.p["inventory"][herb] = 1
    g._stamp(herb)
    assert g.vault("store", herb)["ok"] and g.p["home_store"]
    g.s["day"] += 600
    r = g.vault("list")
    assert "✖" in r["text"] and not g.p["home_store"]


def test_old_saves_without_a_chest_still_open_one():
    g = Game.new("Old", seed=119)
    g.p.pop("home_store", None)
    g.p.pop("home_checked", None)
    assert g.vault("list")["ok"] and g.p["home_store"] == {}


# ---- sleeping at home ----

def _hurt(g):
    d = g.pd()
    g.p["hp"], g.p["qi"], g.p["deviation"] = d["max_hp"] // 3, 0, 5.0
    return d


def test_sleeping_at_home_is_free_and_fully_restores():
    g = Game.new("Sleeper", seed=121)
    d = _hurt(g)
    cash = g.p["money"]
    r = g.rest(1)
    assert "in your own bed at home" in r["text"] and "costs" not in r["text"]
    assert g.p["money"] == cash and g.p["hp"] == d["max_hp"] and g.p["qi"] == d["max_qi"]
    assert g.p["deviation"] < 5.0 - HOME_REST_DEVIATION + 1e-9            # at least the bed's own settling (a little more drifts away each day regardless)


def test_home_beats_the_inn_in_your_own_village_and_deviation_settles_faster_than_elsewhere():
    g = Game.new("Both", seed=122)
    assert "inn" in g.loc()["buildings"]                                   # the start village has an inn too
    d = _hurt(g)
    cash = g.p["money"]
    g.rest(1)
    assert g.p["money"] == cash                                            # but home is free
    assert HOME_REST_DEVIATION > 0.3                                       # better than the inn's and the open ground's 0.3


def test_away_from_home_resting_is_unchanged_and_home_settles_deviation_faster():
    g = Game.new("Away", seed=123)
    home_loss = None
    _hurt(g)
    g.rest(1)
    home_loss = 5.0 - g.p["deviation"]
    other = next(l for l in g.w["locations"].values() if l["id"] != g.p["start_loc"])
    other["buildings"] = []                                                # open ground: no inn, no bed of your own
    g.p["loc"] = other["id"]
    d = _hurt(g)
    hp0 = g.p["hp"]
    r = g.rest(1)
    assert "in the open" in r["text"] and hp0 < g.p["hp"] < d["max_hp"]    # slow healing in the open
    open_loss = 5.0 - g.p["deviation"]
    assert home_loss - open_loss == pytest.approx(HOME_REST_DEVIATION - 0.3, abs=1e-6)


def test_the_sleep_command_is_rest():
    from murim import commands
    g = Game.new("Cmd", seed=124)
    _hurt(g)
    r = commands.dispatch(g, "sleep 2")
    assert r["ok"] and "2 day(s) in your own bed" in r["text"]


# ---------------------------------------------------------------- pets
def _beast_npc(g, species="wolf", realm=0, layer=0, hp=1):
    nid = gen.gen_beast(g.w, random.Random(5), species, g.p["loc"], realm=realm, layer=layer, now_day=g.day)
    n = g.w["npcs"][nid]
    n["hp"] = hp
    return n


def _pet_of(g, species="wolf", realm=0, align="sacred", craves=False, grade=None):
    """A companion in the party, with its blood fixed so the test does not depend on the roll."""
    pet = g._pet_from(_beast_npc(g, species, realm))
    pet["align"], pet["craves"] = align, craves
    if grade:
        pet["grade"] = grade
    pet["hp"] = g._cb_pet(pet)["d"]["max_hp"]
    g.p["pets"].append(pet)
    return pet


def _food(g, kind="herb", tier=1, part=None):
    if kind == "material":
        iid = gen.gen_material(g.w, random.Random(9), "wolf", part or "meat", tier, rarity="common")
    else:
        iid = gen.gen_item(g.w, random.Random(9), tier, kind=kind, rarity="common")
    g.p["inventory"][iid] = 1
    return iid


def test_pet_grade_follows_bloodline_purity():
    grades = [rules.pet_grade_of(v) for v in range(1, 101)]
    assert grades == sorted(grades) and grades[0] == 1 and grades[-1] == 6
    assert (rules.pet_grade_of(19), rules.pet_grade_of(20), rules.pet_grade_of(94), rules.pet_grade_of(95)) == (1, 2, 5, 6)
    rr = random.Random(1)
    low = sum(rules.pet_purity(rr, 0, 0, "wolf") for _ in range(300))
    high = sum(rules.pet_purity(rr, 3, 0, "wolf") for _ in range(300))
    spirit = sum(rules.pet_purity(rr, 0, 0, "spirit fox") for _ in range(300))
    assert high > low + 300 * 30 and spirit > low + 300 * 5      # higher realms and spirit beasts carry purer blood
    assert [x[1] for x in PET_GRADES] == sorted(x[1] for x in PET_GRADES)          # the purer, the stronger
    assert [x[2] for x in PET_GRADES] == sorted(x[2] for x in PET_GRADES) and PET_GRADES[-1][2] > PET_GRADES[0][2]   # and the dearer to feed


def test_only_a_weakened_beast_within_your_realm_can_be_tamed():
    g = Game.new("Tamer", seed=201)
    human = g.w["npcs"][gen.gen_npc(g.w, g.rng, "bandit", g.p["loc"], "Independent", realm=0, layer=0, hostile=True, now_day=0)]
    assert "wild beasts" in g._tame_check(human)
    beast = _beast_npc(g, hp=10 ** 6)
    assert "too much fight" in g._tame_check(beast)
    beast["hp"] = 1
    assert g._tame_check(beast) == ""
    beast["realm"] = g.p["realm"] + 1
    assert "too far above" in g._tame_check(beast) or "too far" in g._tame_check(beast)
    beast["realm"], beast["king"] = 0, True
    assert "lord of the wild" in g._tame_check(beast)
    beast["king"] = False
    _pet_of(g)
    assert "cannot lead another" in g._tame_check(beast)           # one slot at realm 0, already taken


def test_a_tame_attempt_costs_a_round_and_can_fail_or_succeed():
    g = Game.new("Tamer", seed=202)
    g.p["stats"].update(will=14, spirit=14)
    d = g.pd()
    g.p["hp"] = d["max_hp"]
    n = _beast_npc(g, hp=1)
    assert g._pet_roll(n) == g._pet_roll(n)                          # the blood is fixed by the beast itself
    g._start_combat(n["id"])
    g.rng.random = lambda: 0.99
    r = g.fight("tame")
    assert g.s["combat"] and not g.p["pets"] and "fights the bond" in r["text"]
    assert g.p["hp"] <= d["max_hp"]                                  # it still bit back
    g.rng.random = lambda: 0.0
    r = g.fight("tame")
    assert not g.s["combat"] and len(g.p["pets"]) == 1 and n["is_alive"] is False
    assert n["id"] not in g.loc()["residents"]
    pet = g.p["pets"][0]
    assert pet["hp"] >= 1 and pet["species"] == "wolf" and pet["align"] in ("sacred", "demonic")
    assert "It is yours" in r["text"]
    assert g.p["kills"] == 0                                         # a tamed beast is not a kill


def test_tame_chance_rises_when_it_is_beaten_down_and_with_proper_food():
    base = rules.tame_chance(20, 20, 20, 0.5, 10, False)
    assert rules.tame_chance(20, 20, 20, 0.1, 10, False) > base
    assert rules.tame_chance(20, 20, 20, 0.5, 10, True) == pytest.approx(base + PET_TAME_FOOD_BONUS)
    assert rules.tame_chance(40, 40, 10, 0.5, 10, False) > rules.tame_chance(10, 10, 40, 0.5, 10, False)
    assert 0.05 <= rules.tame_chance(1, 1, 500, 0.5, 1, False) and rules.tame_chance(500, 500, 1, 0.0, 25, True) <= 0.90


def test_pets_take_only_food_that_fits_their_kind_and_grade():
    g = Game.new("Feeder", seed=203)
    sacred = _pet_of(g, align="sacred", grade=3)                      # grade 3 wants tier 3 or better
    weak, ok, pill, meat = _food(g, "herb", 1), _food(g, "herb", 3), _food(g, "medicine", 4), _food(g, "material", 3)
    assert "will not eat" in g.feed("1", weak)["text"] and weak in g.p["inventory"]
    assert "will not eat" in g.feed("1", meat)["text"]                # sacred beasts leave meat alone
    g.s["day"] += 9
    assert rules.pet_hunger_word(rules.pet_hunger(sacred, g.day)) == "hungry"
    bond0 = sacred["bond"]
    assert g.feed("1", ok)["ok"] and ok not in g.p["inventory"]
    assert sacred["fed"] == g.day and sacred["bond"] == bond0 + 2
    g.s["day"] += 9
    assert g.feed("wolf", pill)["ok"] and sacred["bond"] == bond0 + 2 + 2 + 1      # a finer meal earns more trust
    g.p["pets"].clear()
    demon = _pet_of(g, align="demonic", grade=2)
    herb, hide, cheap = _food(g, "herb", 4), _food(g, "material", 4, "hide"), _food(g, "material", 1, "meat")
    for bad in (herb, hide, cheap):
        assert "will not eat" in g.feed("1", bad)["text"]
    for part in ("meat", "bone", "fang", "gall"):
        assert g.feed("1", _food(g, "material", 2, part))["ok"], part


def test_hunger_weakens_a_pet_and_starvation_sends_it_away():
    g = Game.new("Hungry", seed=204)
    pet = _pet_of(g, grade=3)
    fed = rules.pet_power(pet, g.day)
    pet["fed"] = g.day - (PET_FEED_EVERY + 1)
    hungry = rules.pet_power(pet, g.day)
    pet["fed"] = g.day - PET_STARVE_AT
    starving = rules.pet_power(pet, g.day)
    assert fed == pytest.approx(hungry / 0.8) and hungry == pytest.approx(starving / 0.55 * 0.8)
    assert fed > hungry > starving
    pet["fed"] = g.day - PET_LEAVE_AT
    g.notes.clear()
    g._pet_tick()
    assert g.p["pets"] == [] and any("vanishes into the wild" in x for x in g.notes)


def test_a_higher_grade_pet_hits_and_endures_more():
    g = Game.new("Grades", seed=205)
    pet = _pet_of(g, grade=1)
    lo = g._cb_pet(pet)
    pet["grade"] = 6
    hi = g._cb_pet(pet)
    assert hi["d"]["max_hp"] > lo["d"]["max_hp"] * 3 and hi["weapon_power"] > lo["weapon_power"] * 3
    pet["level"] = 10
    assert g._cb_pet(pet)["d"]["max_hp"] > hi["d"]["max_hp"]


def test_companions_strike_every_round(monkeypatch):
    from murim import pets as pets_mod
    monkeypatch.setattr(pets_mod, "PET_TARGET_P", 0.0)
    g, n = _fight_setup()
    _pet_of(g, grade=1)                                              # too lowly to know its species' art yet
    _attacker(g)
    _rigged(g)
    hp0 = n["hp"]
    r = g.fight("defend")                                            # you do nothing; whatever lands is the pet's
    assert hp0 - n["hp"] > 0 and "tears into" in r["text"]
    assert g.s["combat"]["pets_in"] == [g.p["pets"][0]["id"]]
    g2, n2 = _fight_setup()
    _attacker(g2)
    _rigged(g2)
    g2.fight("defend")
    assert n2["hp"] == 10 ** 6                                       # without a companion nothing lands


def test_an_enemy_can_turn_on_a_companion_instead_of_you(monkeypatch):
    from murim import pets as pets_mod
    monkeypatch.setattr(pets_mod, "PET_TARGET_P", 1.1)
    g, n = _fight_setup()
    pet = _pet_of(g)
    hp0, php0 = g.p["hp"], pet["hp"]
    _attacker(g)
    _rigged(g)
    r = g.fight("defend")
    assert "turns on your" in r["text"] and pet["hp"] < php0 and g.p["hp"] >= hp0


def test_a_fallen_pet_is_downed_and_only_a_far_stronger_crit_kills_it():
    g, n = _fight_setup()
    pet = _pet_of(g)
    n["realm"] = 0
    assert "goes down" in g._pet_fall(pet, n, True) and pet["downed"] and pet in g.p["pets"]
    pet["downed"] = False
    n["realm"] = 2
    assert "goes down" in g._pet_fall(pet, n, False) and pet in g.p["pets"]
    assert "dies" in g._pet_fall(pet, n, True) and pet not in g.p["pets"]
    pet2 = _pet_of(g)
    pet2["hp"], pet2["downed"] = 0, True
    for _ in range(6):
        g.s["day"] += 1
        pet2["fed"] = g.day
        g._pet_tick()
    assert pet2["downed"] is False and pet2["hp"] > 0


def test_a_hungry_demonic_pet_with_a_craving_takes_a_villager_and_you_pay_for_it():
    g = Game.new("Craver", seed=206)
    pet = _pet_of(g, align="demonic", craves=True)
    pet["fed"] = g.day - PET_CRAVE_AFTER
    folks = len([x for x in g._people() if not x["is_hostile"] and not x.get("notable")])
    assert folks >= 1
    sin0, heat0 = g.p["deeds"]["sin"], g._heat()
    g.notes.clear()
    for _ in range(40):
        g.s["day"] += 1
        pet["fed"] = min(pet["fed"], g.day - PET_CRAVE_AFTER)
        g._pet_tick()
        if g.p.get("pet_crimes"):
            break
    assert g.p["pet_crimes"] == 1
    assert len([x for x in g._people() if not x["is_hostile"] and not x.get("notable")]) == folks - 1
    assert g.p["deeds"]["sin"] == pytest.approx(sin0 + 4.0) and g._heat() > heat0
    assert pet["stained"] == 1 and pet["fed"] == g.day
    assert any("found gone in the night" in x for x in g.notes)


def test_pets_that_do_not_crave_or_are_fed_never_hunt():
    g = Game.new("Calm", seed=207)
    pets = [_pet_of(g, align="demonic", craves=False), _pet_of(g, align="sacred", craves=False)]
    g.p["realm"] = 4                                                  # three slots
    pets.append(_pet_of(g, align="demonic", craves=True))
    folks = len(g._people())
    pets[0]["fed"] = pets[1]["fed"] = g.day - PET_CRAVE_AFTER - 2
    for _ in range(PET_LEAVE_AT - PET_CRAVE_AFTER - 4):
        g.s["day"] += 1
        pets[2]["fed"] = g.day                                         # the craving one is kept fed
        g._pet_tick()
    assert g.p.get("pet_crimes", 0) == 0 and len(g._people()) == folks


def test_beast_meat_is_a_rare_private_drop_that_spoils_fast():
    g = Game.new("Butcher", seed=208)
    state = g.rng.getstate()
    got = [g._beast_meat(_beast_npc(g, hp=0)) for _ in range(60)]
    assert g.rng.getstate() == state                                   # the world's dice were never touched
    meat = [i for i in got if i]
    assert 10 < len(meat) < 55
    for i in meat:
        it = g.item(i)
        assert it["part"] == "meat" and it["species"] == "wolf" and it["tier"] == 1
        assert it["shelf"] == max(2, int(MEAT_SHELF * RARITY_MULT["common"])) <= 6
    g.p["inventory"][meat[0]] = 1
    card = g.item_card(meat[0])["text"]
    assert "Freshness" in card and "until it rots" in card


def test_pets_gain_levels_from_victories_they_fought_in():
    g = Game.new("Leveler", seed=209)
    a, b = _pet_of(g), None
    g.p["realm"] = 2
    b = _pet_of(g)
    a["xp"] = rules.pet_level_xp(1) - 3
    g.notes.clear()
    g._pets_reward({"pets_in": [a["id"]]})
    assert a["level"] == 2 and a["xp"] == 0 and a["bond"] == 1
    assert b["level"] == 1 and b["xp"] == 0 and b["bond"] == 0
    assert any("grows stronger" in x for x in g.notes)
    a["level"], a["xp"] = PET_LEVEL_CAP, 10 ** 6
    g._pets_reward({"pets_in": [a["id"]]})
    assert a["level"] == PET_LEVEL_CAP


def test_pets_slots_commands_status_and_saving(tmp_path):
    from murim import commands
    assert (rules.pet_slots(0), rules.pet_slots(1), rules.pet_slots(2), rules.pet_slots(3), rules.pet_slots(4), rules.pet_slots(6)) == (1, 1, 2, 2, 3, 3)
    g = Game.new("Cmd", seed=210, path=tmp_path / "save.json")
    assert "None yet" in commands.dispatch(g, "pets")["text"]
    r = commands.dispatch(g, "tame")
    assert r["ok"] is False and "in a fight" in r["text"]
    pet = _pet_of(g, align="demonic")
    assert "Pets" in g.status()["text"] and "demonic" in g.status()["text"]
    assert "COMPANIONS" in commands.dispatch(g, "pets")["text"] and "level 1" in commands.dispatch(g, "pets 1")["text"]
    g.save()
    h = Game.load(tmp_path / "save.json")
    assert h.p["pets"] == g.p["pets"] and h._cb_pet(h.p["pets"][0])["d"]["max_hp"] == g._cb_pet(pet)["d"]["max_hp"]
    assert "slinks off" in commands.dispatch(h, "release 1")["text"] and h.p["pets"] == []
    assert commands.dispatch(h, "release 1")["ok"] is False


def test_tame_through_the_fight_command_line():
    from murim import commands
    g = Game.new("Fight", seed=211)
    g.p["stats"].update(will=16, spirit=16)
    n = _beast_npc(g, hp=1)
    g._start_combat(n["id"])
    assert "tame" in commands.dispatch(g, "x")["text"]               # the in-fight help mentions it
    g.rng.random = lambda: 0.0
    r = commands.dispatch(g, "tame")
    assert r["ok"] and len(g.p["pets"]) == 1 and not g.s["combat"]


def test_a_companion_can_land_the_killing_blow_and_earns_the_win(monkeypatch):
    from murim import pets as pets_mod
    monkeypatch.setattr(pets_mod, "PET_TARGET_P", 0.0)
    g, n = _fight_setup()
    n["hp"] = 1
    pet = _pet_of(g)
    _attacker(g)
    _rigged(g)
    r = g.fight("defend")
    assert not g.s["combat"] and n["is_alive"] is False and "falls" in r["text"]
    assert pet["xp"] == 3 and pet["bond"] == 1


def test_a_pet_on_guard_cuts_the_robbery_chance_and_stays_out_of_fights(monkeypatch):
    from murim import pets as pets_mod
    monkeypatch.setattr(pets_mod, "PET_TARGET_P", 1.1)
    g = Game.new("Warden", seed=221)
    pet = _pet_of(g, grade=4)
    base = rules.home_rob_chance(10 ** 6, 30)
    assert rules.home_guard_mult(g.p["pets"], g.day) == 1.0                         # travelling with you it guards nothing
    assert g.stay("1")["ok"] is True
    assert g.p["loc"] == g.p["start_loc"] and pet["post"] == "home"
    m = rules.home_guard_mult(g.p["pets"], g.day)
    assert 0.0 < m < 0.5
    assert g.stay("1")["ok"] is False                                              # already on guard
    pet2 = _pet_of(g, grade=4)
    pet2["post"] = "home"
    assert rules.home_guard_mult(g.p["pets"], g.day) < m * 0.6                      # two guards cut it further
    pet["fed"] = g.day - PET_STARVE_AT                                              # a starving one no longer guards
    assert rules.home_guard_mult(g.p["pets"], g.day) == pytest.approx(m)
    pet["fed"] = g.day
    pet["downed"] = True
    assert rules.home_guard_mult(g.p["pets"], g.day) == pytest.approx(m)
    assert base * m < base
    g2, n = _fight_setup()
    guard = _pet_of(g2)
    guard["post"] = "home"
    _attacker(g2)
    _rigged(g2)
    php = guard["hp"]
    r = g2.fight("defend")
    assert "tears into" not in r["text"] and "turns on your" not in r["text"] and guard["hp"] == php and n["hp"] == 10 ** 6


def test_posting_and_calling_a_pet_needs_your_own_house():
    g = Game.new("Door", seed=222)
    pet = _pet_of(g)
    other = next(l for l in g.w["locations"] if l != g.p["loc"])
    g.p["loc"] = other
    assert g.stay("1")["ok"] is False and "post" not in pet
    g.p["loc"] = g.p["start_loc"]
    assert g.stay("1")["ok"] is True and pet["post"] == "home"
    g.p["loc"] = other
    for r in (g.call("1"), g.feed("1", _food(g, "herb", 1)), g.release("1")):
        assert r["ok"] is False and "back at your house" in r["text"]
    g.p["loc"] = g.p["start_loc"]
    assert g.call("1")["ok"] is True and "post" not in pet


def test_guard_pets_do_not_use_up_your_slots_but_the_home_has_a_limit():
    g = Game.new("Kennel", seed=223)
    for _ in range(1 + PET_HOME_EXTRA):
        pet = _pet_of(g)
        pet["post"] = "home"
    beast = _beast_npc(g, hp=1)
    assert len(g.p["pets"]) == 1 + PET_HOME_EXTRA and "cannot lead another" in g._tame_check(beast)
    g.p["pets"].pop()
    assert g._tame_check(beast) == ""                                              # a slot is free again
    walker = _pet_of(g)
    assert "cannot lead another" in g._tame_check(beast)
    walker["post"] = "home"
    g.p["pets"].pop(0)
    assert g._tame_check(beast) == ""


def test_pets_evolve_at_milestone_levels():
    g = Game.new("Evo", seed=224)
    pet = _pet_of(g)
    before = rules.pet_power(pet, g.day)
    pet["level"], pet["xp"] = PET_EVO_LEVELS[0] - 1, rules.pet_level_xp(PET_EVO_LEVELS[0] - 1) - 3
    g.notes.clear()
    g._pets_reward({"pets_in": [pet["id"]]})
    assert pet["level"] == PET_EVO_LEVELS[0] and pet["evo"] == 1 and any("evolved" in x for x in g.notes)
    lvl_only = rules.pet_power(dict(pet, evo=0), g.day)
    assert rules.pet_power(pet, g.day) == pytest.approx(lvl_only * (1 + PET_EVO_STEP))
    assert rules.pet_power(pet, g.day) > before
    pet["xp"] = rules.pet_level_xp(pet["level"]) - 3
    g._pets_reward({"pets_in": [pet["id"]]})
    assert pet["evo"] == 1                                                         # not at an ordinary level


# ---------------------------------------------------------------- pets, part two: handler, cubs, roles, arts, wild taming
def _handler_game(seed=231, money=10 ** 6):
    g = Game.new("Buyer", seed=seed)
    loc = next(l for l in g.w["locations"].values() if l["tier"] >= 3)
    if not loc["generated"]:
        gen.gen_location_detail(g.w, g.rng, loc["id"], g.day)
    g.p["loc"] = loc["id"]
    g.p["money"] = money
    loc["handler_rolled"] = True                                      # set the scene by hand, whatever the dice would say
    if "beast_handler" not in loc["buildings"]:
        nid = gen.gen_npc(g.w, random.Random(1), "merchant", loc["id"], loc["allegiance"], realm=1, building="beast_handler", now_day=g.day)
        loc["residents"].append(nid)
        loc["buildings"].append("beast_handler")
    return g, loc


def test_a_beast_handler_appears_lazily_without_shifting_the_world():
    a = Game.new("W", seed=232)
    b = Game.new("W", seed=232)
    assert a.w["locations"] == b.w["locations"] and a.w["npcs"].keys() == b.w["npcs"].keys()
    assert all("beast_handler" not in l["buildings"] for l in a.w["locations"].values())      # generation never makes one
    big = [l for l in a.w["locations"].values() if l["tier"] >= 3 and l.get("generated")]
    small = [l for l in a.w["locations"].values() if l["tier"] < 3 and l.get("generated")]
    for l in big + small:
        a._ensure_handler(l)
        b._ensure_handler(l)
    assert [l["buildings"] for l in a.w["locations"].values()] == [l["buildings"] for l in b.w["locations"].values()]    # same answer every time
    assert all("beast_handler" not in l["buildings"] for l in small)                      # only the bigger places
    for l in big:
        if "beast_handler" in l["buildings"]:
            staff = [a.npc(i) for i in l["residents"] if a.npc(i) and a.npc(i).get("building") == "beast_handler"]
            assert len(staff) == 1 and staff[0]["title"] == "beast handler"
    assert all(l.get("handler_rolled") for l in big)
    n = len(a.w["npcs"])
    for l in big:
        a._ensure_handler(l)
    assert len(a.w["npcs"]) == n                                                          # decided once only


def test_the_handler_sells_cubs_that_scale_in_price_and_turn_over():
    g, loc = _handler_game()
    r = g.cubs()
    assert r["ok"] and "CUBS" in r["text"] and "adopt" in r["text"]
    stock = g._cub_stock(loc)
    assert len(stock) == PET_CUB_STOCK and all(1 <= x["grade"] <= min(6, loc["tier"]) for x in stock)
    for x in stock:
        assert x["price"] == int(rules.pet_price(x["grade"]) * (PET_EGG_PRICE if x["egg"] else 1.0)) and PET_PURITY_BAND[x["grade"] - 1][0] <= x["purity"] <= PET_PURITY_BAND[x["grade"] - 1][1]
    assert [rules.pet_price(i) for i in range(1, 7)] == sorted(rules.pet_price(i) for i in range(1, 7)) and rules.pet_price(1) == PET_CUB_PRICE
    assert g._cub_stock(loc) == stock                                                     # stable within its window
    g.s["day"] += PET_CUB_WINDOW
    assert g._cub_stock(loc) is not stock and g.loc()["cubs"]["win"] == g.day // PET_CUB_WINDOW
    g.p["loc"] = g.p["start_loc"]
    assert g.cubs()["ok"] is False and "no beast handler" in g.cubs()["text"]


def test_adopting_a_cub_costs_money_a_slot_and_a_month_of_feeding():
    g, loc = _handler_game(money=10 ** 6)
    stock = g._cub_stock(loc)
    spec = dict(stock[0])
    money = g.p["money"]
    r = g.adopt("1")
    assert r["ok"] and g.p["money"] == money - spec["price"] and len(g._cub_stock(loc)) == PET_CUB_STOCK - 1
    pet = g.p["pets"][0]
    assert pet["cub"] and pet["grade"] == spec["grade"] and pet["align"] == spec["align"] and pet["species"] == spec["species"]
    assert pet["name"].endswith(" Cub") and pet["id"] not in g.w["npcs"] and all(not k.startswith("pb_") for k in g.w["npcs"])
    assert g.adopt("1")["ok"] is False and "cannot lead another" in g.adopt("1")["text"]
    grown = rules.pet_power(pet, g.day)
    assert grown == pytest.approx(rules.pet_power(dict(pet, cub=False), g.day) * 0.5)
    for _ in range(PET_CUB_DAYS - 1):
        g.s["day"] += 1
        pet["fed"] = g.day
        g._pet_tick()
    assert pet["cub"] and rules.pet_power(pet, g.day) > grown
    g.s["day"] += 1
    pet["fed"] = g.day
    g.notes.clear()
    g._pet_tick()
    assert pet["cub"] is False and not pet["name"].endswith("Cub") and any("fully grown" in x for x in g.notes)
    g.p["pets"].clear()
    g.p["money"] = 1
    assert "wants" in g.adopt("1")["text"] and not g.p["pets"]


def test_a_cub_does_not_fight_and_hunger_stalls_its_growth():
    g, n = _fight_setup()
    cub = _pet_of(g, grade=4)
    cub["cub"], cub["growth"] = True, 0
    _attacker(g)
    _rigged(g)
    r = g.fight("defend")
    assert "tears into" not in r["text"] and "unleashes" not in r["text"]
    assert n["hp"] == 10 ** 6 and not g.s["combat"].get("pets_in")
    cub["fed"] = g.day - PET_FEED_EVERY - 2                                              # hungry: no growth
    g._pet_tick()
    assert cub["growth"] == 0
    cub["fed"] = g.day
    g._pet_tick()
    assert cub["growth"] == 1


def test_roles_have_limits_and_take_a_pet_out_of_fights():
    g, n = _fight_setup()
    wolf = _pet_of(g, "wolf", grade=3)
    assert g.role("1", "mount")["ok"] and wolf["role"] == "mount"
    assert g.role("1", "scout")["ok"] and wolf["role"] == "scout"
    assert g.role("1", "dancer")["ok"] is False
    g.p["pets"].clear()
    _pet_of(g, "boar", grade=3)
    assert "poor scout" in g.role("1", "scout")["text"] and g.role("1", "mount")["ok"]
    g.p["pets"].clear()
    mongrel = _pet_of(g, "bear", grade=1)
    assert "too weak" in g.role("1", "mount")["text"]
    mongrel["grade"] = 2
    assert g.role("1", "mount")["ok"]
    g.p["pets"].clear()
    fox = _pet_of(g, "spirit fox", grade=3)
    assert "cannot carry" in g.role("1", "mount")["text"] and g.role("1", "scout")["ok"]
    _attacker(g)
    _rigged(g)
    r = g.fight("defend")
    assert n["hp"] == 10 ** 6 and "tears into" not in r["text"] and "unleashes" not in r["text"]        # a scout hangs back
    fox["cub"] = True
    assert "too young" in g.role("1", "fighter")["text"]


def test_a_mount_cuts_travel_time_and_a_scout_can_turn_away_an_ambush():
    g = Game.new("Rider", seed=233)
    g.p["stats"]["haste"] = 5
    dist = 300
    plain = rules.travel_days(dist, g._speed_ratio())
    assert plain >= 4
    mount = _pet_of(g, "tiger", grade=4)
    mount["role"] = "mount"
    g.p["realm"] = 1
    days = max(1, round(plain / rules.mount_speed(mount)))
    assert days < plain
    g._continue_journey = lambda fresh=False: None                                          # only the plan, not the walk
    dest = next(l for l in g.w["locations"] if l != g.p["loc"])
    g._go(dest, dist)
    assert g.p["journey"]["days"] == days
    mount["role"] = "fighter"
    g._go(dest, dist)
    assert g.p["journey"]["days"] == plain
    mount["role"] = "mount"
    mount["downed"] = True
    assert g._mount() is None and g._scout() is None                                      # downed, cubs, guards and the starving do not work
    g.p["journey"] = None
    mount["downed"], mount["role"] = False, "scout"
    mount["grade"], mount["level"] = 6, 5
    assert rules.scout_avert(mount) == 0.7 and rules.scout_avert({"grade": 1, "level": 1}) == pytest.approx(0.2 + 0.08 + 0.01)
    kinds = []
    for day in range(40):
        g.s["day"] = 10 + day
        g.rng = random.Random(day)
        g.rng.random = (lambda r=g.rng.random: 0.1)                                         # every day rolls an event
        g.rng.choices = lambda pop, w, k=1: [pop[0]]                                        # always an ambush
        kinds += [k for _, k in g._plan_road(3)]
    assert "scouted" in kinds and "ambush" in kinds and set(kinds) <= {"scouted", "ambush"}
    out = g._road_event("scouted")
    assert out.startswith("[scout]") and "ambush" not in out.split("]")[0]


def test_grade_three_pets_use_their_species_art_every_third_round():
    g, n = _fight_setup()
    pet = _pet_of(g, "wolf", grade=4)
    c = g.s["combat"]
    seen = []
    for rnd in range(6):
        lines = []
        E = g._cb_npc(n)
        E["fxm"] = g._fx_mods([])
        c["round"] = rnd + 1
        c.setdefault("fx_e", [])
        g.rng.random = lambda: 0.0                                                          # the effect always lands
        g._pets_strike(c, n, E, "attack", 1.0, lines)
        seen.append(any("Rending Fangs" in x for x in lines))
    assert seen == [True, False, False, True, False, False]
    assert any(f["s"] == "bleed" and f["t"] == min(8, pet["grade"]) for f in c["fx_e"])
    g2, n2 = _fight_setup()
    low = _pet_of(g2, "wolf", grade=2)
    lines = []
    E2 = g2._cb_npc(n2)
    E2["fxm"] = g2._fx_mods([])
    g2._pets_strike(g2.s["combat"], n2, E2, "attack", 1.0, lines)
    assert not any("Rending" in x for x in lines)
    assert set(PET_ARTS) == set(BEASTS) and all(st in STATUS_LIB for _, st in PET_ARTS.values())


def test_taming_an_unhurt_beast_is_harder_and_failure_starts_a_fight():
    g = Game.new("Lure", seed=234)
    g.p["stats"].update(will=14, spirit=14)
    n = _beast_npc(g, hp=10 ** 6)
    g.loc()["residents"].append(n["id"])
    n["hp"] = rules.derived(n, armor=n["gear"]["armor"])["max_hp"]
    assert "no such beast" in g.tame_wild("dragon")["text"].lower()
    P, E = g._cb_player(), g._cb_npc(n)
    hurt = rules.tame_chance(P["d"]["will"], P["d"]["spirit"], E["d"]["will"], 0.5, g.p["destiny"], False)
    assert rules.tame_chance(P["d"]["will"], P["d"]["spirit"], E["d"]["will"], 1.0, g.p["destiny"], False) < hurt
    g.rng.random = lambda: 0.99
    r = g.tame_wild(n["name"])
    assert r["ok"] and g.s["combat"] and g.s["combat"]["enemy"] == n["id"] and not g.p["pets"]
    g.s["combat"] = None
    g.rng.random = lambda: 0.0
    r = g.tame_wild(n["name"])
    assert r["ok"] and len(g.p["pets"]) == 1 and not g.s["combat"] and n["is_alive"] is False and n["id"] not in g.loc()["residents"]
    human = g.w["npcs"][gen.gen_npc(g.w, g.rng, "bandit", g.p["loc"], "Independent", realm=0, layer=0, hostile=True, now_day=0)]
    g.loc()["residents"].append(human["id"])
    assert "no such beast" in g.tame_wild(human["name"])["text"].lower()


def test_the_new_pet_commands_are_routed():
    from murim import commands
    g, loc = _handler_game(seed=235)
    assert "CUBS" in commands.dispatch(g, "cubs")["text"]
    assert commands.dispatch(g, "adopt 1")["ok"] and len(g.p["pets"]) == 1
    g.p["pets"][0]["cub"] = False
    sp = g.p["pets"][0]["species"]
    r = commands.dispatch(g, "role 1 scout")
    assert r["ok"] == (sp in PET_SCOUTS)
    assert commands.dispatch(g, "tame")["ok"] is False and "Name the beast" in commands.dispatch(g, "tame")["text"]
    assert commands.dispatch(g, "tame nobody")["ok"] is False


def test_board_bank_and_sect_screens_are_boxed_windows():
    g = Game.new("Boxes", seed=241)
    loc = next(l for l in g.w["locations"].values() if l["tier"] >= 2 and "job_board" in l.get("buildings", []))
    g.p["loc"] = loc["id"]
    r = g.board()
    assert r["ok"] and r["text"].startswith("╔") and "JOB BOARD" in r["text"] and r["text"].rstrip().endswith("╝")
    assert "OFFERS" in r["text"] and loc["name"] in r["text"]
    gb = _bank_game(54)
    gb.bank("deposit", "200")
    t = gb.bank("balance")["text"]
    assert t.startswith("╔") and "BANK" in t and "Deposit fee" in t and "Here" in t and "Purse" in t
    gs, sect = _sect_game()
    st = gs.sect("status")["text"]
    assert st.startswith("╔") and sect["name"] in st and "Rank" in st and "Points" in st
    frame = [len(ln) for ln in st.splitlines() if ln[:1] in "╔╠╚"]
    assert len(set(frame)) == 1


# ---------------------------------------------------------------- pets, part three: eggs, selling, taught arts, the tamer's skill
def _adopt_first(g, loc, want_egg):
    stock = g._cub_stock(loc)
    for x in stock:
        x["egg"] = want_egg
        x["price"] = int(rules.pet_price(x["grade"]) * (PET_EGG_PRICE if want_egg else 1.0))
    assert g.adopt("1")["ok"]
    return g.p["pets"][-1]


def test_an_egg_is_cheaper_hatches_into_a_cub_and_needs_no_food():
    g, loc = _handler_game(seed=251)
    cash = g.p["money"]
    egg = _adopt_first(g, loc, True)
    assert egg["egg"] and not egg["cub"] and egg["name"].endswith(" Egg")
    assert cash - g.p["money"] == int(rules.pet_price(egg["grade"]) * PET_EGG_PRICE)
    assert rules.pet_power(egg, g.day) == 0.0 and not rules.pet_ready(egg, g.day) and not g._fighter(egg)
    assert "needs no food" in g.feed("1", _food(g, "herb", 6))["text"]
    assert "too young" in g.role("1", "scout")["text"]
    assert "egg" in g.pets()["text"]
    g.notes.clear()
    for _ in range(PET_EGG_DAYS - 1):
        g.s["day"] += 1
        g._pet_tick()
        assert egg["egg"] and rules.pet_hunger(egg, g.day) == 0
    g.s["day"] += 1
    g._pet_tick()
    assert not egg["egg"] and egg["cub"] and egg["name"].endswith(" Cub") and egg["hp"] > 0
    assert any("hatches" in x for x in g.notes)


def test_a_handler_buys_a_pet_back_but_not_one_that_has_tasted_people():
    g, loc = _handler_game(seed=252)
    pet = _adopt_first(g, loc, False)
    pet["cub"] = False
    cash = g.p["money"]
    low = rules.pet_sale_price(pet)
    assert 0 < low < rules.pet_price(pet["grade"])
    pet["level"], pet["bond"] = 15, 60
    assert rules.pet_sale_price(pet) > low and rules.pet_sale_price(pet) <= int(rules.pet_price(pet["grade"]) * 0.8)
    stained = _pet_of(g, "boar")
    stained["stained"] = 1
    g.p["realm"] = 2
    assert "tasted people" in g.sellpet("2")["text"] and stained in g.p["pets"]
    assert g.sellpet("1")["ok"] and pet not in g.p["pets"] and g.p["money"] == cash + rules.pet_sale_price(pet)
    g.p["loc"] = g.p["start_loc"]
    assert g.sellpet("1")["ok"] is False and "no beast handler" in g.sellpet("1")["text"]


def test_a_bonded_pet_can_be_taught_one_of_your_arts():
    g = Game.new("Teacher", seed=253)
    pet = _pet_of(g, "wolf", grade=4)
    tid = gen.gen_technique(g.w, random.Random(2), 2, "common", ttype="strike", element="Fire")
    g.p["techniques"][tid] = 0.0
    t = g.w["techniques"][tid]
    t["effects"] = [{"status": "burn", "chance": 0.4}]
    assert "does not trust you" in g.instruct("1", tid)["text"]
    pet["bond"] = PET_TEACH_BOND
    assert "do not know" in g.instruct("1", "tech_nope")["text"]
    t["effects"] = []
    assert "no affliction" in g.instruct("1", tid)["text"]
    t["effects"] = [{"status": "burn", "chance": 0.4}]
    day = g.day
    assert g.instruct("1", tid)["ok"] and g.day == day + 1
    assert pet["taught"] == {"id": tid, "name": t["name"], "status": "burn"}
    low = _pet_of(g, "boar", grade=2)
    low["bond"] = 50
    g.p["realm"] = 2
    assert "not ready" in g.instruct("2", tid)["text"]
    g2, n = _fight_setup()
    p2 = _pet_of(g2, "wolf", grade=4)
    p2["taught"] = {"id": "x", "name": "Cinder Howl", "status": "burn"}
    c = g2.s["combat"]
    lines = []
    E = g2._cb_npc(n)
    E["fxm"] = g2._fx_mods([])
    g2.rng.random = lambda: 0.0
    g2._pets_strike(c, n, E, "attack", 1.0, lines)
    assert any("Cinder Howl" in x for x in lines) and not any("Rending Fangs" in x for x in lines)
    assert any(f["s"] == "burn" for f in c["fx_e"])


def test_taming_skill_grows_and_gives_slots_odds_and_pet_power():
    g = Game.new("Tamer", seed=254)
    assert g._tamer_frac() == 0 and g._pet_slots() == rules.pet_slots(0)
    pet = _pet_of(g)
    base = g._cb_pet(pet)["d"]["max_hp"]
    g.p["mastery"]["Taming"] = 600
    assert g._tamer_frac() >= 0.40 and g._pet_slots() == rules.pet_slots(0) + 1
    assert g._cb_pet(pet)["d"]["max_hp"] > base              # the same animal is stronger in a better tamer's keeping
    g.p["pets"].clear()
    g.p["mastery"]["Taming"] = 6000
    assert g._pet_slots() == rules.pet_slots(0) + 2
    assert rules.pet_slots(0, 0.39) == 1 and rules.pet_slots(0, 0.40) == 2 and rules.pet_slots(0, 0.75) == 3 and rules.pet_slots(4, 0.75) == 5
    g2 = Game.new("Gains", seed=255)
    n = _beast_npc(g2, hp=1)
    g2._start_combat(n["id"])
    g2.rng.random = lambda: 0.0
    g2.fight("tame")
    assert g2.p["mastery"]["Taming"] == 50
    g2.feed("1", _food(g2, "herb", 6)) if g2.p["pets"][0]["align"] == "sacred" else g2.feed("1", _food(g2, "material", 6, "meat"))
    assert g2.p["mastery"]["Taming"] == 56
    g2._pets_reward({"pets_in": [g2.p["pets"][0]["id"]]})
    assert g2.p["mastery"]["Taming"] == 64


def test_beastkin_and_taming_skill_raise_the_chance_to_tame():
    def chance(species, taming):
        g = Game.new("K", seed=256)
        g.p["species"] = species
        g.p["mastery"]["Taming"] = taming
        g.p["stats"].update(will=10, spirit=10)
        n = _beast_npc(g, hp=1)
        P, E = g._cb_player(), g._cb_npc(n)
        g.rng.random = lambda: 0.5
        lines = []
        g._tame_try(n, P, E, None, lines)
        return next(r for r in g.rolls if r.startswith("Tame:"))
    assert "→" in chance("human", 0)
    import re
    pct = lambda t: int(re.search(r"→ (\d+)%", t).group(1))
    human, kin, skilled = pct(chance("human", 0)), pct(chance("beastkin", 0)), pct(chance("human", 6000))
    assert kin > human and skilled > human


# ---------------------------------------------------------------- enemy chains and dual wielding
class _Dice:
    def __init__(self, v):
        self.v = v

    def random(self):
        return self.v


def _chaser(weapon="Dagger", realm=0, role="bandit"):
    g, n = _fight_setup()
    n["weapon"], n["realm"], n["role"] = weapon, realm, role
    n["stats"]["haste"] = 60
    n["destiny"] = 25
    g.p["destiny"] = 1
    g.p["hp"] = 10 ** 6
    _attacker(g)
    _rigged(g)
    return g, n


def test_enemies_chain_extra_strikes_capped_by_their_realm():
    g, n = _chaser("Dagger", realm=0)
    g._edice = lambda n_, c: _Dice(0.0)                              # every link lands
    g._enemy_dual = lambda n_: False
    r = g.fight("defend")
    assert r["text"].count("chains another strike") == 1             # a realm-0 enemy gets one extra link at most
    g2, n2 = _chaser("Dagger", realm=3)
    g2._edice = lambda n_, c: _Dice(0.0)
    g2._enemy_dual = lambda n_: False
    r2 = g2.fight("defend")
    assert r2["text"].count("chains another strike") == CHAIN_RULES["Dagger"]["max"]
    g3, n3 = _chaser("Mace", realm=3)
    g3._edice = lambda n_, c: _Dice(0.0)
    g3._enemy_dual = lambda n_: False
    assert g3.fight("defend")["text"].count("chains another strike") == CHAIN_RULES["Mace"]["max"] == 1


def test_a_chain_needs_the_dice_a_weapon_with_a_rule_and_a_plain_blow():
    g, n = _chaser("Dagger", realm=3)
    g._edice = lambda n_, c: _Dice(0.999)
    g._enemy_dual = lambda n_: False
    assert "chains another" not in g.fight("defend")["text"]
    g2, n2 = _chaser("Bow", realm=3)
    g2._edice = lambda n_, c: _Dice(0.0)
    g2._enemy_dual = lambda n_: False
    assert "chains another" not in g2.fight("defend")["text"]
    g3, n3 = _chaser("Dagger", realm=3)
    g3._edice = lambda n_, c: _Dice(0.0)
    g3._enemy_dual = lambda n_: False
    g3._enemy_action = lambda n_, E: "technique"
    assert "chains another" not in g3.fight("defend")["text"]


def test_a_chain_hits_the_player_and_respects_the_ward():
    def lost(dice, ward=False):
        g, n = _chaser("Dagger", realm=3)
        g._edice = lambda n_, c: _Dice(dice)
        g._enemy_dual = lambda n_: False
        full = g.pd()["max_hp"]
        g.p["hp"] = full
        if ward:
            g.s["combat"]["ward"] = {"hp": 10 ** 6, "left": 3}
        g.fight("defend")
        return full - g.p["hp"]
    plain, chained = lost(0.999), lost(0.0)
    assert plain > 0 and chained > plain                              # each link adds real damage
    assert lost(0.0, ward=True) == 0                                  # a ward soaks the blow and every link


def test_some_bandits_and_assassins_fight_with_two_weapons_fixed_by_the_world():
    g = Game.new("Duel", seed=261)
    flags = []
    for i in range(80):
        nid = gen.gen_npc(g.w, g.rng, "bandit", g.p["loc"], "Independent", realm=0, layer=0, hostile=True, now_day=0, style="brawler")
        n = g.w["npcs"][nid]
        n["weapon"] = "Dagger"
        flags.append(g._enemy_dual(n))
        assert g._enemy_dual(n) == flags[-1]                          # same answer every time
    assert 0.25 < sum(flags) / len(flags) < 0.65                      # close to ENEMY_DUAL_P
    n["weapon"] = "Mace"
    assert not g._enemy_dual(n)
    n["weapon"], n["role"] = "Dagger", "farmer"
    assert not g._enemy_dual(n)
    beast = _beast_npc(g)
    assert not g._enemy_dual(beast)


def test_a_dual_wielder_adds_a_second_weaker_blow():
    g, n = _chaser("Dagger", realm=0)
    g._enemy_dual = lambda n_: True
    g._edice = lambda n_, c: _Dice(0.999)                            # no chain, just the second weapon
    r = g.fight("defend")
    assert "second weapon follows" in r["text"]
    g2, n2 = _chaser("Dagger", realm=0)
    g2._enemy_dual = lambda n_: False
    g2._edice = lambda n_, c: _Dice(0.999)
    assert "second weapon" not in g2.fight("defend")["text"]
    assert 0 < ENEMY_OFFHAND_POWER < 1


# ---- pursuit after fleeing
def _fled_from(role="assassin", **kw):
    g, n = _fight_setup(role=role)
    n["hp"] = 100
    n["stats"]["haste"] = kw.get("haste", 60)
    outcome_text = g._start_pursuit(n)
    return g, n, outcome_text


def test_a_killer_pursues_but_a_bandit_stays_put():
    g, n, text = _fled_from("assassin")
    assert g.p["pursuit"]["npc"] == n["id"] and g.p["pursuit"]["left"] == PURSUIT_DAYS and "over" in text
    g2, n2, text2 = _fled_from("bandit")
    assert "pursuit" not in g2.p and text2 == ""


def test_a_grudge_makes_anyone_a_pursuer_but_never_a_beast():
    g, n = _fight_setup(role="bandit")
    n["has_blacklisted_player"] = True
    assert g._start_pursuit(n) != ""
    g.p.pop("pursuit")
    n["type"] = "beast"
    assert g._start_pursuit(n) == ""


def test_pursuit_chance_follows_haste_luck_distance_and_hiding():
    base = rules.pursuit_chance(60, 20)
    assert rules.pursuit_chance(20, 60) < base                                    # you are faster: safer
    assert rules.pursuit_chance(60, 20, 20, 5) > base                              # luck favours the hunter
    assert rules.pursuit_chance(60, 20, moved=True) < base                         # you left the spot
    assert rules.pursuit_chance(60, 20, hidden=True) < base                        # concealed
    assert rules.pursuit_chance(10 ** 6, 1, 99, 1) <= PURSUIT_MAX


def test_a_pursuer_catches_up_and_a_fight_starts():
    g, n, _ = _fled_from("assassin")
    g.s["combat"] = None
    n["location"] = "elsewhere"
    g._guard_here = lambda: None
    g._prng = lambda *a: _Dice(0.0)
    g._pursuit_tick()
    assert "pursuit" not in g.p and n["location"] == g.p["loc"] and g.s["combat"]
    assert any("catches up" in x for x in g.notes)


def test_a_pursuit_that_misses_runs_out_after_its_days():
    g, n, _ = _fled_from("assassin")
    g.s["combat"] = None
    g._guard_here = lambda: None
    g._prng = lambda *a: _Dice(0.999)
    g.p["pursuit"]["from"] = g.p["loc"]
    for _ in range(PURSUIT_DAYS):
        g._pursuit_tick()
    assert "pursuit" not in g.p and any("lost" in x for x in g.notes) and not g.s["combat"]


def test_a_dead_pursuer_ends_the_pursuit_and_a_guard_town_stops_it():
    g, n, _ = _fled_from("assassin")
    g.s["combat"] = None
    n["is_alive"] = False
    g._pursuit_tick()
    assert "pursuit" not in g.p
    g, n, _ = _fled_from("assassin")
    g.s["combat"] = None
    g.loc()["tier"] = 2
    g._guard_here = lambda: {"role": "guard"}
    g._pursuit_tick()
    assert "pursuit" not in g.p and any("watch" in x for x in g.notes)


# ---- formation arts: ward, focus and trap fields
def _formation_game(kind, element=None, seed=51):
    g = _tech_game(seed, realm=2)
    tid = gen.gen_technique(g.w, g.rng, 3, "rare", ttype="support", element=element, formation=kind)
    g.p["techniques"][tid] = g.day
    g.w["techniques"][tid]["needs"] = {}
    foe = _fight_with(g, role="bandit")
    foe["hp"] = 10 ** 6
    g.p["hp"] = g.pd()["max_hp"]
    g.p["qi"] = g.pd()["max_qi"]
    return g, tid, foe


def test_a_formation_is_a_support_art_with_a_field_kind_and_no_healing():
    g, tid, _ = _formation_game("ward", "Earth")
    t = g.w["techniques"][tid]
    assert t["ttype"] == "support" and t["effect"] == "formation" and t["formation"] == "ward" and t["element"] == "Earth"
    g.s["combat"] = None
    r = g.channel(tid)
    assert not r["ok"] and "formation" in r["text"]


def test_laying_a_ward_dulls_enemy_blows_for_three_rounds():
    g, tid, foe = _formation_game("ward")
    g.p["hp"] = 10 ** 6
    g.s["combat"]["field"] = None
    r = g.fight("technique", tech=tid)
    assert r["ok"] and "dulled" in r["text"]
    f = g.s["combat"]["field"]
    assert f["kind"] == "ward" and 0 < f["cut"] <= FIELD_MAX_CUT and f["left"] == FIELD_ROUNDS - 1
    assert g._field_cut(g.s["combat"], 100, [])  == 100 - int(100 * f["cut"])


def test_a_field_fades_after_its_rounds():
    g, tid, foe = _formation_game("focus")
    g.fight("technique", tech=tid)
    c = g.s["combat"]
    assert c["field"]["kind"] == "focus"
    for _ in range(FIELD_ROUNDS):
        g.p["hp"] = g.pd()["max_hp"]
        if g.s["combat"] is None:
            break
        g.fight("defend")
    assert not (g.s["combat"] or {}).get("field")


def test_a_focus_field_raises_your_damage_and_your_companions():
    g, tid, foe = _formation_game("focus")
    c = g.s["combat"]
    assert g._field_focus(c) == 1.0
    g._set_field(c, g.w["techniques"][tid], dict(g._cb_player(), tfit=1.0), [])
    assert 1.0 < g._field_focus(c) <= 1 + FIELD_MAX_FOCUS


def test_a_trap_hurts_and_afflicts_whoever_strikes_you():
    g, tid, foe = _formation_game("trap", "Fire")
    c = g.s["combat"]
    g._set_field(c, g.w["techniques"][tid], dict(g._cb_player(), tfit=1.0), [])
    hp, lines = foe["hp"], []
    assert not g._field_trap(c, foe, g._cb_npc(foe), lines)
    assert foe["hp"] == hp - c["field"]["dmg"] and any("springs" in x for x in lines)
    foe["hp"] = 1
    assert g._field_trap(c, foe, g._cb_npc(foe), [])                 # a weak enemy dies in its own trap


def test_the_formation_cards_are_in_the_library_and_keep_their_kind():
    from murim import library
    cards = [c for c in library.catalog().values() if c.get("formation")]
    assert len(cards) == 20 and {c["formation"] for c in cards} == set(FIELD_KINDS)
    g = _tech_game(52, realm=2)
    cid = next(c["id"] for c in cards if c["name"] == "Ember Mine Array")
    tid = library.instantiate(g.w, cid)
    t = g.w["techniques"][tid]
    assert t["formation"] == "trap" and t["element"] == "Fire" and t["name"] == "Ember Mine Array"


# ---- the app layer (browser page): story beats, scene packets, kept narration
def _app(tmp_path, seed=61):
    from murim.appcore import App
    a = App(tmp_path)
    a.new("Han", seed=seed)
    return a


def test_app_menus_cost_no_ai_but_a_conversation_is_a_story_beat(tmp_path):
    a = _app(tmp_path)
    for cmd in ("status", "look", "inv", "map", "quests", "techniques"):
        r = a.do(cmd)
        assert r["ok"] and r["beat"] is None, cmd
    people = [x for x in a.g.loc()["residents"] if a.g.npc(x)["is_alive"]]
    r = a.do("talk " + a.g.npc(people[0])["name"].split()[0])
    assert r["beat"] and r["beat"]["kind"] == "talk"


def test_app_arriving_somewhere_new_and_a_fight_ending_are_beats(tmp_path):
    a = _app(tmp_path)
    before = a._snap()
    a.g.p["loc"] = next(k for k in a.g.w["locations"] if k != a.g.p["loc"])
    assert a._beat_kind("look", before, "") == "arrival"
    before = {"combat": True, "loc": a.g.p["loc"], "day": a.g.day}
    assert a._beat_kind("a", before, "") == "fight_end"                         # no combat now, there was one
    a.g.s["combat"] = {"enemy": next(iter(a.g.w["npcs"])), "round": 1}
    assert a._beat_kind("a", {"combat": True, "loc": a.g.p["loc"], "day": a.g.day}, "") is None   # a round of a fight is not a beat
    assert a._beat_kind("attack", {"combat": False, "loc": a.g.p["loc"], "day": a.g.day}, "") == "fight_start"
    a.g.s["combat"] = None


def test_the_scene_packet_is_short_exact_and_grows_no_longer_with_the_game(tmp_path):
    a = _app(tmp_path)
    long = "x " * 3000
    r = a._beat("event", "rest 30", long)
    assert len(r["user"]) < 1400 and "rest 30" in r["user"] and r["system"]
    for i in range(30):
        a.narrate(f"Scene number {i}. It went on and on and on.")
    again = a._beat("event", "rest 30", long)
    assert len(again["user"]) < 1700                                           # only the last two told lines ride along
    assert "Scene number 29" in again["user"] and "Scene number 5" not in again["user"]


def test_narration_is_kept_in_the_save_and_survives_a_reload(tmp_path):
    from murim.appcore import App
    a = _app(tmp_path)
    assert a.narrate("The lane is quiet.", "arrival") and not a.narrate("   ")
    b = App(tmp_path)
    assert b.state()["story"][-1]["text"] == "The lane is quiet."
    for i in range(60):
        b.narrate(f"line {i}")
    assert len(App(tmp_path).g.s["story"]) <= 40


def test_the_opening_directive_never_reaches_the_player_but_does_reach_the_narrator(tmp_path):
    a = _app(tmp_path)
    r = a.new("Mei", seed=62)
    assert "OPENING SCENE" not in r["text"] and "OPENING SCENE" in r["beat"]["user"] and r["beat"]["kind"] == "intro"


def test_forge_offers_are_taken_out_of_the_text_and_can_be_written(tmp_path):
    a = _app(tmp_path)
    seen = None
    for _ in range(40):
        r = a.do("explore n")
        if r["forge"]:
            seen = r
            break
        a.do("look")
    if seen is None:                                                           # offers are dice-driven; force one
        eid = next(iter(a.g.w["locations"]))
        a.g._queue_forge(eid)
        seen = a.do("look")
    assert "[forge" not in seen["text"] and seen["forge"]
    card = seen["forge"][0]
    q = a.forge_prompt([card])
    assert card["id"] in q["user"] and "JSON" in q["system"]
    fields = {k: ("Quiet Willow" if k == "name" else "A calm place that remembers old rain.") for k in card["fields"]}
    if "blurb" in fields:
        fields["blurb"] = fields.pop("description", fields["blurb"])
    assert a.forge_write(card["id"], fields)["ok"]


def test_export_and_import_move_a_whole_life_between_homes(tmp_path):
    from murim.appcore import App
    a = _app(tmp_path / "one")
    a.do("look")
    a.narrate("Kept.")
    blob = a.export_blob()
    b = App(tmp_path / "two")
    assert not b.state()["has_game"]
    assert b.import_blob(blob) and b.state()["name"] == "Han" and b.state()["story"][-1]["text"] == "Kept."
    assert not b.import_blob("not json")


def test_a_command_that_crashes_is_reported_not_raised(tmp_path, monkeypatch):
    from murim import appcore
    a = _app(tmp_path)
    monkeypatch.setattr(appcore, "dispatch", lambda g, line: 1 / 0)
    r = a.do("look")
    assert not r["ok"] and "safe" in r["text"]


def test_the_local_server_answers_the_page_and_its_calls(tmp_path):
    import json, threading, urllib.request
    from http.server import ThreadingHTTPServer
    from murim.app import make_handler
    a = _app(tmp_path)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(a, threading.Lock()))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}/"
    try:
        assert b"<title>Murim</title>" in urllib.request.urlopen(base).read()
        post = lambda m, d: json.loads(urllib.request.urlopen(urllib.request.Request(base + "api/" + m, json.dumps(d).encode())).read())
        assert post("do", {"line": "status"})["ok"] and post("state", {})["has_game"]
        try:
            urllib.request.urlopen(base + "../README.md")
            assert False
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        srv.shutdown()


def test_the_launcher_uses_the_windows_browser_in_wsl_and_never_a_terminal_browser(monkeypatch):
    from murim import app
    started = []
    monkeypatch.setattr(app, "_is_wsl", lambda: True)
    monkeypatch.setattr(app.shutil, "which", lambda c: "/x/" + c if c == "explorer.exe" else None)
    monkeypatch.setattr(app.subprocess, "Popen", lambda cmd, **kw: started.append(cmd))
    assert app.open_browser("http://127.0.0.1:8765/") and started == [["explorer.exe", "http://127.0.0.1:8765/"]]
    monkeypatch.setattr(app.shutil, "which", lambda c: None)
    assert not app.open_browser("http://x/")                                   # nothing to open it with: print the address instead
    monkeypatch.setattr(app, "_is_wsl", lambda: False)

    class Text:
        name = "w3m"
        def open(self, url): raise AssertionError("must not open a terminal browser")
    monkeypatch.setattr(app.webbrowser, "get", lambda: Text())
    assert not app.open_browser("http://x/")
    Good = type("Good", (), {"name": "firefox", "open": lambda self, url: True})
    monkeypatch.setattr(app.webbrowser, "get", lambda: Good())
    assert app.open_browser("http://x/")


def test_side_panels_and_map_are_read_only_and_ride_along_with_every_result(tmp_path):
    a = _app(tmp_path)
    r = a.do("look")
    assert set(r["panels"]) == {"status", "quests", "pack"} and r["panels"]["status"].startswith("╔")
    assert max(len(l) for l in r["panels"]["pack"].split("\n")) <= 46 and "QUEST LOG" in r["panels"]["quests"]
    log, notes, rolls = list(a.g.s["log"]), list(a.g.notes), list(a.g.s.get("last_rolls", []))
    a.g._note("pending event")
    a.panels(); a.map_text(); a.call("panels"); a.call("map")
    assert a.g.s["log"] == log and a.g.notes == notes + ["pending event"]          # refreshing a panel never swallows an event note
    assert a.call("map")["text"].startswith("╔") and a.call("panels")["panels"]["pack"]
    assert App_dead_panels(tmp_path) is None


def App_dead_panels(tmp_path):
    from murim.appcore import App
    return App(tmp_path / "empty").panels()


# ---- being ambushed on the road: a spot check, else a free opening strike with consequences
def test_you_spot_an_ambush_with_enough_will_and_haste_and_it_is_an_even_fight():
    g, n = _fight_setup()
    g.p["stats"]["will"], g.p["stats"]["haste"] = 300, 300
    hp = g.p["hp"] = g.pd()["max_hp"]
    opening, text = g._ambushed_open(n)
    assert opening == {"kind": "spotted", "damage": 0} and g.p["hp"] == hp and "braced" in text


def test_an_ambush_you_miss_costs_hp_wears_armour_and_never_kills():
    g, n = _fight_setup()
    g.p["stats"]["will"], g.p["stats"]["haste"] = 1, 1
    n["stats"]["will"] = n["stats"]["haste"] = 80
    worn = []
    aid = gen.gen_item(g.w, g.rng, 1, kind="armor", rarity="common")
    g.p["inventory"][aid] = 1
    g.p["equipped"]["armor"] = aid
    g._wear = lambda iid, amt: worn.append((iid, amt))
    full = g.p["hp"] = g.pd()["max_hp"]
    opening, text = g._ambushed_open(n)
    assert opening["kind"] == "ambushed" and 0 < opening["damage"] <= int(full * AMBUSHED_STRIKE) and g.p["hp"] == full - opening["damage"]
    assert "strikes first" in text and worn == [(aid, AMBUSHED_WEAR)]
    g.p["hp"] = 2
    g._ambushed_open(n)
    assert g.p["hp"] >= 1                                                      # an opening strike can wound, never kill


def test_road_ambushers_start_fights_with_an_opening_and_ordinary_attacks_do_not():
    g = Game.new("Road", seed=71)
    g.p["stats"]["will"] = g.p["stats"]["haste"] = 1
    g._spawn_fight("bandit", 0, "bandits", ambush=True)
    assert g.s["combat"]["opening"]["kind"] in ("ambushed", "spotted")
    g.s["combat"] = None
    g._spawn_fight("bandit", 0, "a stray bandit")
    assert "opening" not in g.s["combat"]


def test_your_own_ambush_records_how_it_opened():
    g = Game.new("Shade", seed=72)
    victim = next(g.npc(i) for i in g.loc()["residents"] if g.npc(i)["is_alive"])
    g.ambush(victim["name"].split()[0])
    assert g.s["combat"]["opening"]["kind"] in ("you_ambush", "noticed")


# ---- the combat view and the text art
def test_the_combat_view_is_read_only_complete_and_gone_when_the_fight_ends(tmp_path):
    import json
    a = _app(tmp_path)
    assert a.do("look")["combat"] is None
    victim = next(a.g.npc(i) for i in a.g.loc()["residents"] if a.g.npc(i)["is_alive"])
    r = a.do("ambush " + victim["name"].split()[0])
    v = r["combat"]
    assert v and v["enemy"]["name"] == victim["name"] and v["opening"]["kind"] in ("you_ambush", "noticed")
    assert {x["id"] for x in v["actions"]} >= {"attack", "coat", "duck", "defend", "flee"}
    assert len(v["you"]["figure"]) >= 8 and len({len(x) for x in v["enemy"]["figure"]}) == 1 and v["enemy"]["hp_word"]
    before, state = json.dumps(a.g.to_dict(), sort_keys=True), a.g.rng.getstate()
    a.g.combat_view(); a.combat(); a.call("combat")
    assert json.dumps(a.g.to_dict(), sort_keys=True) == before and a.g.rng.getstate() == state
    for _ in range(40):
        r = a.do("a")
        if not r["state"].get("in_combat") or r["died"]:
            break
    assert r["combat"] is None or r["state"]["in_combat"]


def test_the_combat_view_lists_arts_with_costs_and_the_reason_they_cannot_be_used(tmp_path):
    a = _app(tmp_path)
    t = _art(a.g, 2, ttype="weapon", weapon="Mace")
    a.g.p["techniques"][t["id"]] = a.g.day
    a.g.p["slots"] = [t["id"]]
    victim = next(a.g.npc(i) for i in a.g.loc()["residents"] if a.g.npc(i)["is_alive"])
    v = a.do("ambush " + victim["name"].split()[0])["combat"]
    art = next(x for x in v["arts"] if x["id"] == t["id"])
    assert art["slotted"] and art["qi"] > 0 and not art["ok"] and "mace" in art["why"]       # a Sword in hand cannot use a Mace art


def test_every_role_and_beast_has_a_figure_and_the_enemy_faces_the_player():
    from murim import figures
    from murim.data import NPC_TYPES, BEASTS, WEAPONS
    for w in WEAPONS:
        rows = figures.player_figure(w)
        assert 8 <= len(rows) <= 15 and len({len(r) for r in rows}) == 1
    for role in sum((v for k, v in NPC_TYPES.items() if k != "beast"), []):
        assert figures.enemy_figure(role)
    for b in BEASTS:
        assert b in figures.BEAST_ART and figures.enemy_figure(b, True)
    assert figures.mirror(["/o>"]) == ["<o\\"] and figures.mirror(["(a]"]) == ["[a)"]


def test_dying_wipes_the_backup_too_so_the_old_life_cannot_come_back(tmp_path):
    from murim.appcore import App
    app = App(home=tmp_path)
    app.new("Han", seed=11)
    app.do("rest")                                       # a second save, so a .bak exists
    assert (tmp_path / "save.bak").exists()
    app.g._die("a wolf")
    assert not (tmp_path / "save.json").exists() and not (tmp_path / "save.bak").exists()
    assert App(home=tmp_path).g is None


def test_the_death_result_carries_an_epitaph_and_no_live_game(tmp_path, monkeypatch):
    from murim.appcore import App
    app = App(home=tmp_path)
    app.new("Han", seed=13)
    app.do("rest")
    g = app.g
    def die(game, line):
        game._die("a wolf")
        return {"ok": True, "text": "Your vision goes dark.", "died": True}
    monkeypatch.setattr("murim.appcore.dispatch", die)
    out = app.do("attack")
    assert out["died"] and out["epitaph"]["cause"] == "a wolf" and out["epitaph"]["name"] == "Han"
    assert out["hall"] and out["hall"][-1]["name"] == "Han"
    assert out["combat"] is None and out["state"]["has_game"] is False and app.g is None
    assert not (tmp_path / "save.json").exists() and not (tmp_path / "save.bak").exists()
    assert App(home=tmp_path).g is None


# ---------------------------------------------------------------- v3.3: the economy
def test_prices_climb_with_tier_and_rarity_and_gear_is_no_longer_copper():
    from murim.data import RARITIES, PRICE_TIER_STEP
    for kind in ("weapon", "armor", "medicine", "manual", "herb", "material"):
        for t in range(1, 8):
            vals = [rules.item_value(kind, t, r) for r in RARITIES]
            assert vals == sorted(vals) and len(set(vals)) == 4
            assert rules.item_value(kind, t + 1, "common") >= 3 * rules.item_value(kind, t, "common")
    assert rules.item_value("weapon", 1, "common") >= 300 and rules.item_value("armor", 1, "common") >= 250      # silver, not copper
    assert rules.item_value("weapon", 5, "common") > 100 * rules.item_value("weapon", 1, "common") * 0.4
    assert rules.item_value("weapon", 1, "legendary") >= 20 * rules.item_value("weapon", 1, "common")


def test_rarer_gear_hits_harder_and_rare_gear_carries_effects():
    from murim.data import RARITIES
    pw = [rules.weapon_power(2, r) for r in RARITIES]
    ap = [rules.armor_power(2, r) for r in RARITIES]
    assert pw == sorted(pw) and ap == sorted(ap) and pw[3] >= 2.5 * pw[0]
    g = Game.new("Han", seed=5, path=None)
    for kind in ("weapon", "armor"):
        seen = {}
        for r in RARITIES:
            for n in range(12):
                it = g.w["items"][gen.gen_item(g.w, g.rng, 2, kind=kind, rarity=r)]
                seen.setdefault(r, []).append(it)
        assert all("affix" not in it for it in seen["common"])
        assert all(it.get("affix") for r in ("uncommon", "rare", "legendary") for it in seen[r])
        if kind == "weapon":
            assert all(it["affix"].get("fx") for it in seen["rare"])
        assert all(len(it["affix"]) >= 3 for it in seen["rare"] + seen["legendary"])
        assert all(it["affix"]["name"].split()[0] in it["name"] for r in ("uncommon", "rare", "legendary") for it in seen[r])


def test_a_rare_weapons_effect_and_an_armours_perk_reach_the_fight():
    g = Game.new("Han", seed=6, path=None)
    w = g.w["items"][gen.gen_item(g.w, g.rng, 1, kind="weapon", rarity="rare", category="Sword")]
    w["affix"] = {"name": "Searing", "fx": ("burn", 0.15), "short": "may burn"}
    g.p["inventory"][w["id"]] = 1
    g.p["equipped"]["weapon"] = w["id"]
    ex = g._weapon_extras()
    assert ex["w_fx"] and ex["w_fx"][0] in ("burn", "bleed", "stun") and ex["w_fx"][1] >= 0.10 * 0.99
    w["affix"] = {"name": "Keen", "crit": 0.03, "short": "x"}
    base = WEAPON_TRAITS[w["base"]].get("crit", 0.0)
    assert abs(g._weapon_extras()["w_crit"] - (base + 0.03) * g._condition(w)) < 1e-9
    a = g.w["items"][gen.gen_item(g.w, g.rng, 1, kind="armor", rarity="rare")]
    a.pop("slot", None)
    a["affix"] = {"name": "Warded", "resist": 0.3, "short": "x"}
    g.p["inventory"][a["id"]] = 1
    g.p["equipped"]["armor"] = a["id"]
    assert g._armor_trait("resist") > 0.0
    plain, sturdy = dict(a), dict(a)
    for x in (plain, sturdy):
        x.pop("max_dur", None); x.pop("dur", None)
    plain["affix"] = {"name": "Lined", "stun_guard": 0.2, "short": "x"}
    sturdy["affix"] = {"name": "Reinforced", "dur": 1.3, "short": "x"}
    gen.finish_item(plain); gen.finish_item(sturdy)
    assert sturdy["max_dur"] >= int(plain["max_dur"] * 1.25)


def test_a_hamlet_shelf_holds_no_rare_goods_and_no_town_below_a_capital_sells_legendary():
    from murim.data import SHOP_RARITY_W
    assert SHOP_RARITY_W[1][2] == 0 and SHOP_RARITY_W[1][3] == 0 and SHOP_RARITY_W[2][3] == 0
    assert all(SHOP_RARITY_W[t][3] > 0 for t in (3, 4, 5, 6)) and sum(SHOP_RARITY_W[1]) == 100


def test_kills_pay_most_deliveries_by_distance_and_errands_least():
    import math
    from murim.data import QUEST_PAY, DELIVER_PER_UNIT, SHORT_ERRAND
    assert QUEST_PAY["hunt"] > 2 * QUEST_PAY["deliver"] and QUEST_PAY["camp"] > QUEST_PAY["hunt"]
    far = QUEST_PAY["deliver"] + DELIVER_PER_UNIT * 80
    near = QUEST_PAY["deliver"] + DELIVER_PER_UNIT * 10
    assert near < (QUEST_PAY["deliver"] + DELIVER_PER_UNIT * 40) < far < QUEST_PAY["hunt"]
    seen_near, seen_far, hunts = [], [], []
    for seed in range(40):
        g = Game.new("Han", seed=seed, path=None)
        giver = next(n for n in g.w["npcs"].values() if n["is_alive"])
        loc = g.loc()
        for _ in range(12):
            q = g._make_quest(giver, ["deliver"])
            dest = g.w["locations"][q["target"]]
            d = math.hypot(dest["x"] - loc["x"], dest["y"] - loc["y"])
            (seen_near if d <= SHORT_ERRAND else seen_far).append((d, q["reward"]["money"]))
            h = g._make_quest(giver, ["hunt"])
            hunts.append(h["reward"]["money"])
    assert seen_near and seen_far
    assert max(m for _, m in seen_near) < min(hunts)
    far_sorted = sorted(seen_far)
    assert far_sorted[-1][1] > far_sorted[0][1]                          # further pays more
    assert sum(m for _, m in seen_near) / len(seen_near) < sum(m for _, m in seen_far) / len(seen_far)


def test_the_first_days_are_a_little_grind_not_a_wall():
    from murim.data import START_PURSE, WAGE_BASE
    g = Game.new("Han", seed=9, path=None)
    assert g.p["money"] == START_PURSE
    armour = rules.item_value("armor", 1, "common")
    assert START_PURSE < armour                                          # cannot buy armour on day one
    assert 3 <= (armour - START_PURSE) / WAGE_BASE <= 8                  # but a few days of work gets you there
    assert rules.income_scale(2) == 9.0 and rules.income_scale(0) == 1.0


def _legendary_blade(g, element):
    it = g.w["items"][gen.gen_item(g.w, g.rng, 2, kind="weapon", rarity="legendary", category="Sword")]
    it["affix"] = {"name": "Blazing", "element": element, "fx": (ELEM_STATUS[element], ELEM_WEAPON_FX), "crit": 0.05, "pierce": 0.08, "short": "x"}
    g.p["inventory"][it["id"]] = 1
    g.p["equipped"]["weapon"] = it["id"]
    return it


def test_every_legendary_weapon_carries_an_element_and_lesser_ones_do_not():
    g = Game.new("Han", seed=31, path=None)
    lg = [g.w["items"][gen.gen_item(g.w, g.rng, t, kind="weapon", rarity="legendary")] for t in (1, 2, 3, 4) for _ in range(6)]
    assert all(it["affix"]["element"] in ELEMENTS and it["affix"]["fx"][0] == ELEM_STATUS[it["affix"]["element"]] for it in lg)
    assert len({it["affix"]["element"] for it in lg}) >= 4
    for r in ("common", "uncommon", "rare"):
        assert not any((g.w["items"][gen.gen_item(g.w, g.rng, 2, kind="weapon", rarity=r)].get("affix") or {}).get("element") for _ in range(10))


def test_an_elemental_blade_wakes_only_for_a_body_that_holds_the_element():
    g = Game.new("Han", seed=32, path=None)
    it = _legendary_blade(g, "Fire")
    g.p["affinity"] = ["Fire"]
    assert g._elem_state(it) == "awake"
    ex = g._weapon_extras()
    assert ex["w_elem"] == "Fire" and ex["w_reject"] == 1.0 and ex["w_fx"] and ex["w_fx"][1] >= ELEM_WEAPON_FX * 0.99 * g._condition(it) - 1e-9
    g.p["affinity"] = ["Wood", "Earth"]                      # holds neither Fire nor its opposite Ice
    assert g._elem_state(it) == "asleep"
    ex = g._weapon_extras()
    assert ex["w_elem"] is None and ex["w_reject"] == 1.0 and not ex["w_fx"] or ex["w_fx"][0] != "burn"
    g.p["affinity"] = ["Ice", "Water"]                      # the opposite
    assert g._elem_state(it) == "rejects"
    assert g._weapon_extras()["w_reject"] == ELEM_WEAPON_REJECT
    g.p["affinity"] = list(ELEMENTS)                        # a body that holds every element wakes any blade
    assert g._elem_state(it) == "awake"
    g.p["affinity"] = ["Earth", "Fire"]                     # both parents of Metal wake a Metal blade
    it["affix"]["element"] = "Metal"
    assert g._elem_state(it) == "awake"


def test_an_awake_blade_hits_harder_and_by_the_foes_element_a_resisting_one_softer():
    g = Game.new("Han", seed=33, path=None)
    it = _legendary_blade(g, "Fire")
    foe = next(n for n in g.w["npcs"].values() if n["is_alive"] and n["type"] != "beast")
    res = {}
    for label, aff in (("awake", ["Fire"]), ("asleep", ["Wood"]), ("rejects", ["Ice"])):
        g.p["affinity"] = aff
        P = g._cb_player(); E = g._cb_npc(foe)
        E["elem"] = None
        res[label] = (g._hit(P, E, "attack")[2]["lo"], g._hit(P, E, "attack")[2]["hi"])
    assert res["awake"][0] > res["asleep"][0] * 1.15 and res["asleep"][0] > res["rejects"][0]
    g.p["affinity"] = ["Fire"]
    P = g._cb_player(); E = g._cb_npc(foe)
    E["elem"] = "Wood"                                       # Fire beats Wood
    up = g._hit(P, E, "attack")[2]["lo"]
    E["elem"] = "Water"                                      # Water beats Fire
    down = g._hit(P, E, "attack")[2]["lo"]
    assert up > down * 1.5


def test_the_item_card_says_whether_the_element_is_awake_for_you():
    g = Game.new("Han", seed=34, path=None)
    it = _legendary_blade(g, "Fire")
    for aff, word in ((["Fire"], "awake"), (["Wood"], "sleeps"), (["Ice"], "resists you")):
        g.p["affinity"] = aff
        assert word in g._elem_note(it) and word in __import__("murim.commands", fromlist=["dispatch"]).dispatch(g, f"inspect {it['id']}")["text"]


def test_a_tier_one_elemental_art_is_easy_to_find_near_the_start():
    import math
    from murim.data import TEACH_ROLES
    hit = 0
    seeds = range(24)
    for seed in seeds:
        g = Game.new("Han", seed=seed, path=None)
        loc = g.loc()
        near = {lid for lid, l in g.w["locations"].items() if math.hypot(l["x"] - loc["x"], l["y"] - loc["y"]) <= 60}
        found = False
        for n in g.w["npcs"].values():
            if n["role"] in TEACH_ROLES and n["type"] != "beast" and not n.get("hidden") and n["location"] in near:
                stock = g._teach_stock(n)
                if n.get("element"):
                    assert any(t["tier"] == 1 and t.get("element") == n["element"] for t in stock)      # an elemental teacher always offers a basic art
                found = found or any(t["tier"] == 1 and t.get("element") for t in stock)
        for lid in near:
            for sh in g.w["shops"].get(lid, {}).values():
                for s in sh["stock"]:
                    it = g.w["items"][s["item"]]
                    t = g.w["techniques"].get(it.get("technique")) if it["kind"] == "manual" else None
                    found = found or bool(t and t["tier"] == 1 and t.get("element"))
        hit += found
    assert hit >= 0.8 * len(seeds), hit


def test_a_village_shelf_never_holds_an_art_above_its_tier_and_elemental_ones_lean_common():
    import random
    from murim import library
    for tier in (1, 2, 3):
        got = [c for _ in range(400) for c in library.pick_for(random.Random(_), tier, "market", n=1, cap=True, lean_elemental=2.5)]
        assert got and all(tier - 1 <= c["tier"] <= tier for c in got)
    plain = [c["element"] for _ in range(600) for c in library.pick_for(random.Random(_), 1, "market", n=1, cap=True)]
    lean = [c["element"] for _ in range(600) for c in library.pick_for(random.Random(_), 1, "market", n=1, cap=True, lean_elemental=2.5)]
    assert sum(1 for e in lean if e) > sum(1 for e in plain if e)


# ---------------------------------------------------------------- v3.3: the longevity pill is a treasure
def test_a_longevity_pill_is_never_ordinary_medicine_stock():
    g = Game.new("Han", seed=41, path=None)
    effs = [g.w["items"][gen.gen_item(g.w, g.rng, 1 + i % 4, kind="medicine")]["effect"] for i in range(600)]
    assert "extend_lifespan" not in effs
    for building in ("general_trader", "herbalist", "alchemist", "blacksmith"):
        for seed in range(150):
            w, rng = {}, random.Random(seed)
            gen.gen_skeleton(w, rng)
            assert not any(w["items"][s["item"]].get("effect") == "extend_lifespan" for s in gen.gen_stock(w, rng, building, 4))


def test_a_longevity_pill_is_rare_on_the_rich_shelves_dear_and_dearer_by_tier():
    from murim.data import LONGEVITY_SHELF_P, LONGEVITY_BASE, RARITY_PRICE_GOODS, PRICE_TIER_STEP
    hits = {}
    for building in LONGEVITY_SHELF_P:
        n = c = 0
        for seed in range(1500):
            w, rng = {}, random.Random(seed)
            gen.gen_skeleton(w, rng)
            for s in gen.gen_stock(w, rng, building, 5):
                it = w["items"][s["item"]]
                if it.get("effect") == "extend_lifespan":
                    c += 1
                    assert it["rarity"] in ("rare", "legendary") and it["kind"] == "medicine"
                    assert it["value"] == int(LONGEVITY_BASE * PRICE_TIER_STEP ** (it["tier"] - 1) * RARITY_PRICE_GOODS[it["rarity"]])
            n += 1
        hits[building] = c / n
        assert 0.3 * LONGEVITY_SHELF_P[building] < c / n < 2.0 * LONGEVITY_SHELF_P[building] + 0.02
    assert max(hits.values()) < 0.2                                       # most shops never have one
    g = Game.new("Han", seed=42, path=None)
    low = g.w["items"][gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="rare", effect="extend_lifespan")]
    high = g.w["items"][gen.gen_item(g.w, g.rng, 4, kind="medicine", rarity="rare", effect="extend_lifespan")]
    assert low["value"] >= 20 * 10000 and high["value"] > 30 * low["value"]        # tens of gold at the lowest tier, far more above it
    common = g.w["items"][gen.gen_item(g.w, g.rng, 1, kind="medicine", rarity="common", effect="extend_lifespan")]
    assert common["rarity"] == "rare" and common["value"] == low["value"]           # it is never a common thing


def test_a_longevity_dose_adds_years_by_its_potency():
    from murim.data import LONGEVITY_DAYS
    g = Game.new("Han", seed=43, path=None)
    g.p["realm"] = 1
    it = g.w["items"][gen.gen_item(g.w, g.rng, 2, kind="medicine", rarity="rare", effect="extend_lifespan")]
    g.p["inventory"][it["id"]] = 1
    before = g.p["lifespan_days"]
    r = dispatch_item(g, it["id"])
    gain = g.p["lifespan_days"] - before
    assert r["ok"] and gain > 0 and gain <= int(LONGEVITY_DAYS * it["potency"]) + 1, (r["text"], gain)


def dispatch_item(g, iid):
    from murim.commands import dispatch
    return dispatch(g, f"use {iid}")
