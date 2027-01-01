"""Text art for the combat window. You are drawn facing right. People are drawn facing right and mirrored; beasts are drawn facing left.

``player_figure(weapon_category)`` and ``enemy_figure(role, is_beast)`` return a list of equal-width lines."""

# ---- you, by what is in your hand
PLAYER = {
    "Fists": r"""
  \O/
   |
  /|\
  / \
 _/ \_
""",
    "Sword": r"""
   O
  /|\
   |+======-
  / \
 _/ \_
""",
    "Blade": r"""
   O
  /|\
   |+=====)
  / \
 _/ \_
""",
    "Dagger": r"""
   O
  /|\
   |+-'
  / \
 _/ \_
""",
    "Mace": r"""
   O
  /|\   @
   |+===#
  / \
 _/ \_
""",
}

# ---- people, by what they do
HUMANS = {
    "bandit": r"""
   ,O,
  /|X\
   |+=[
  / \
 _/ \_
""",
    "assassin": r"""
   O>
  /|\
   |+-'
  / \
  _| |_
""",
    "swordsman": r"""
   O
  /|\
   |+=====-
  / \
 _/ \_
""",
    "disciple": r"""
   O
  /|\  |
   |+--|
  /_\  |
 /___\
""",
    "elder": r"""
   O"
  /|\
 /_|_\
 /___\
 |___|
""",
    "guard": r"""
   O   ^
  /|\  |
   |+--|
  / \  |
 _/ \_ |
""",
    "commoner": r"""
   O
  /|\
   |
  / \
 _/ \_
""",
}
ROLE_ART = {
    "bandit": "bandit", "smuggler": "bandit", "mercenary": "swordsman", "assassin": "assassin",
    "wandering swordsman": "swordsman", "disciple": "disciple", "instructor": "disciple", "elder": "elder", "hidden master": "elder",
    "magistrate": "elder", "guard": "guard", "guard captain": "guard",
}

# ---- beasts (drawn facing LEFT, the way they face you, so they are never mirrored)
BEAST_ART = {
    "wolf": r"""
 |\      _/|
 | \____/  |
<o         |\~
 \_    ___ )
  |_|_|  |_|
""",
    "boar": r"""
  __    __
 /  \__/  \
<o  _____  \
 \_/ | | \_/
   |_| |_|
""",
    "tiger": r"""
  /\___/\
 ( o   o )___
  \ =w= /    \~
   |||_____|||
   /_/     \_\
""",
    "wildcat": r"""
 /\_/\
( o.o )____
 > ^ <     \_
 /|_____|\__/
/_/     \_\
""",
    "serpent": r"""
  __
 /o \___
 \__    \
    \__  \
      \__/~
""",
    "bear": r"""
 (\_/)
 ( o o)_____
  \_^_/     \
  /|          |
 /_|__|___|__/
""",
    "spirit fox": r"""
 /\  /\
( o.o  )~~~~
 \_^_/  ~~~
 /| |\ ~~
/_| |_\
""",
    "thunder hawk": r"""
  /\   /
<o_\__/___
    \  /
     \/
     ^^
""",
}
GENERIC_BEAST = BEAST_ART["wolf"]

_SWAP = str.maketrans("/\\()<>[]{}", "\\/)(><][}{")


def _lines(art):
    rows = art.strip("\n").split("\n")
    w = max(len(r) for r in rows)
    return [r.ljust(w) for r in rows]


def mirror(rows):
    return [r[::-1].translate(_SWAP) for r in rows]


def player_figure(weapon_category="Fists"):
    return _lines(PLAYER.get(weapon_category, PLAYER["Fists"]))


def enemy_figure(role, is_beast=False):
    if is_beast:
        return _lines(BEAST_ART.get(role, GENERIC_BEAST))
    return mirror(_lines(HUMANS[ROLE_ART.get(role, "commoner")]))
