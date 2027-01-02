#!/usr/bin/env python3
"""Write the coverage map and the Cobertura file of a Swift project.

make coverage runs the tests of each test target and copies the report that
LLVM exports to build/coverage/swift/<target>.json. A test target covers
each Swift file its tests ran. The map is build/coverage/covered.json, the
file make test-changed reads. The Cobertura file is
build/coverage/coverage.xml, the file diff-cover reads.
"""

import importlib.util
import json
import sys
from itertools import groupby
from pathlib import Path


def sibling(name: str):
    loaded = sys.modules.get(f"_project_report_{name}")
    if loaded is not None:
        return loaded
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_project_report_{name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    if spec.loader is None:
        raise ImportError(f"cannot load {path}")
    spec.loader.exec_module(module)
    return module


def line_hits(segments: list[list]) -> dict[int, int]:
    """The count of each line with code, by the rule of llvm-cov.

    A segment is [line, column, count, has count, starts a region, is a gap].
    It holds until the next one. A line has the highest count of the regions
    that start on it and of the segment that reaches it from above.
    """
    hits: dict[int, int] = {}
    above = None
    previous = 0
    for number, group in groupby(segments, key=lambda segment: segment[0]):
        if above is not None and above[3]:
            for between in range(previous + 1, number):
                hits[between] = above[2]
        on_line = list(group)
        counts = [s[2] for s in on_line if s[3] and s[4] and not s[5]]
        if above is not None and above[3]:
            counts.append(above[2])
        skipped = on_line[0][4] and not on_line[0][3]
        if counts and not skipped:
            hits[number] = max(counts)
        above = on_line[-1]
        previous = number
    return hits


def source_name(filename: str, root: Path) -> str | None:
    """The path in the project, or None for a generated or a foreign file."""
    try:
        relative = Path(filename).resolve().relative_to(root)
    except ValueError:
        return None
    return None if relative.parts[0] == "build" else relative.as_posix()


def covered(
    directory: Path, root: Path
) -> tuple[dict[str, set[str]], dict[str, dict[int, int]]]:
    by_test: dict[str, set[str]] = {}
    lines: dict[str, dict[int, int]] = {}
    for report in sorted(directory.glob("*.json")):
        # A target covers its own test files, also when a test ran no line of
        # the project. A change to a test file selects it.
        tests = (root / "Tests" / report.stem).rglob("*.swift")
        ran = {path.relative_to(root).as_posix() for path in tests}
        for export in json.loads(report.read_text(encoding="utf-8"))["data"]:
            for file in export["files"]:
                name = source_name(file["filename"], root)
                if name is None:
                    continue
                known = lines.setdefault(name, {})
                found = line_hits(file["segments"])
                for number, count in found.items():
                    known[number] = max(known.get(number, 0), count)
                if any(found.values()):
                    ran.add(name)
        # swift test names a target by its module, which has no hyphen.
        by_test[report.stem.replace("-", "_")] = ran
    return by_test, lines


def ran_a_test(files: set[str], lines: dict[str, dict[int, int]]) -> bool:
    return any(
        name.startswith("Tests/") and any(lines.get(name, {}).values())
        for name in files
    )


def main(argv: list[str]) -> int:
    root = Path.cwd().resolve()
    directory = Path(argv[1]) if len(argv) > 1 else root / "build/coverage/swift"
    if not any(directory.glob("*.json")):
        print(
            "coverage map: no Swift coverage report. No test target exists yet.",
            file=sys.stderr,
        )
        return 1
    by_test, lines = covered(directory, root)
    idle = [test for test, files in by_test.items() if not ran_a_test(files, lines)]
    if idle:
        print(f"coverage map: no test ran in {' '.join(idle)}.", file=sys.stderr)
        return 1
    destination = root / "build" / "coverage"
    found = sibling("select_tests").merge_covered(by_test, {})
    (destination / "covered.json").write_text(
        json.dumps(found, indent=2) + "\n", encoding="utf-8"
    )
    cobertura = sibling("go_cover_map").cobertura(lines, "swift")
    (destination / "coverage.xml").write_text(cobertura, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
