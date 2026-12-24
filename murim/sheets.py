"""Sheet contracts.

Every generated thing (npc, location, item, sect, quest) is a plain dict that must satisfy a
schema. The engine fills every number; an AI (or the offline name tables) may only fill the
AI_FIELDS (free text). Anything that fails validation is rejected.
"""
import re
from .data import *

AI_FIELDS = {"name": 40, "description": 240, "title": 40, "story": 400}
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def clean_text(s, maxlen: int) -> str:
    s = _CTRL.sub(" ", str(s))
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        raise ValueError("empty text")
    return s[:maxlen]


def apply_flavor(sheet: dict, fields: dict) -> dict:
    """Let an AI rewrite ONLY the text fields of an existing sheet."""
    for k, v in fields.items():
        if k not in AI_FIELDS or k not in sheet:
            raise ValueError(f"field '{k}' is engine-owned or unknown")
        sheet[k] = clean_text(v, AI_FIELDS[k])
    return sheet


def _is(t):
    return lambda v: isinstance(v, t) and not isinstance(v, bool) if t in (int, float) else isinstance(v, t)


def _opt(t):
    return lambda v: v is None or isinstance(v, t)


def _in(seq):
    return lambda v: v in seq


SCHEMAS = {
    "item": {"id": _is(str), "kind": _in(ITEM_KINDS), "name": _is(str), "description": _is(str),
             "tier": lambda v: isinstance(v, int) and 1 <= v <= 8, "rarity": _in(RARITIES),
             "weight": _is((int, float)), "value": _is(int), "req_realm": _is(int), "req_stats": _is(dict)},
    "npc": {"id": _is(str), "name": _is(str), "type": _in(NPC_TYPES), "role": _in(ROLE_TYPE),
            "allegiance": _in(ALLEGIANCES), "sect": _opt(str), "realm": lambda v: isinstance(v, int) and 0 <= v < len(REALMS),
            "layer": lambda v: isinstance(v, int) and 0 <= v <= 3, "stats": lambda v: isinstance(v, dict) and set(v) == set(STATS),
            "inner_qi": _is((int, float)), "style": _in(STYLES), "element": lambda v: v is None or v in ELEMENTS,
            "weapon": _in(WEAPONS), "leanings": lambda v: isinstance(v, dict) and set(v) == set(LEANING_KEYS),
            "affinity": _is(int), "is_alive": _is(bool), "is_hostile": _is(bool), "has_blacklisted_player": _is(bool),
            "location": _is(str), "building": _opt(str), "birth_day": _is(int), "lifespan_days": _is(int),
            "hp": _is(int), "notable": _is(bool)},
    "location": {"id": _is(str), "name": _is(str), "tier": lambda v: isinstance(v, int) and 0 <= v <= 6,
                 "kind": _is(str), "x": _is((int, float)), "y": _is((int, float)), "allegiance": _in(ALLEGIANCES),
                 "generated": _is(bool), "buildings": _is(list), "residents": _is(list), "danger": _is(int)},
    "sect": {"id": _is(str), "name": _is(str), "allegiance": _in(SECT_ALLEGIANCES), "hq": _is(str),
             "leader": _is(str), "strength": _is(int), "relations": _is(dict)},
    "technique": {"id": _is(str), "name": _is(str), "tier": lambda v: isinstance(v, int) and 1 <= v <= 8, "rarity": _in(RARITIES),
                  "ttype": _in(TECH_TYPES), "element": lambda v: v is None or v in ELEMENTS, "weapon": lambda v: v is None or v in WEAPONS,
                  "power_mult": _is((int, float)), "cost_mult": _is((int, float)), "learn_days": _is(int), "forbidden": _is(bool),
                  "align": _in(("orthodox", "unorthodox", "demonic")),
                  "scales": _is(dict), "cooldown": _is(int), "effects": _is(list),
                  "needs": _is(dict), "windup": lambda v: isinstance(v, int) and 0 <= v <= 2, "area": _in(("single", "sweep"))},
    "group": {"id": _is(str), "kind": _in(("gang", "camp", "hunters")), "name": _is(str), "leader": _is(str),
              "members": _is(list), "loc": _is(str)},
    "quest": {"id": _is(str), "kind": _is(str), "giver": _is(str), "objectives": _is(list),
              "deadline_day": _is(int), "reward": _is(dict), "state": _is(str), "story": _is(str)},
}


def validate(kind: str, sheet: dict) -> list:
    errs = []
    for key, check in SCHEMAS[kind].items():
        if key not in sheet:
            errs.append(f"{kind}: missing '{key}'")
        else:
            try:
                ok = check(sheet[key])
            except Exception:
                ok = False
            if not ok:
                errs.append(f"{kind}.{key}: bad value {sheet[key]!r}")
    return errs


def require_valid(kind: str, sheet: dict) -> dict:
    errs = validate(kind, sheet)
    if errs:
        raise ValueError("; ".join(errs))
    return sheet
