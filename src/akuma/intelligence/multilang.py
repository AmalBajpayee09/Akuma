"""Advisory build hints. Never load or evaluate build configuration."""

import os
from collections import defaultdict
from pathlib import Path

from akuma.intelligence.scan import EXCLUDE
from akuma.testing.adapters import clean

BUILD = {
    "pom.xml": "Maven",
    "build.gradle": "Gradle",
    "build.gradle.kts": "Gradle",
    "go.mod": "Go modules",
    "Cargo.toml": "Cargo",
    "CMakeLists.txt": "CMake",
}
COMMANDS = {
    "Maven": "mvn test",
    "Gradle": "gradle test",
    "Go modules": "go test ./...",
    "Cargo": "cargo test",
    "CMake": "ctest --test-dir build --output-on-failure",
    ".NET": "dotnet test",
}
LANG = {
    ".java": "Java",
    ".kt": "Kotlin",
    ".go": "Go",
    ".rs": "Rust",
    ".c": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".cs": "C#",
}
SIGNALS = {
    "junit": "JUnit",
    "spring-boot": "Spring Boot",
    "org.springframework.boot": "Spring Boot",
    "org.junit": "JUnit",
    "gtest": "GoogleTest",
    "googletest": "GoogleTest",
    "xunit": "xUnit",
    "nunit": "NUnit",
    "mstest": "MSTest",
    "#[test]": "Rust test",
    "enable_testing": "CTest",
    "add_test(": "CTest",
}


def projects(root, warnings):
    groups = defaultdict(set)
    files = []
    remaining = 8_000_000
    for base, dirs, names in os.walk(root):
        if len(files) >= 5000:
            warnings.append("Project scan reached 5000 files")
            break
        parent = Path(base)
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".")
            and d not in EXCLUDE | {"bin", "obj"}
            and not (parent / d).is_symlink()
            and (parent / d).resolve().is_relative_to(root)
        )
        for name in sorted(names):
            path = parent / name
            ext = path.suffix.lower()
            build = ".NET" if ext in (".csproj", ".sln", ".slnx") else BUILD.get(name)
            if name.startswith(".") or not build and ext not in LANG:
                continue
            if (
                path.is_symlink()
                or not path.is_file()
                or not path.resolve().is_relative_to(root)
            ):
                continue
            if len(files) >= 5000:
                warnings.append("Project scan reached 5000 files")
                break
            if build:
                groups[parent].add(build)
            files.append(path)
    hints = defaultdict(set)
    languages = defaultdict(set)
    for path in files:
        folder = next((p for p in path.parents if p in groups), root)
        if path.suffix.lower() in LANG:
            languages[folder].add(LANG[path.suffix.lower()])
        if remaining <= 0:
            continue
        with path.open("rb") as stream:
            data = stream.read(min(65536, remaining))
        remaining -= len(data)
        if remaining == 0:
            warnings.append("Framework scan reached 8 MB")
        text = data.decode("utf-8", "ignore").lower()
        hints[folder].update(label for token, label in SIGNALS.items() if token in text)
        if path.name.endswith("_test.go"):
            hints[folder].add("Go testing")
    return [
        {
            "root": clean(folder.relative_to(root).as_posix()),
            "languages": sorted(languages[folder]),
            "build": sorted(groups[folder]),
            "signals": sorted(hints[folder]),
            "commands": [COMMANDS[b] for b in sorted(groups[folder])],
        }
        for folder in sorted(groups.keys() | languages.keys())
    ]
