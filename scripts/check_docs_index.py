"""Verify every documentation page is reachable from the docs index.

Walks Markdown links transitively from docs/README.md Optionally reports
pages under docs/ that are not reachable (orphans) and broken local links in
the index. Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def _docs_root(root: Path) -> Path:
    return root / "docs"


def _is_external(link: str) -> bool:
    """True for empty, scheme, mailto, and anchor-only link targets."""
    target = link.strip()
    return not target or target.startswith("#") or target.startswith("mailto:") or _SCHEME_RE.match(target) is not None


def _resolve_target(page: Path, target: str) -> Path:
    """Resolve a link target relative to the page that contains it."""
    token = target.strip().split()[0].split("#", 1)[0]
    return (page.parent / token).resolve()


def reachable_docs(root: Path = ROOT) -> set[Path]:
    """Resolved pages reachable from the docs index via local links."""
    docs_root = _docs_root(root).resolve()
    start = (docs_root / "README.md").resolve()
    seen: set[Path] = {start}
    queue = [start]
    while queue:
        page = queue.pop()
        try:
            text = page.read_text(encoding="utf-8")
        except OSError:
            continue
        for target in LINK_RE.findall(text):
            if _is_external(target):
                continue
            resolved = _resolve_target(page, target)
            try:
                resolved.relative_to(docs_root)
            except ValueError:
                continue
            if resolved.suffix in {".md", ".html"} and resolved.exists() and resolved not in seen:
                seen.add(resolved)
                queue.append(resolved)
    return seen


def unreachable_docs(root: Path = ROOT) -> list[Path]:
    """Sorted required docs pages that are not reachable from the index."""
    docs_root = _docs_root(root).resolve()
    reached = reachable_docs(root)
    orphans: list[Path] = []
    for path in docs_root.rglob("*.md"):
        if path.relative_to(docs_root).parts[0] == "superpowers":
            continue
        resolved = path.resolve()
        if resolved not in reached:
            orphans.append(resolved)
    return sorted(orphans)


def broken_index_links(root: Path = ROOT) -> list[str]:
    """Sorted local link targets in the index that do not exist on disk."""
    index = (_docs_root(root) / "README.md").resolve()
    try:
        text = index.read_text(encoding="utf-8")
    except OSError:
        return []
    broken: list[str] = []
    for target in LINK_RE.findall(text):
        if _is_external(target):
            continue
        if not _resolve_target(index, target).exists():
            broken.append(target)
    return sorted(broken)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    index = _docs_root(root) / "README.md"
    if not index.is_file():
        print("error: missing documentation index: docs/README.md", file=sys.stderr)
        return 2
    broken = broken_index_links(root)
    orphans = unreachable_docs(root)
    for target in broken:
        print(f"broken documentation link: {target}", file=sys.stderr)
    for path in orphans:
        print(f"unreachable documentation: {path.relative_to(root)}", file=sys.stderr)
    if broken or orphans:
        return 1
    print(f"Documentation index check passed ({len(reachable_docs(root))} reachable pages).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
