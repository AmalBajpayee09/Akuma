"""Exercise App orchestration using Docker, without publishing to GitHub."""

import tempfile
from pathlib import Path
from types import SimpleNamespace

from akuma.interfaces.bot import Listener

head, base = "a" * 40, "b" * 40
repo = "owner/sample"
writes = []


def api(method, path, **kw):
    if method == "POST":
        writes.append(kw["json"])
    elif path.endswith("/files"):
        return [
            {
                "filename": "shipping.py",
                "patch": "@@ -1,2 +1,2 @@\n def free(n):\n-    return n >= 5\n+    return n > 5",
            }
        ]
    elif "/pulls/" in path:
        return {
            "state": "open",
            "head": {"sha": head, "ref": "feature", "repo": {"full_name": repo}},
            "base": {"sha": base},
        }
    else:
        return {"default_branch": "main"}


def download(project, root, language):
    root.mkdir()
    ref = project["branch"]
    op = ">" if ref == head else ">="
    (root / "shipping.py").write_text(f"def free(n):\n    return n {op} 5\n")
    (root / "test_shipping.py").write_text(
        "from shipping import free\ndef test_exact(): assert free(5)\ndef test_low(): assert not free(4)\n"
    )
    return ref, "tree", None


if __name__ == "__main__":
    gh = SimpleNamespace(
        api=api,
        download=download,
        head=lambda *a: (head, "tree"),
        close=lambda: None,
        draft=lambda *a: writes.append(a) or "draft",
    )
    with tempfile.TemporaryDirectory() as temp:
        app = Listener(
            repo, "python", lambda: (gh, 99), Path(temp) / "state", True, True
        )
        assert app.process(1, head) == "BLOCK"
        assert app.process(1, head) == "duplicate"
        assert app.process(0, head) == "draft"
        assert len(writes) == 2
        assert "return n >= 5" in writes[0]["comments"][0]["body"]
        assert "`n = 5`" in writes[0]["body"]
        assert writes[1][3]["shipping.py"][1] == b"def free(n):\n    return n >= 5\n"
        print(
            "Docker review, inline suggestion, deduplication and verified draft payload passed. GitHub writes simulated."
        )
