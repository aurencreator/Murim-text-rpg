"""MCP server: three tools only (new_game, do, recap), to keep the chatbot's token cost tiny.

The chatbot narrates; the engine owns every number and die. Run:  python -m murim.mcp_server
"""
import os

from mcp.server.mcpserver import MCPServer

from .game import Game, default_save_path
from .commands import dispatch, HELP_SHORT
from .prompt import INSTRUCTIONS, render

mcp = MCPServer("murim", instructions=INSTRUCTIONS)
_game = {"g": None, "turns": 0}
# Long chats get expensive (history is re-read every turn). After this many `do` calls in one server
# session, remind the player to continue in a fresh chat; `recap` restores everything. 0 disables.
HANDOFF_AT = int(os.environ.get("MURIM_HANDOFF", "30"))
HANDOFF_EVERY = 5


def handoff_note(turns: int) -> str:
    if HANDOFF_AT <= 0 or turns < HANDOFF_AT or (turns - HANDOFF_AT) % HANDOFF_EVERY:
        return ""
    return ("\n[Session note: this chat is getting long, which uses up your usage limit faster. Progress is saved. "
            "Tell the player once, briefly: start a fresh chat and say \"play murim\" (the first call is `recap`).]")


def G():
    if _game["g"] is None:
        p = default_save_path()
        if p.exists():
            _game["g"] = Game.load(p)
    return _game["g"]


@mcp.tool()
def new_game(name: str = "Wanderer") -> str:
    """Start a new character and world (overwrites the save)."""
    seed = int(os.environ["MURIM_SEED"]) if os.environ.get("MURIM_DEBUG") and os.environ.get("MURIM_SEED", "").isdigit() else None
    g = Game.new(name[:30], seed=seed, path=default_save_path())
    _game["g"] = g
    return g.intro()


@mcp.tool()
def do(cmd: str) -> str:
    """Run one game command, e.g. 'look', 'train might 20', 'explore n', 'a'. Commands are listed in the instructions."""
    g = G()
    if g is None:
        return "✗ No game in progress. Call new_game."
    if g.dead:
        return "✗ The character is dead. Call new_game."
    if cmd.strip().lower() in ("help", "?"):
        return HELP_SHORT
    res = dispatch(g, cmd)
    if not res:
        return "✗ Empty command."
    _game["turns"] += 1
    return render(res) + ("" if res.get("died") else handoff_note(_game["turns"]))


@mcp.tool()
def recap() -> str:
    """Re-sync after a pause: status, place, quests, any fight, last event."""
    g = G()
    if g is None:
        return "✗ No game in progress. Call new_game."
    if g.dead:
        e = g.s.get("epitaph", {})
        return f"✗ {e.get('name')} is dead ({e.get('cause')}). Call new_game."
    return render(g.recap())


@mcp.prompt()
def play_murim() -> str:
    """Start or resume a murim game."""
    return "Call recap to resume (or new_game for a fresh life), then play by narrating each `do` result briefly."


if __name__ == "__main__":
    mcp.run()
