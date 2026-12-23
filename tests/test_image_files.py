"""The image copies every module that the API of pod mode imports."""

import ast
import json
import re
import sys
import unittest
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
API_ROOT = PurePosixPath("/opt/reelbox")
API_PACKAGES = ("server", "shared")


def copy_instructions(containerfile_text):
    """Return (sources, destination) for each COPY without --from."""
    joined = re.sub(r"\\\n", " ", containerfile_text)
    copies = []
    for line in joined.splitlines():
        words = line.split()
        if not words or words[0] != "COPY":
            continue
        if any(word.startswith("--from") for word in words[1:]):
            continue
        copies.append((words[1:-1], words[-1]))
    return copies


def files_in_api_root(containerfile_text, repo_root):
    """Return the repository paths that the image puts under /opt/reelbox."""
    copied = set()
    for sources, destination in copy_instructions(containerfile_text):
        target = PurePosixPath(destination)
        if API_ROOT != target and API_ROOT not in target.parents:
            continue
        for source in sources:
            copied.update(
                path.relative_to(repo_root).as_posix()
                for path in repo_root.glob(source)
                if path.is_file()
            )
    return copied


def api_imports(module_path):
    """Return the server and shared modules that one module imports."""
    tree = ast.parse(module_path.read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            base = node.module
            names.add(base)
            names.update(f"{base}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
    return {name for name in names if name.split(".")[0] in API_PACKAGES}


def module_file(name, repo_root):
    """Return the repository path of a module, or None for a name in a module."""
    parts = name.split(".")
    candidates = [
        PurePosixPath(*parts).with_suffix(".py"),
        PurePosixPath(*parts, "__init__.py"),
    ]
    for candidate in candidates:
        if (repo_root / candidate).is_file():
            return candidate.as_posix()
    return None


def modules_of_api(repo_root):
    """Return every module file that `python -m server` loads."""
    pending = ["server/__main__.py", "server/__init__.py"]
    seen = set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        for name in api_imports(repo_root / path):
            found = module_file(name, repo_root)
            if found is not None:
                pending.append(found)
    return seen


class ImageFilesTests(unittest.TestCase):
    def test_image_copies_each_module_of_the_api(self):
        """id: ADR-2026-12-14-vyu"""
        copied = files_in_api_root((ROOT / "Containerfile").read_text(), ROOT)
        missing = sorted(modules_of_api(ROOT) - copied)
        self.assertEqual(missing, [])
        self.assertIn("server/media_range.py", copied)

    def test_image_holds_the_command_that_the_routes_run(self):
        """id: ADR-2026-12-23-8ka"""
        copied = files_in_api_root((ROOT / "Containerfile").read_text(), ROOT)
        self.assertLessEqual({"reelbox", "server/reelbox"}, copied)

    def test_make_run_publishes_the_port_of_the_contract(self):
        """id: ADR-2026-12-23-8ka"""
        makefile = (ROOT / "Makefile").read_text()
        host_port = re.search(r"^HOST_PORT = (\d+)$", makefile, re.MULTILINE)
        url = json.loads((ROOT / "shared/openapi.json").read_text())["servers"][0]
        self.assertEqual(url["url"], f"https://127.0.0.1:{host_port.group(1)}")

    def test_a_fixed_copy_list_misses_a_new_module(self):
        """id: ADR-2026-12-14-vyu"""
        containerfile = "COPY server/__init__.py server/__main__.py server/api.py \\\n    /opt/reelbox/server/\n"
        copied = files_in_api_root(containerfile, ROOT)
        self.assertIn("server/media_range.py", modules_of_api(ROOT) - copied)


if __name__ == "__main__":
    sys.exit(unittest.main())
