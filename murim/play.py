"""One-shot command line for chatbots that can run shell commands (no MCP needed).

    python -m murim.play rules            # narrator instructions + command list (read once)
    python -m murim.play new "Han Seol"   # new character (overwrites the save)
    python -m murim.play do "look"        # one game command; state persists in ~/.murim/save.json
    python -m murim.play recap            # re-sync after a pause
    python -m murim.play demo ["Name"] [hard]   # a ready-made Fire prodigy with a sect feud, for testing fights and arts
"""
import os
import sys

from .commands import dispatch
from .game import Game, default_save_path
from .prompt import INSTRUCTIONS, render


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help", "rules"):
        print(INSTRUCTIONS + "\n\nHow to play from a shell: `python -m murim.play new \"Name\"`, then one `python -m murim.play do \"<cmd>\"` per player action, "
              "`recap` after a pause. Narrate each result as a story; the engine's text is the truth.")
        return 0
    path = default_save_path()
    cmd = a[0]
    if cmd == "new":
        seed = int(os.environ["MURIM_SEED"]) if os.environ.get("MURIM_DEBUG") and os.environ.get("MURIM_SEED", "").isdigit() else None
        print(Game.new((a[1] if len(a) > 1 else "Wanderer")[:30], seed=seed, path=path).intro())
        return 0
    if cmd == "demo":
        from .demo import make_demo, demo_intro
        rest = [x for x in a[1:] if x != "hard"]
        print(demo_intro(make_demo((rest[0] if rest else "Han Seol")[:30], path=path, hard="hard" in a[1:])))
        return 0
    if not path.exists():
        print("✗ No game in progress. Run: python -m murim.play new \"Name\"")
        return 1
    g = Game.load(path)
    if g.dead:
        e = g.s.get("epitaph", {})
        print(f"✗ {e.get('name')} is dead ({e.get('cause')}). Run `new`.")
        return 1
    if cmd == "recap":
        print(render(g.recap()))
    elif cmd == "do":
        text = " ".join(a[1:]).strip()
        res = dispatch(g, text) if text else None
        print(render(res) if res else "✗ Empty command.")
    else:
        print("✗ Unknown. Use: rules | new <name> | do <cmd> | recap")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
