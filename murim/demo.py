"""A ready-made test character for trying fights and arts without playing up to them: a Fire-bodied prodigy at the
Spirit Awakening realm with a Spirit/Haste build, three fire arts, and a feud with a demonic sect whose hunters
are already waiting at the start. `python -m murim.play demo`."""
import random

from . import gen, rules
from .data import *

DEMO_SEED = 2024


def make_demo(name="Han Seol", path=None, seed=DEMO_SEED, hard=False):
    from .game import Game
    g = Game.new(name, seed=seed, path=path)
    p = g.p
    con = next(k for k, c in CONSTITUTIONS.items() if c.get("special") and c["elem"] == "Fire")
    p.update(con=con, affinity=["Fire"], element="Fire", realm=3, layer=1, inner_qi=60.0, money=400)
    cap, single = rules.pool_cap(3, 1), rules.stat_cap(3, 1)
    st = {k: 0.0 for k in STATS}
    st["spirit"] = st["haste"] = float(single)
    left = cap - sum(st.values())
    for k, share in (("will", .3), ("poise", .25), ("fortitude", .25), ("might", .2)):
        st[k] = min(float(single), left * share)
    p["stats"] = {k: round(v, 1) for k, v in st.items()}
    rng = random.Random(seed)
    for tier, ttype, rarity in ((4, "strike", "rare"), (3, "movement", "uncommon"), (3, "support", "uncommon")):
        tid = gen.gen_technique(g.w, rng, tier, rarity, ttype=ttype, element="Fire")
        p["techniques"][tid] = 0.4
        p["slots"].append(tid)
    d = g.pd()
    p["hp"], p["qi"] = d["max_hp"], d["max_qi"]
    feud = next(s for s in g.w["sects"].values() if s["allegiance"] == "Demonic")
    p["sect_aff"][feud["id"]] = -80
    gid = gen.gen_group(g.w, g.rng, p["loc"], "Demonic", 3, 2 if hard else 1, kind="hunters", temp=True, now_day=g.day, role="disciple",
                        leader_role="disciple", sect=feud["id"], title=f"{feud['name'].split()[0]} Hunter")
    g.w["groups"][gid]["name"] = f"hunters of the {feud['name']}"
    for i in g.w["groups"][gid]["members"]:
        g.w["npcs"][i]["is_hostile"] = True
    g.save()
    return g


def demo_intro(g):
    p = g.p
    feud = next(s for s in g.w["sects"].values() if p["sect_aff"].get(s["id"], 0) <= -80)
    arts = ", ".join(g.w["techniques"][t]["name"] for t in p["slots"])
    return (g.intro() + f"\n[test scenario] The character is already of the {REALMS[p['realm']]} realm, Spirit and Haste heavy, with these arts slotted: {arts}. "
            f"The {feud['name']} is hunting this body and three of its disciples stand nearby, hostile. Tell it as story; let the player fight them.")
