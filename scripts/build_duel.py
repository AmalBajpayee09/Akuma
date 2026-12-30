"""Assemble the static site from the same sources tested in this checkout."""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(dest):
    dest.mkdir(parents=True, exist_ok=True)
    for name in (
        "index.html",
        "style.css",
        "duel.js",
        "ui.js",
        "source.js",
        "workspace.js",
    ):
        shutil.copyfile(ROOT / "web" / name, dest / name)
    shutil.copyfile(ROOT / "src/akuma/interfaces/lens.html", dest / "lens.html")
    index = dest / "index.html"
    index.write_text(
        index.read_text(encoding="utf8").replace(
            "../src/akuma/interfaces/lens.html", "lens.html"
        ),
        encoding="utf8",
    )
    return index


if __name__ == "__main__":
    print(build(ROOT / "dist" / "duel"))
