"""Read-only historical comparisons. No repository code runs on the host."""

import difflib
import json
import tempfile
from pathlib import Path

from upstream import CASES, fetch, prepare

from akuma.lab import battle, duel, engine, issues, judge, tools


def main():
    base, head, source = judge.remote(
        "https://github.com/mahmoud/boltons/pull/403",
        list(CASES[0][2]),
        (
            "207651ee6055aabd0d9cdeac2e00140cdc208d44",
            "bfeca9dd304745e0faf62e78351f401bbdd7b05d",
        ),
    )
    # Public issue against a pinned historical tree. Supply a reviewer-written
    # candidate separately, never take patch code from the issue body.
    name = "boltons/strutils.py"
    from akuma.lab.affected import review as audit_paths

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for path, contents in head.items():
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(contents)
        (root / "test_control.py").write_text("def test_unrelated(): assert True\n")
        audit = audit_paths(root, [name], compare=True)
        print(
            "Boltons PR 403 impact",
            audit["scope"],
            audit["chains"],
            audit["fallback"],
            audit["quick"]["passed"],
            audit["full"]["passed"],
            flush=True,
        )
        assert [name, "tests/test_strutils.py"] in audit["chains"]
        assert audit["verdict"] == "PASS" and not audit["missed"] and not audit["drift"]
        assert audit["full"]["passed"] == 18
    old = base[name].decode()
    marker = "elif word.endswith('es') and word[-3] == 's':"
    assert old.count(marker) == 1
    edited = old.replace(
        marker, "elif word.endswith(('ses', 'xes', 'ches', 'shes', 'zes')):"
    )
    candidate = "".join(
        difflib.unified_diff(
            old.splitlines(True), edited.splitlines(True), "a/" + name, "b/" + name
        )
    )
    issue = issues.remote(
        "https://github.com/mahmoud/boltons/issues/750",
        source["base_sha"],
        list(CASES[0][2]),
        allow_token=True,
        candidate=candidate,
    )
    assert issue["verdict"] == "PASS" and issue["counterexample"]["smallest"][
        "input"
    ] == ["boxes"]
    print(
        "Issue 750, reviewer-supplied fix",
        issue["before"]["passed"],
        issue["after"]["passed"],
        issue["after"]["total"],
        flush=True,
    )
    # English paraphrase of the same assertion, on the same real source files.
    replay = issues.describe(
        base, 'singularize should return "box" for "boxes".', candidate=candidate
    )
    assert replay["target"] == "boltons.strutils.singularize"
    assert replay["verdict"] == "PASS" and replay["pytest"] == issue["pytest"]
    print("English replay matched Boltons issue test", replay["source"], flush=True)
    review = judge.judge(base, head)
    print(
        json.dumps(
            {
                "source": source,
                "verdict": review["verdict"],
                "flags": review["flags"],
                "fixed": review["proposed"].get("fixed"),
                "original": review["original"]["before"].get("total"),
                "proposed": review["proposed"]["after"].get("total"),
            }
        ),
        flush=True,
    )
    assert review["verdict"] == "CHECKS_PASSED" and any(
        "test_bytes2human" in k for k in review["proposed"]["fixed"]
    )
    rule = engine.Rule(
        target="boltons.strutils.bytes2human",
        kind="examples",
        examples=[
            (1048576, "1M"),
            (1024, "1K"),
            (0, "0B"),
            (1023, "1023B"),
            (2048, "2K"),
        ],
    )
    bad = engine.counterexample(base, rule)
    assert (
        bad["verdict"] == "FAIL" and bad["counterexample"]["smallest"]["input"] == 1024
    )
    print(
        "Boltons minimized",
        bad["counterexample"]["first"],
        "to",
        bad["counterexample"]["smallest"]["input"],
        flush=True,
    )
    # A synthetic caller layered over the original, unmodified Boltons bug.
    # The caller mishandles 1024 while the historical library fails at 1048576.
    layered = {
        **base,
        "display.py": (
            b"from boltons.strutils import bytes2human\n"
            b"def display_size(n):\n"
            b"    return bytes2human(n) if n > 1024 else str(n) + 'B'\n"
        ),
    }
    joint = issues.describe(
        layered,
        'display_size should return "1K" for 1024.\n'
        'display_size should return "1M" for 1048576.\n'
        'display_size should return "1023B" for 1023.',
    )
    assert joint["attempts"] == ["FAIL", "FAIL", "PASS"], joint["attempts"]
    assert [site["path"] for site in joint["experiments"][-1]["sites"]] == [
        "display.py",
        "boltons/strutils.py",
    ]
    print(
        "Boltons historical module with synthetic caller",
        joint["attempts"],
        joint["before"]["passed"],
        joint["after"]["passed"],
        joint["after"]["total"],
        flush=True,
    )
    # Historical PR versus a deliberately incomplete one-file replacement.
    alternative = (
        base[name]
        .decode()
        .replace(
            "if abs_bytes <= next_size:",
            "if abs_bytes < next_size or (abs_bytes == next_size and abs_bytes != 1024):",
        )
    )
    duel_report = duel.pull_requests(
        ["https://github.com/mahmoud/boltons/pull/403"],
        rule.model_dump_json(),
        list(CASES[0][2]),
        (name, alternative),
    )
    assert duel_report["pull_requests"][0]["base_sha"] == source["base_sha"]
    assert duel_report["pull_requests"][0]["head_sha"] == source["head_sha"]
    assert duel_report["winners"] == ["A"]
    print(
        "PR 403 versus partial source",
        duel_report["outcome"],
        duel_report["winners"],
        duel_report["candidates"][1]["counterexample"]["smallest"]["input"],
        flush=True,
    )
    code_only = {**base, "boltons/strutils.py": head["boltons/strutils.py"]}
    results = engine.arena(
        base, {"original": base, "proposed": code_only, "test-edit": head}, rule
    )
    print(
        "Boltons arena",
        [(r["label"], r["verdict"], r.get("passed")) for r in results["candidates"]],
        flush=True,
    )
    assert results["winners"] == ["proposed"]
    path = "boltons/strutils.py"
    patch = "".join(
        difflib.unified_diff(
            base[path].decode().splitlines(True),
            head[path].decode().splitlines(True),
            "a/" + path,
            "b/" + path,
        )
    ).encode()
    # A comment-only control retains the historical behavior.
    original = base[path].decode()
    control = "".join(
        difflib.unified_diff(
            original.splitlines(True),
            (original + "\n# Control patch\n").splitlines(True),
            "a/" + path,
            "b/" + path,
        )
    ).encode()
    contest = battle.compare(base, [("upstream", patch), ("control", control)], rule)
    assert contest["winners"] == ["upstream"], contest["outcome"]
    assert contest["candidates"][1]["counterexample"]["smallest"]["input"] == 1024
    counts = contest["behavior"]["counts"]
    assert counts["upstream"]["fixed"] == 2 and counts["control"]["still_failing"] == 2
    assert review["proposed"]["behavior"]["counts"]["PR"]["fixed"] >= 1
    print("Boltons Behaviour Change Map", counts, flush=True)
    print("Boltons Agent Battle", contest["markdown"], flush=True)
    passport = tools.seal(base, rule, patch)
    replay = tools.replay(base, json.loads(json.dumps(passport)))
    assert replay["witness"]["input"] == 1024
    print("Boltons passport replay", replay["verdict"], flush=True)
    mutation = tools.mutate(head, path, limit=3, rule=rule)
    assert len(mutation["mutations"]) == 3 and mutation["score"] is not None
    print("Boltons mutation", [m["status"] for m in mutation["mutations"]], flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        root, _ = prepare(Path(tmp), CASES[1])
        original = engine.read(root)
        fixed = {
            **original,
            "humanize/time.py": fetch(
                CASES[1][0],
                "41f5ed67b46b151a69f2ae037376e312174e3334",
                "humanize/time.py",
            ),
        }
        rule = engine.Rule(
            target="humanize.time.naturaltime",
            kind="examples",
            examples=CASES[1][-1] + CASES[1][-2],
        )
        second = engine.arena(original, {"original": original, "upstream": fixed}, rule)
        print(
            "Humanize arena",
            [(r["label"], r["verdict"], r.get("passed")) for r in second["candidates"]],
            flush=True,
        )
        assert (
            second["winners"] == ["upstream"]
            and abs(second["baseline"]["counterexample"]["smallest"]["input"]) == 3600
        )
    Path("lab-results.json").write_text(
        json.dumps([review, source, bad, results, second, replay, mutation], indent=2)
    )


if __name__ == "__main__":
    main()
