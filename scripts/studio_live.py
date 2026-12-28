"""Live Studio repair and replay of the pricing example. No account writes."""

import shutil
from pathlib import Path
import subprocess

from akuma.interfaces.studio import Studio


def main():
    studio = Studio()
    try:
        name = "akuma/fixture"
        studio.allowed[name] = dict(
            name=name, branch="fixture", push=False, private=False
        )
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

        def bundled(repo, root):
            shutil.copytree(Path("examples/python"), root)
            return sha, None, None

        studio.gh.download = bundled

        def wait():
            studio.thread.join(180)
            assert not studio.busy and not studio.issue, studio.issue

        studio.start("select", name)
        wait()
        project = studio.project
        rid = studio.start("repair", project.id)
        wait()
        r = project.workspace.get(rid)
        print(
            "Studio Docker repair", r.verdict, r.reason, len(r.challenger), flush=True
        )
        assert r.verdict == "VERIFIED" and r.provider == "ollama"
        studio.start("replay", project.id, rid)
        wait()
        assert project.replays[rid]["id"] != rid
        print("Studio offline replay passed")
    finally:
        studio.close()


if __name__ == "__main__":
    main()
