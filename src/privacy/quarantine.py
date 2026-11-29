"""Quarantine an explicitly selected, stopped private publication workspace.

This tool moves the whole workspace, including possible valid files, without
opening any member. It never deletes files or authenticates their contents.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from src.privacy.storage import ensure_private_directory, sync_private_directory

ROOT = Path(__file__).resolve().parents[2]


def quarantine_workspace(workspace: Path, quarantine_root: Path, *, isolated: bool = False) -> dict[str, object]:
    if isolated is not True:
        raise ValueError("Confirm the dedicated workspace and all writers are isolated.")
    # Do not resolve a symlink supplied as the workspace itself.
    if workspace.is_symlink() or not workspace.is_dir():
        raise ValueError("A real existing private workspace is required.")
    source = workspace.expanduser().resolve()
    target = quarantine_root.expanduser().resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError("Workspace and quarantine root must be separate.")
    if any(path == ROOT or ROOT in path.parents or path in ROOT.parents for path in (source, target)):
        raise ValueError("Quarantine requires dedicated storage outside the repository.")
    ensure_private_directory(source)
    ensure_private_directory(source.parent)
    ensure_private_directory(target)
    if source.stat().st_dev != target.stat().st_dev:
        raise ValueError("Quarantine requires the same filesystem.")
    container = Path(tempfile.mkdtemp(prefix="quarantine-", dir=target))
    try:
        os.rename(source, container / "payload")
    except OSError:
        container.rmdir()
        raise
    # A sync failure after the rename is ambiguous. Do not move the
    # workspace back or delete it, since that could undo quarantine.
    durable = True
    try:
        for directory in (container, source.parent, target):
            sync_private_directory(directory)
    except OSError:
        durable = False
    return {
        "status": "workspace_quarantined" if durable else "quarantine_sync_uncertain",
        "directory_sync_completed": durable,
        "quarantine_id": container.name,
        "members_opened": False,
        "files_deleted": False,
        "safe_for_reuse": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--quarantine-root", type=Path, required=True)
    parser.add_argument("--confirm-isolated-workspace", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = quarantine_workspace(args.workspace, args.quarantine_root, isolated=args.confirm_isolated_workspace)
    except (OSError, ValueError):
        print(json.dumps({"status": "quarantine_refused"}), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0 if report["directory_sync_completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
