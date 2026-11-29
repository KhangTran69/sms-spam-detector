"""Restrictive local-storage helpers for consented private data."""

from __future__ import annotations

import contextlib
import os
import stat
from pathlib import Path


def ensure_private_directory(path: str | Path) -> Path:
    """Create a directory with owner-only permissions or reject an unsafe one.

    Existing directories are never chmodded: callers may pass shared system
    paths such as ``/tmp``, and changing those permissions would affect other
    applications. Choose a dedicated private child directory instead.
    """
    directory = Path(path).expanduser().resolve()
    missing: list[Path] = []
    parent = directory
    while not parent.exists():
        missing.append(parent)
        parent = parent.parent
    for item in reversed(missing):
        item.mkdir(mode=0o700, exist_ok=True)
    if os.name == "posix":
        try:
            permissions = stat.S_IMODE(directory.stat().st_mode)
        except OSError as exc:
            raise ValueError("Private data directory permissions could not be checked.") from exc
        if permissions & 0o077:
            raise ValueError("Private data directory must have restrictive permissions (owner access only).")
    return directory


def sync_private_directory(directory: Path) -> None:
    """Persist directory-entry changes on platforms supporting directory fsync."""
    if os.name == "posix":
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def publish_private_file(temporary: Path, destination: Path) -> None:
    """Publish a fully fsynced staged file exclusively, then sync its directory.

    Requires an isolated owner-only directory and a same-directory temporary.
    No existing destination is overwritten. A hard crash between link and
    unlink can still leave an orphan; this is not a filesystem transaction.
    """
    if temporary.parent != destination.parent:
        raise ValueError("Private staging and destination must share a directory.")
    identity = temporary.stat()
    if not stat.S_ISREG(identity.st_mode) or identity.st_nlink != 1:
        raise ValueError("Private staging must be a regular unshared file.")
    if os.name == "posix" and identity.st_mode & 0o077:
        raise ValueError("Private staging permissions are required.")
    os.link(temporary, destination)
    try:
        temporary.unlink()
        sync_private_directory(destination.parent)
    except OSError:
        # Only remove the inode this invocation linked; an existing or
        # concurrently replaced path is never deliberately removed.
        with contextlib.suppress(OSError):
            if os.path.samestat(destination.stat(), identity):
                destination.unlink()
                sync_private_directory(destination.parent)
        raise
