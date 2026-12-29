"""GitHub access for one local Studio session. Credentials never enter a snapshot."""

import base64
import io
import os
import re
import subprocess
import tarfile
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import quote

import httpx

REPO = re.compile(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9_.-]{1,100}")
SHA = re.compile(r"[0-9a-f]{40}")


class Problem(Exception):
    """Messages safe to show to the local operator."""


def snapshot(data, root, language="python"):
    """Copy scoped regular inputs only. Never extract archive paths directly."""
    root.mkdir(mode=0o700)
    total = 0
    oracle = None
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r|gz") as archive:
        for i, entry in enumerate(archive):
            if i >= 20000 or entry.offset > 100_000_000:
                raise Problem("Archive too large. Choose a smaller repository.")
            if not entry.isfile():
                continue
            parts = entry.name.split("/")[1:]
            if not parts:
                continue
            path = "/".join(parts)
            if path == ".akuma/repair.json":
                if oracle is not None or entry.size > 64000:
                    raise Problem("Invalid repair settings.")
                oracle = archive.extractfile(entry).read()
                continue
            if language != "python":
                from akuma.lab.languages import SUFFIXES

                if not path.endswith(SUFFIXES[language]) and parts[-1] not in (
                    "go.mod",
                    "package.json",
                ):
                    continue
            elif not (
                path.endswith(".py")
                or path in ("pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini")
            ):
                continue
            if any(
                x in ("", "..", ".")
                or "\\" in x
                or ":" in x
                or x.endswith((".", " "))
                or Path(x).is_reserved()
                for x in parts
            ):
                raise Problem("Unsupported archive path.")
            if any(x.startswith(".") for x in parts) or re.search(
                "secret|password|credential|token|private_key", parts[-1], re.I
            ):
                continue
            total += entry.size
            if (
                entry.size > 500000
                or total > 20_000_000
                or len(seen) >= 5000
                or path.casefold() in seen
            ):
                raise Problem(
                    "Snapshot exceeds the safe limit or contains duplicate paths."
                )
            seen.add(path.casefold())
            dest = root.joinpath(*parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as f:
                f.write(archive.extractfile(entry).read())
    return oracle


class GitHub:
    def __init__(self):
        self.client = None
        self.login = None
        self.code = None
        self.connecting = False
        self.error = None
        self.guard = Lock()
        self.process = None
        self.closed = False

    def connect(self):
        with self.guard:
            if self.connecting or self.login:
                return
            self.connecting = True
            self.error = None
        Thread(target=self._login, daemon=True).start()

    def _login(self):
        try:

            def token():
                r = subprocess.run(
                    ["gh", "auth", "token", "--hostname", "github.com"],
                    capture_output=True,
                    timeout=12,
                )
                return r.stdout.decode().strip() if r.returncode == 0 else ""

            key = token()
            if not key:
                proc = subprocess.Popen(
                    [
                        "gh",
                        "auth",
                        "login",
                        "--hostname",
                        "github.com",
                        "--git-protocol",
                        "https",
                        "--web",
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    env={**os.environ, "GH_NO_UPDATE_NOTIFIER": "1", "NO_COLOR": "1"},
                )
                self.process = proc
                if self.closed:
                    proc.terminate()

                def read():
                    for line in proc.stdout:
                        match = re.search(rb"\b[A-Z0-9]{4}-[A-Z0-9]{4}\b", line)
                        if match:
                            self.code = match.group().decode()

                Thread(target=read, daemon=True).start()
                try:
                    proc.wait(timeout=900)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                if proc.returncode:
                    raise ValueError
                key = token()
            if not key:
                raise ValueError
            self.client = httpx.Client(
                base_url="https://api.github.com",
                headers={
                    "Authorization": "Bearer " + key,
                    "Accept": "application/vnd.github+json",
                },
                timeout=30,
                follow_redirects=False,
                trust_env=False,
            )
            self.login = self.api("GET", "/user")["login"]
        except FileNotFoundError:
            self.error = "Install GitHub CLI (gh) and retry."
        except Exception:
            self.error = "Sign-in failed. Run gh auth login in your terminal and retry."
        finally:
            self.connecting = False
            self.code = None
            if self.closed:
                self.close()

    def close(self):
        self.closed = True
        if self.process and self.process.poll() is None:
            self.process.terminate()
        if self.client:
            self.client.close()

    def api(self, method, path, **kwargs):
        if not self.client:
            raise Problem("Connect GitHub first.")
        response = self.client.request(method, path, **kwargs)
        if response.status_code >= 300:
            raise Problem(
                f"GitHub returned {response.status_code}. Check repository permissions and rate limits."
            )
        return response.json()

    def repos(self, page):
        if not self.login:
            raise Problem("Connect GitHub first.")
        items = self.api(
            "GET",
            "/user/repos",
            params={"per_page": 50, "page": page, "sort": "pushed"},
        )
        return [
            dict(
                name=r["full_name"],
                private=r["private"],
                branch=r["default_branch"],
                push=r.get("permissions", {}).get("push", False) and not r["archived"],
            )
            for r in items
        ]

    def head(self, name, branch):
        obj = self.api("GET", f"/repos/{name}/commits/{quote(branch, safe='')}")
        if not SHA.fullmatch(obj["sha"]):
            raise Problem("Invalid commit identity.")
        return obj["sha"], obj["commit"]["tree"]["sha"]

    def download(self, repo, root, language="python"):
        name, branch = repo["name"], repo["branch"]
        if not REPO.fullmatch(name) or name.split("/")[1] in (".", ".."):
            raise Problem("Invalid repository.")
        sha, tree = self.head(name, branch)
        res = self.client.get(f"/repos/{name}/tarball/{sha}")
        if res.status_code not in {301, 302, 307}:
            raise Problem("GitHub could not prepare that archive.")
        url = httpx.URL(res.headers["location"])
        if (
            url.scheme != "https"
            or url.host != "codeload.github.com"
            or url.port not in (443, None)
            or url.userinfo
        ):
            raise Problem("Unexpected archive location.")
        data = bytearray()
        with httpx.stream("GET", url, timeout=45, trust_env=False) as stream:
            stream.raise_for_status()
            for block in stream.iter_bytes():
                data.extend(block)
                if len(data) > 32_000_000:
                    raise Problem("Archive exceeds 32 MB.")
        return sha, tree, snapshot(data, root, language)

    def draft(self, repo, sha, tree, changes, run_id, proof):
        name, branch = repo["name"], repo["branch"]
        if not repo["push"] or not changes or self.head(name, branch) != (sha, tree):
            raise Problem(
                "No push access or base changed. Refresh the project and rerun."
            )
        base = f"/repos/{name}"
        ref = "akuma/repair-" + run_id[:12]
        entries = []
        for path, (old, new) in changes.items():
            if not re.fullmatch(
                r"(?:[A-Za-z_]\w*/)*[A-Za-z_][\w.-]*\.(?:py|js|mjs|cjs|ts|mts|cts|go|java)", path
            ) or re.search("test|fixture|setup|config|__init__", path, re.I):
                raise Problem("Change outside the repair scope.")
            original = self.api(
                "GET", base + "/contents/" + quote(path), params={"ref": sha}
            )
            if (
                original.get("type") != "file"
                or original.get("path") != path
                or base64.b64decode(original["content"]) != old
            ):
                raise Problem("Base file differs from the verified snapshot.")
            # Preserve the exact Git mode. Exclude symbolic links.
            parent = tree
            for segment in path.split("/"):
                listing = self.api("GET", base + "/git/trees/" + parent)
                if listing.get("truncated"):
                    raise Problem("Cannot verify Git tree.")
                node = next(n for n in listing["tree"] if n["path"] == segment)
                parent = node["sha"]
            if node["mode"] not in ("100644", "100755") or parent != original["sha"]:
                raise Problem("Unsupported file mode.")
            entries.append(
                dict(path=path, mode=node["mode"], type="blob", content=new.decode())
            )

        def post(path, **kw):
            return self.api("POST", base + path, json=kw)

        updated = post("/git/trees", base_tree=tree, tree=entries)["sha"]
        commit = post(
            "/git/commits",
            message="fix: propose tested Akuma repair",
            tree=updated,
            parents=[sha],
        )["sha"]
        if self.head(name, branch) != (sha, tree):
            raise Problem("Branch advanced. Refresh the project.")
        post("/git/refs", ref="refs/heads/" + ref, sha=commit)
        try:
            pr = post(
                "/pulls",
                title="Fix reproduced regression",
                body=proof,
                head=ref,
                base=branch,
                draft=True,
            )
            return f"https://github.com/{name}/pull/{int(pr['number'])}"
        except Exception:
            raise Problem(
                f"Branch {ref} was created. Check GitHub for the draft before retrying."
            ) from None
