"""Fog-of-war map: only places you have heard of (?) or visited are drawn."""
import math
from .data import *
from . import rules

COLS, ROWS = 40, 12
BEARING = ["E", "SE", "S", "SW", "W", "NW", "N", "NE"]


def bearing(a, b):
    ang = math.degrees(math.atan2(b["y"] - a["y"], b["x"] - a["x"])) % 360   # y grows southward
    return BEARING[int(((ang + 22.5) % 360) // 45)]


def render(game) -> str:
    w, p = game.w, game.p
    known = [w["locations"][i] for i in p["known"]]
    here = w["locations"][p["loc"]]
    xs = [l["x"] for l in known] + [here["x"]]
    ys = [l["y"] for l in known] + [here["y"]]
    minx, maxx, miny, maxy = min(xs) - 6, max(xs) + 6, min(ys) - 6, max(ys) + 6
    s = max((maxx - minx) / COLS, (maxy - miny) / (ROWS * 2), 1.0)
    grid = [[" "] * COLS for _ in range(ROWS)]

    def cell(l):
        return (min(ROWS - 1, int((l["y"] - miny) / (2 * s))), min(COLS - 1, int((l["x"] - minx) / s)))

    for a, b in w["roads"]:
        if a in p["known"] and b in p["known"]:
            la, lb = w["locations"][a], w["locations"][b]
            (r0, c0), (r1, c1) = cell(la), cell(lb)
            steps = max(abs(r1 - r0), abs(c1 - c0), 1)
            for i in range(1, steps):
                r, c = r0 + (r1 - r0) * i // steps, c0 + (c1 - c0) * i // steps
                if grid[r][c] == " ":
                    grid[r][c] = "·"
    for l in known:
        r, c = cell(l)
        grid[r][c] = TIER_SYMBOL[l["tier"]] if l["id"] in p["visited"] else "?"
    r, c = cell(here)
    grid[r][c] = "@"
    key = "@ you  ? rumored  x wilds  · o O ◉ ★ ▲ = hamlet village town city capital seat"
    near = []
    for l in sorted(known, key=lambda l: gen_dist(here, l)):
        if l["id"] == here["id"]:
            continue
        tag = (TIERS[l["tier"]]["name"] if l["tier"] else l["kind"]) if l["id"] in p["visited"] else "unexplored"
        sid = l.get("sect_seat")
        extra = f" — seat of {w['sects'][sid]['name']}" if sid and sid in w["sects"] else ""
        near.append(f"{TIER_SYMBOL[l['tier']] if l['id'] in p['visited'] else '?'} {l['name']} ({tag}): {gen_dist(here, l):.0f} km {bearing(here, l)}{extra}")
    sections = [(None, ["".join(row) for row in grid]), ("KEY", rules.wrap(key, COLS))]
    if near:
        sections.append(("NEARBY", near[:6]))
    return rules.window([("MAP", f"({here['x']:.0f}, {here['y']:.0f})"), f"You are at {here['name']}"], sections, width=COLS + 4)


def gen_dist(a, b):
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])
