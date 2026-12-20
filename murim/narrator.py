"""The engine writes plain template text. In chatbot play the chatbot is the real narrator and
re-voices these facts; nothing here may change a number."""
EVENT_TEXT = {
    "heavenly tribulation": ["The sky splits. Lightning the colour of old bronze hunts you across the ridge, and every meridian screams.",
                             "A heavenly tribulation descends without warning; the world narrows to pain and thunder."],
    "calamity": ["Disaster finds you: a night of blood and ruin that you barely walk away from.",
                 "Fortune turns viciously; what happens next will be remembered for years."],
    "misfortune": ["Trouble stalks the road, and today it caught up with you.",
                   "A bad omen proves true: things go wrong, one after another."],
    "setback": ["A petty misfortune: a lost purse-string, a twisted ankle, a sour morning.",
                "Little things go wrong, as they do."],
    "quiet days": ["The days pass without incident."],
    "small favor": ["A small kindness from the heavens: a lucky find, a friendly word.",
                    "The road is generous today."],
    "boon": ["A genuine stroke of luck. For a moment the world seems to lean in your favour.",
             "Something in the air aligns; you feel the benefit down to your bones."],
    "fortune": ["A rare opportunity opens before you, the sort cultivators write poems about.",
                "The heavens smile. Few ever receive such a gift."],
    "heavenly miracle": ["Clouds part on a light older than the sect histories. A heavenly miracle, and you stand inside it.",
                         "Everything stops. Then the world pours its blessing into you."],
}
REPLIES = {
    "Hostile": ["{n} spits. \"Get out of my sight.\"", "{n} reaches for a weapon. \"You have a nerve.\""],
    "Wary": ["{n} watches you carefully. \"Say what you came to say.\"", "\"I know your type,\" says {n}, not warmly."],
    "Neutral": ["{n} nods. \"Traveller. What do you need?\"", "\"Yes?\" says {n}."],
    "Friendly": ["{n} smiles. \"Good to see you again. How can I help?\"", "\"Come in, come in,\" says {n}."],
    "Trusted": ["{n} lowers their voice. \"For you? Of course. Ask.\""],
    "Sworn": ["{n} clasps your arm. \"Brother, whatever you need.\""],
}


class MockNarrator:
    name = "mock"

    def event(self, band, severity, facts, rng):
        return rng.choice(EVENT_TEXT[band]) + (" (" + "; ".join(facts) + ")" if facts else "")

    def pick_effect(self, payload, allowed, rng):
        return None                                  # engine chooses

    def npc_reply(self, npc, attitude, topic, rng):
        return rng.choice(REPLIES[attitude]).format(n=npc["name"])


def make_narrator():
    return MockNarrator()
