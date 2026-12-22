"""Karma pipeline tables. Python rolls the severity; the narrator may only pick among whitelisted effects."""

BANDS = [  # (lo, hi, name, whitelisted effect ids)
    (-10, -9, "heavenly tribulation", ["tribulation"]),
    (-8, -6, "calamity", ["bounty_hunter", "big_loss", "injury", "deviation_spike"]),
    (-5, -3, "misfortune", ["ambush_bandits", "lose_silver", "injury", "deviation_small", "lose_item_random"]),
    (-2, -1, "setback", ["lose_silver_small", "lose_hp_small", "lose_item_random"]),
    (0, 0, "quiet days", []),
    (1, 2, "small favor", ["gain_silver", "gain_herb", "stat_xp"]),
    (3, 5, "boon", ["gain_medicine", "stat_xp_big", "gain_qi", "deviation_cure"]),
    (6, 8, "fortune", ["meter_big", "gain_qi_big", "gain_rare_item", "lifespan_small"]),
    (9, 10, "heavenly miracle", ["miracle"]),
]


def band_of(sev: int):
    for lo, hi, name, eff in BANDS:
        if lo <= sev <= hi:
            return name, list(eff)
    raise ValueError(sev)


def roll_severity(rng, major: bool, destiny: int = 10) -> int:
    def once():
        if major:
            if rng.random() < 0.30:                      # extreme catastrophes or blessings
                return rng.choice([-1, 1]) * rng.choices([6, 7, 8, 9, 10], [30, 25, 20, 15, 10])[0]
            return rng.choices(range(-5, 6), [3, 4, 6, 8, 10, 10, 10, 8, 6, 4, 3])[0]
        if rng.random() < 0.02:                          # rare spike out of the safe cluster
            return rng.choice([-1, 1]) * rng.randint(5, 10)
        return rng.choices(range(-4, 5), [2, 3, 5, 8, 36, 8, 5, 3, 2])[0]      # half of the small rolls are quiet days

    s = once()
    if destiny >= 15 and rng.random() < 0.3:             # fortune favours the lucky: reroll, keep better
        s = max(s, once())
    elif destiny <= 5 and rng.random() < 0.3:
        s = min(s, once())
    return s


def tribulation_chance_modifier(realm: int) -> float:
    return 0.1 * max(0, realm - 2)
