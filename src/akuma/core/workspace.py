"""One explicitly selected repository shared by local transports."""

from pathlib import Path
from threading import Event, Lock, Thread
from uuid import uuid4

from akuma.core.models import Run, digest, now
from akuma.core.service import config, run_project
from akuma.evidence.store import Store
from akuma.plugins.registry import Counts, Registry


class Workspace:
    def __init__(self, repo: Path, trusted_local=False, candidate: Path | None = None):
        self.root = repo.resolve(strict=True)
        if not self.root.is_dir() or self.root in (Path.home(), self.root.parent):
            raise ValueError("invalid root")
        self.repo_id = digest(str(self.root).encode())
        self.store = Store()
        self.trusted = trusted_local
        if candidate and (
            not trusted_local
            or candidate.is_symlink()
            or not candidate.is_file()
            or candidate.stat().st_size > 8192
        ):
            raise ValueError("invalid candidate")
        self.candidate = candidate.resolve() if candidate else None
        self.registry = Registry()
        self.registry.register(Counts())
        self.lock = Lock()
        self.active = {}

    def get(self, run_id):
        run = self.store.get(run_id)
        if run.repo_id != self.repo_id:
            raise ValueError("unknown run")
        return run

    def summary(self, run):
        return {
            **run.model_dump(
                include={
                    "run_id",
                    "created_at",
                    "mode",
                    "status",
                    "verdict",
                    "finished_at",
                    "commit",
                }
            ),
            "reports": self.registry.reports(run),
        }

    def recent(self):
        return [self.summary(r) for r in self.store.recent(self.repo_id)]

    def start(self, mode="analyze"):
        if (
            not self.trusted
            or mode not in ("analyze", "repair")
            or (mode == "repair" and not self.candidate)
        ):
            raise PermissionError
        if self.root.resolve() != self.root:
            raise PermissionError
        with self.lock:
            if self.active:
                raise RuntimeError("busy")
            ident = uuid4()
            stop = Event()
            pending = Run(
                run_id=ident.hex,
                repo_id=self.repo_id,
                runner="trusted-local",
                mode=mode,
                budget=config(self.root),
                config_hash=digest(b"queued"),
            )
            self.store.save(pending, "QUEUED")
            self.active[ident.hex] = stop

            def worker():
                try:
                    run_project(
                        self.root,
                        True,
                        mode=mode,
                        candidate=self.candidate if mode == "repair" else None,
                        _id=ident,
                        _cancel=stop,
                    )
                except Exception:
                    pending.status = "INCONCLUSIVE"
                    pending.reason = "worker interrupted"
                    pending.finished_at = now()
                    self.store.save(pending, "REPORT", status=pending.status)
                finally:
                    with self.lock:
                        self.active.pop(ident.hex, None)

            Thread(target=worker, name="akuma-job").start()
            return ident.hex

    def cancel(self, run_id):
        self.get(run_id)
        with self.lock:
            if event := self.active.get(run_id):
                event.set()
            return run_id in self.active

    def close(self):
        with self.lock:
            for event in self.active.values():
                event.set()
