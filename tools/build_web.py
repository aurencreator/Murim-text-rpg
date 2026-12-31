"""Build the static site (docs/): the page plus the engine zipped, so it runs in a browser with no server (Pyodide).

    python tools/build_web.py            # writes docs/index.html, docs/murim.zip, docs/.nojekyll
Then publish the docs/ folder (GitHub Pages: Settings > Pages > Deploy from a branch > main > /docs).
"""
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_FILES = {"mcp_server.py", "cli.py"}                 # chat-tool and terminal front ends need packages the browser does not have


def build(out=None):
    out = Path(out or ROOT / "docs")
    out.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "murim" / "web" / "index.html", out / "index.html")
    n = 0
    with zipfile.ZipFile(out / "murim.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((ROOT / "murim").rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and "web" not in f.relative_to(ROOT / "murim").parts and f.name not in SKIP_FILES:
                z.write(f, f.relative_to(ROOT).as_posix())
                n += 1
    (out / ".nojekyll").write_text("")
    return out, n


if __name__ == "__main__":
    o, n = build()
    print(f"{n} engine files zipped into {o / 'murim.zip'}; page at {o / 'index.html'}")
