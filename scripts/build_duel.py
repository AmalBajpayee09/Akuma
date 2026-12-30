"""Assemble the static site from the same sources tested in this checkout."""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(dest):
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "style.css", "duel.js", "ui.js", "source.js"):
        shutil.copyfile(ROOT / "web" / name, dest / name)
    shutil.copyfile(ROOT / "src/akuma/interfaces/lens.html", dest / "lens.html")
    return dest / "index.html"


if __name__ == "__main__":
    print(build(ROOT / "dist" / "duel"))
