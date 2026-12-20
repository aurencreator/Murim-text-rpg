"""Terminal front end (rich). `python -m murim`"""
import sys
from rich.console import Console
from rich.panel import Panel

from .data import STATS
from .game import Game, default_save_path
from .commands import dispatch, HELP
from .narrator import make_narrator

console = Console()



def show(res):
    style = "red" if not res["ok"] else None
    console.print(res["text"], style=style, highlight=False, markup=False)


def main():
    path = default_save_path()
    narr = make_narrator()
    if path.exists():
        g = Game.load(path, narr)
        console.print(Panel(f"Welcome back, {g.p['name']}. (narrator: {narr.name})", title="Murim"))
    else:
        console.print(Panel("[bold]MURIM[/] — a cultivation sandbox.\nEvery number is decided by the engine; every point is earned.", title="New game"))
        name = console.input("Name your wanderer: ").strip() or "Wanderer"
        g = Game.new(name, path=path, narrator=narr)
        console.print(g.intro(), highlight=False)
    console.print("Type [bold]help[/] for commands.\n")
    show(g.look())
    while True:
        try:
            tag = "⚔ " if g.s["combat"] else ""
            line = console.input(f"\n[bold cyan]{tag}day {g.day}>[/] ")
        except (EOFError, KeyboardInterrupt):
            console.print("\nSaved. Farewell.")
            return
        if line.strip().lower() in ("quit", "exit", "q"):
            g.save()
            console.print("Saved. Farewell.")
            return
        if line.strip().lower() == "help":
            console.print(HELP)
            continue
        res = dispatch(g, line)
        if res is None:
            continue
        show(res)
        if res.get("died"):
            e = g.s["epitaph"]
            console.print(Panel(f"{e['name']}, {e['constitution']} — {e['realm']} {e['layer']}\nDied at {e['age']} ({e['cause']}). Kills: {e['kills']}.",
                                title="Hall of the Fallen", style="red"))
            sys.exit(0)                      # true permadeath: the script ends and the save is already wiped


if __name__ == "__main__":
    main()
