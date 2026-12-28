import subprocess

from akuma.core.service import run_project


def test_affected_and_fallback(project):
    def git(*args):
        return (
            subprocess.check_output(
                [
                    "git",
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.invalid",
                    *args,
                ],
                cwd=project,
            )
            .decode()
            .strip()
        )

    (project / "test_other.py").write_text("def test_other(): assert True")
    git("add", ".")
    git("commit", "-qm", "unrelated suite")
    base = git("rev-parse", "HEAD")
    (project / "pricing.py").write_text("def ships_free(total): return total >= 500")
    git("commit", "-qam", "change predicate")
    quick = run_project(project, True, base=base)
    assert quick.status == "PASSED" and len(quick.cases) == 2
    assert quick.events[2]["selection"] == ["test_pricing.py"]
    (project / "other.py").write_text("x=1")
    assert len(run_project(project, True, base=base).cases) == 3
