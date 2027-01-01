"""Static Python signals. Never import project modules or load pytest plugins."""

import ast
from collections import defaultdict
from pathlib import PurePosixPath

from akuma.intelligence.understand import routes
from akuma.testing.adapters import clean

CONFIG = {"pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml"}
MANAGERS = {
    "uv.lock": "uv",
    "poetry.lock": "Poetry",
    "requirements.txt": "pip",
    "Pipfile": "Pipenv",
    "Pipfile.lock": "Pipenv",
}
ROOTS = CONFIG | MANAGERS.keys() | {"manage.py", "setup.py"}
FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)


def discover(root, hashes, sources):
    folders = {
        PurePosixPath(key).parent for key in hashes if PurePosixPath(key).name in ROOTS
    }
    inspected = set()
    for key in sources:
        for parent in PurePosixPath(key).parents:
            if parent in inspected:
                break
            inspected.add(parent)
            if any(
                (root / parent / name).is_file()
                and not (root / parent / name).is_symlink()
                for name in ("Pipfile", "Pipfile.lock")
            ):
                folders.add(parent)
    groups = defaultdict(dict)
    for key, data in sources.items():
        folder = next(
            (p for p in PurePosixPath(key).parents if p in folders), PurePosixPath(".")
        )
        groups[folder][key] = data
    output = []
    for folder, files in sorted(groups.items()):
        names = {name for name in ROOTS if (folder / name).as_posix() in hashes}
        for extra in ("Pipfile", "Pipfile.lock"):
            path = root / folder / extra
            if (
                not path.is_symlink()
                and path.is_file()
                and path.resolve().is_relative_to(root)
            ):
                names.add(extra)
        warnings = set()
        tools = set()
        endpoints = routes(files, tools, warnings)
        frameworks = [
            label
            for key, label in (
                ("django", "Django"),
                ("fastapi", "FastAPI"),
                ("flask", "Flask"),
            )
            if key in tools
        ]
        count = classes = 0
        markers = set()
        test_files = []
        for key, data in files.items():
            name = PurePosixPath(key).name
            if not (name.startswith("test") or name.endswith("_test.py")):
                continue
            try:
                tree = ast.parse(data)
            except (SyntaxError, ValueError, RecursionError):
                warnings.add("Unparsed test source")
                continue
            tests = []
            for item in tree.body:
                if isinstance(item, FUNCTION) and item.name.startswith("test"):
                    tests.append(item)
                if isinstance(item, ast.ClassDef):
                    case = any(
                        getattr(base, "attr", getattr(base, "id", ""))
                        in ("TestCase", "IsolatedAsyncioTestCase")
                        for base in item.bases
                    )
                    classes += int(case)
                    if case or item.name.startswith("Test"):
                        tests.extend(
                            n
                            for n in item.body
                            if isinstance(n, FUNCTION) and n.name.startswith("test")
                        )
            if tests:
                test_files.append(clean(key))
            count += len(tests)
            for test in tests:
                for dec in test.decorator_list:
                    mark = dec.func if isinstance(dec, ast.Call) else dec
                    if (
                        isinstance(mark, ast.Attribute)
                        and isinstance(mark.value, ast.Attribute)
                        and mark.value.attr == "mark"
                        and isinstance(mark.value.value, ast.Name)
                        and mark.value.value.id == "pytest"
                    ):
                        markers.add(clean(mark.attr))
        commands = []
        if "pytest" in tools or "pytest.ini" in names or count and not classes:
            commands.append("python -m pytest -q")
        if classes:
            commands.append("python -m unittest discover")
        if "manage.py" in names and "django" in tools:
            commands.append("python manage.py test")
        output.append(
            {
                "root": clean(folder.as_posix()),
                "frameworks": frameworks,
                "managers": sorted({MANAGERS[n] for n in names if n in MANAGERS}),
                "config_candidates": sorted(names & CONFIG),
                "settings_candidates": [
                    clean(k) for k in files if PurePosixPath(k).name == "settings.py"
                ],
                "test_files": test_files,
                "test_definitions": count,
                "unittest_classes": classes,
                "markers": sorted(markers),
                "possible_routes": endpoints,
                "commands": commands,
                "warnings": sorted(warnings),
            }
        )
    return output
