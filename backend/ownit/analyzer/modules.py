"""Which file does "import a.b" mean? Answers from the file tree only."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import PurePosixPath

STDLIB = sys.stdlib_module_names


@dataclass(frozen=True)
class Found:
    path: str  # "a/b.py", "a/__init__.py", or "a/" for a folder without __init__.py
    root: str  # the import root it was found from ("" is the repo root)
    certain: bool


def _join(root: str, rest: str) -> str:
    return f"{root}/{rest}" if root else rest


class ModuleIndex:
    def __init__(self, paths: list[str]) -> None:
        self.files = set(paths)
        self.dirs: set[str] = set()
        for path in paths:
            for parent in PurePosixPath(path).parents:
                if str(parent) != ".":
                    self.dirs.add(str(parent))

    def at(self, base: str) -> str | None:
        """The module at a slash path without suffix."""
        if f"{base}/__init__.py" in self.files:
            return f"{base}/__init__.py"
        if f"{base}.py" in self.files:
            return f"{base}.py"
        if base in self.dirs:
            return f"{base}/"
        return None

    def _roots(self, file: str) -> list[str]:
        """Folders Python could be started from, most likely first."""
        parents = [str(p) if str(p) != "." else "" for p in PurePosixPath(file).parents]
        packages = [p for p in parents if p and f"{p}/__init__.py" in self.files]
        likely = [p for p in parents if p not in packages]
        ordered: list[str] = []
        for parent in likely:
            for root in (parent, _join(parent, "src")):
                if root == "" or root in self.dirs:
                    ordered.append(root)
        return ordered + packages

    def absolute(self, file: str, dotted: str) -> Found | None:
        rest = dotted.replace(".", "/")
        hits: dict[str, str] = {}
        for root in self._roots(file):
            path = self.at(_join(root, rest))
            if path and path.endswith("/") and f"{root}/__init__.py" in self.files:
                continue  # a plain folder inside a package never hides an installed package
            if path and path not in hits:
                hits[path] = root
        if not hits:
            return None
        real = {p: r for p, r in hits.items() if not p.endswith("/")} or hits
        path, root = next(iter(real.items()))
        top = dotted.split(".")[0]
        # A package folder is only on sys.path when a script inside it is run directly.
        odd_root = f"{root}/__init__.py" in self.files if root else False
        certain = len(real) == 1 and not odd_root and not (top in STDLIB and "." not in dotted)
        return Found(path, root, certain)

    def relative(self, file: str, level: int, dotted: str) -> Found | None:
        folder = PurePosixPath(file).parent
        for _ in range(level - 1):
            if str(folder) == ".":
                return None
            folder = folder.parent
        base = "" if str(folder) == "." else str(folder)
        target = _join(base, dotted.replace(".", "/")) if dotted else base
        path = self.at(target) if target else None
        return Found(path, self.package_root(file), True) if path else None

    def package_root(self, file: str) -> str:
        """The folder above the outermost package that contains file."""
        folder = PurePosixPath(file).parent
        while str(folder) != "." and f"{folder}/__init__.py" in self.files:
            folder = folder.parent
        return "" if str(folder) == "." else str(folder)

    def child(self, module: str, name: str) -> str | None:
        """Submodule `name` of a package path."""
        if module.endswith("/__init__.py"):
            return self.at(module.removesuffix("/__init__.py") + "/" + name)
        if module.endswith("/"):
            return self.at(module + name)
        return None

    def package_inits(self, module: str, root: str) -> list[str]:
        """The __init__.py files Python runs before it runs `module`, outermost first."""
        inner = module[len(root) + 1:] if root and module.startswith(root + "/") else module
        parts = inner.rstrip("/").split("/")[:-1]
        found, current = [], root
        for part in parts:
            current = _join(current, part)
            if f"{current}/__init__.py" in self.files:
                found.append(f"{current}/__init__.py")
        return [path for path in found if path != module]
