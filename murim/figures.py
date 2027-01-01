"""Shaded block-art figures for the combat window.

Every sprite is a small pixel grid; one pixel is drawn as two characters so it is roughly square.
Shades, lightest to darkest:  l=░  a=▒  b=▓  c=█   (a dot is empty).
You and the people are drawn facing right (an enemy is flipped to face you); beasts are drawn facing left.

``player_figure(weapon_category)`` and ``enemy_figure(role, is_beast)`` return a list of equal-width lines."""

SHADE = {".": " ", "l": "░", "a": "▒", "b": "▓", "c": "█"}
W, H = 20, 15                                   # every human sprite sits on this canvas


def _grid(rows, w=W):
    return [list(r.ljust(w, ".")[:w]) for r in rows]


def _blank(w=W, h=H):
    return [["."] * w for _ in range(h)]


def _paste(canvas, rows, x, y):
    for j, r in enumerate(rows):
        for i, ch in enumerate(r):
            if ch != "." and 0 <= y + j < len(canvas) and 0 <= x + i < len(canvas[0]):
                canvas[y + j][x + i] = ch


# ---- heads (drawn at x=5, y=0), five rows
HEADS = {
    "plain":  ["..bbb.", ".bbbbb", ".baaab", ".baacb", "..bab."],
    "bandit": ["..bbb.", ".bcccb", ".baaab", ".baacb", "..bab."],
    "hood":   ["..ccc.", ".cccbc", ".cbaac", ".cbcac", "..ccc."],
    "helm":   ["..bcb.", ".bccbb", ".baaab", ".baacb", "..bab."],
    "bald":   ["..aaa.", ".aaaaa", ".baaab", ".baacb", "..bab."],
    "elder":  ["..lll.", ".lllll", ".baaab", ".baacb", "..lbl."],
}
# ---- bodies (x=3, y=5), ten rows: shoulders, torso, belt, legs, boots
BODIES = {
    "plain":  ["..bbccbb..", ".bbbbbbbb.", ".bbabbabb.", ".ab.bbb.ba", ".ab.bbb.ba", "...bcccb..", "...bbbbb..", "...bb.bb..", "...bb.bb..", "..ccc.ccc."],
    "light":  ["..bbaabb..", ".bbaaaabb.", ".bbabbabb.", ".ab.bbb.ba", ".ab.bab.ba", "...bcccb..", "...bbbbb..", "...bb.bb..", "...bb.bb..", "..ccc.ccc."],
    "armor":  ["..bccccb..", ".bccbbccb.", ".bcbbbbcb.", ".ac.bbb.ca", ".ac.bcb.ca", "...bcccb..", "...bbbbb..", "...bc.cb..", "...bc.cb..", "..ccc.ccc."],
    "robe":   ["..bbaabb..", ".bbbaabbb.", ".bbbbbbbb.", ".abbbbbbba", ".abbbbbbba", "..bbbcbbb.", "..bbbbbbb.", "..bbbbbbb.", "..bbbbbbb.", "..ccccccc."],
    "rags":   ["..aabbaa..", ".aabaabaa.", ".aabbbbaa.", ".aa.aaa.aa", ".aa.aaa.aa", "...abbba..", "...aaaaa..", "...aa.aa..", "...aa.aa..", "..bbb.bbb."],
}
# ---- weapons, pasted to the right of the body (x, y, rows). The hand is at about x=13, y=8.
WEAPONS = {
    "Fists":  [],
    "Sword":  [(12, 1, ["..a", "..a", "..a", "..a", "..a", "..a", ".bbb", "..c"])[0:2] if False else (12, 1, ["..l", "..a", "..a", "..a", "..a", "..a", "..a", ".bcb", "..c"])],
    "Blade":  [(12, 2, ["..aa", "..aaa", "..aa.", "..aa.", "..aa.", "..aa.", ".bcb.", "..c.."])],
    "Dagger": [(12, 6, ["..a", "..a", ".bcb", "..c"])],
    "Mace":   [(11, 1, [".bbb", "bbbbb", "bbbbb", ".bbb.", "..c..", "..c..", "..c..", "..c..", "..c.."])],
    "Spear":  [(13, 0, ["l", "a", "a", "a", "a", "a", "a", "a", "b", "b", "b", "b", "b"])],
    "Staff":  [(13, 0, ["c", "c", "c", "c", "c", "c", "c", "c", "c", "c", "c", "c", "c"])],
}
# ---- people, by what they do: (head, body, weapon)
PLAYER_BUILD = ("plain", "light")
HUMANS = {
    "bandit":    ("bandit", "rags", "Blade"),
    "assassin":  ("hood", "light", "Dagger"),
    "swordsman": ("plain", "plain", "Sword"),
    "disciple":  ("plain", "light", "Staff"),
    "elder":     ("elder", "robe", "Staff"),
    "guard":     ("helm", "armor", "Spear"),
    "commoner":  ("bald", "rags", "Fists"),
}
ROLE_ART = {
    "bandit": "bandit", "smuggler": "bandit", "mercenary": "swordsman", "assassin": "assassin",
    "wandering swordsman": "swordsman", "disciple": "disciple", "instructor": "disciple", "elder": "elder", "hidden master": "elder",
    "magistrate": "elder", "guard": "guard", "guard captain": "guard",
}


def _human(head, body, weapon):
    c = _blank()
    _paste(c, BODIES[body], 3, 5)
    _paste(c, HEADS[head], 5, 0)
    for x, y, rows in WEAPONS.get(weapon, []):
        _paste(c, rows, x, y)
    return ["".join(r) for r in c]


# ---- beasts (drawn facing LEFT, the way they face you), 22 wide
BEAST_ART = {
    "wolf": [
        "bb..................bb",
        "bbb................bbb",
        "bcbb..............bbb.",
        ".bbbbbbbbbbbbbbbbbbbb.",
        ".abbcbbbbbbbbbbbbbbbb.",
        "aabbbbabbbbbbbbbbbbbbb",
        ".cbbaabbbbbbbbbbbbbb.b",
        "..bbaabbbbbbbbbbbbbb..",
        "...bb.bb......bb.bb...",
        "...bb.bb......bb.bb...",
        "..cc..cc.....cc..cc...",
    ],
    "boar": [
        "..........bbbb........",
        "....bbbbbbbbbbbbb.....",
        "..bbbbbbcbbbbbbbbbb...",
        "aabcbbbbbbbbbbbbbbbbb.",
        "aaabbbbbbbbbbbbbbbbbbb",
        ".cabbbbbbbbbbbbbbbbbb.",
        "..bbbbbbbbbbbbbbbbbb..",
        "...bb.bb.....bb.bb....",
        "...bb.bb.....bb.bb....",
        "..cc..cc....cc..cc....",
    ],
    "tiger": [
        "..bb......bb..........",
        "..bbbbbbbbbb..........",
        ".bcbabbbbbbbbbbbbbbb..",
        ".baabbcbbcbbcbbbbbbbbb",
        ".aabbbbbbbbbbbbbbbbb.b",
        "..aabbcbbcbbcbbbbbbbb.",
        "...bbbbbbbbbbbbbbbb...",
        "...bb.bb.....bb.bb....",
        "...bb.bb.....bb.bb....",
        "..cc..cc....cc..cc....",
    ],
    "wildcat": [
        "..bb.bb...............",
        "..bbbbb...............",
        ".bcabbbbbbbbbbbbb.....",
        ".baabbbbbbbbbbbbbbb...",
        "..abbbbbbbbbbbbbbbbb.b",
        "...bbbbbbbbbbbbbbb.bb.",
        "...bb.bb......bb.bb...",
        "..cc..cc.....cc..cc...",
    ],
    "serpent": [
        "..bbbb................",
        ".bcabbb...............",
        ".baabbbb..............",
        "..abbbbbbbbb..........",
        "....bbbbbbbbbb........",
        "..........bbbbbb......",
        ".....bbbbbbbbbbbb.....",
        "...bbbbbb.............",
        "..bbbb................",
        "...bbbbbbbbbb.........",
        ".........bbbbbbbb.bb..",
    ],
    "bear": [
        "..bbb...bb............",
        ".bbbbb.bbbbb..........",
        ".bcabbbbbbbbbbbbbbb...",
        ".baabbbbbbbbbbbbbbbbb.",
        "..abbbbbbbbbbbbbbbbbb.",
        "..bbbbbbbbbbbbbbbbbbb.",
        "..bbbbbbbbbbbbbbbbbb..",
        "..bbb..bbb...bbb.bbb..",
        "..bbb..bbb...bbb.bbb..",
        ".ccc..ccc...ccc.ccc...",
    ],
    "spirit fox": [
        ".bb.bb.............l..",
        ".bbbbb............lal.",
        "bcabbbbbbbbbbbb..lalal",
        "baabbbbbbbbbbbbblalala",
        ".abbbbbbbbbbbbbb.lalal",
        "..bbbbbbbbbbbbb..lalal",
        "...bb.bb....bb.bb.lal.",
        "..cc..cc....cc..cc.l..",
    ],
    "thunder hawk": [
        "..........bb..........",
        ".....bbb.bbbb..bbb....",
        "..bbbbbbbbbbbbbbbbbb..",
        ".bbbbbbbbbbbbbbbbbbbbb",
        "abcbbbbbbbbbbbbbbbbbb.",
        "aabbbbbbbbbbbbbbbbbb..",
        "..bbb..bbbbbbbb..bbb..",
        "..aaa....bbb.....aaa..",
        "..........cc..........",
    ],
}
GENERIC_BEAST = BEAST_ART["wolf"]

_SWAP = str.maketrans("/\\()<>[]{}", "\\/)(><][}{")


def mirror(rows):
    return [r[::-1].translate(_SWAP) for r in rows]


def _render(rows, flip=False):
    w = max(len(r) for r in rows)
    out = []
    for r in rows:
        r = r.ljust(w, ".")
        if flip:
            r = r[::-1]
        out.append("".join(SHADE[ch] * 2 for ch in r).rstrip() if False else "".join(SHADE[ch] * 2 for ch in r))
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


def player_figure(weapon_category="Fists"):
    w = weapon_category if weapon_category in WEAPONS else "Fists"
    return _render(_human(PLAYER_BUILD[0], PLAYER_BUILD[1], w))


def enemy_figure(role, is_beast=False):
    if is_beast:
        return _render(BEAST_ART.get(role, GENERIC_BEAST))
    head, body, weapon = HUMANS[ROLE_ART.get(role, "commoner")]
    return _render(_human(head, body, weapon), flip=True)
