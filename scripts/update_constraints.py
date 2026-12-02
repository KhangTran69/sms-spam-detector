#!/usr/bin/env python3
"""Regenerate or verify the three supported Python constraint tiers with uv.

The dependency metadata stays in pyproject.toml; the constraints are release
pins only. This command deliberately regenerates all tiers together so a
Dependabot PR cannot update one interpreter and silently leave the others
behind. It never installs packages or changes model artifacts.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_TIERS = ("3.11", "3.12", "3.13")
COMPILE_INPUTS = ("pyproject.toml", "--extra", "dev", "--extra", "redis")
RUNNER = Callable[..., subprocess.CompletedProcess[object]]


def compile_command(uv: str, version: str, output: Path, *, upgrade: bool) -> list[str]:
    """Build the one canonical uv invocation for a single interpreter tier."""
    command = [
        uv,
        "pip",
        "compile",
        *COMPILE_INPUTS,
        "--python-version",
        version,
        "--python-platform",
        "linux",
    ]
    if upgrade:
        command.append("--upgrade")
    command.extend(["-o", str(output)])
    return command


def _normalise_header(text: str, output: Path, expected: Path) -> str:
    """Make temporary-output checks independent of the directory used."""
    return text.replace(str(output), expected.as_posix())


def update_constraints(
    *,
    root: Path = ROOT,
    uv: str = "uv",
    upgrade: bool = False,
    check: bool = False,
    run: RUNNER = subprocess.run,
) -> list[Path]:
    """Update all tiers, or return the tiers whose checked-in pins are stale.

    ``check`` writes only to a temporary directory and returns differing paths.
    The caller receives a path list so tests and the CLI can share one contract.
    """
    constraints_dir = root / "constraints"
    constraints_dir.mkdir(parents=True, exist_ok=True)
    stale: list[Path] = []

    with tempfile.TemporaryDirectory(prefix="smsd-constraints-") as temporary:
        temporary_dir = Path(temporary)
        for version in PYTHON_TIERS:
            relative = Path("constraints") / f"py{version}.txt"
            destination = constraints_dir / f"py{version}.txt"
            output = temporary_dir / f"py{version}.txt" if check else root / relative
            run(
                compile_command(uv, version, output, upgrade=upgrade),
                cwd=root,
                check=True,
                env=os.environ.copy(),
            )
            if not check:
                continue
            if not destination.is_file():
                stale.append(destination)
                continue
            generated = _normalise_header(output.read_text(encoding="utf-8"), output, relative)
            current = _normalise_header(destination.read_text(encoding="utf-8"), destination, relative)
            if generated != current:
                stale.append(destination)
    return stale


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--upgrade",
        action="store_true",
        help="refresh to the newest versions allowed by pyproject.toml (default: preserve pins)",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="fail if any checked-in tier differs from a fresh resolution; write nothing",
    )
    args = parser.parse_args(argv)

    uv = shutil.which("uv")
    if uv is None:
        print("error: uv is required to regenerate constraints (https://docs.astral.sh/uv/)", file=sys.stderr)
        return 2
    try:
        stale = update_constraints(uv=uv, upgrade=args.upgrade, check=args.check)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"constraint regeneration failed: {exc}", file=sys.stderr)
        return 2
    if stale:
        for path in stale:
            print(f"stale constraint file: {path.relative_to(ROOT)}", file=sys.stderr)
        print("run: make constraints (or make upgrade-constraints)", file=sys.stderr)
        return 1
    print("Constraint tiers are current." if args.check else "Regenerated all constraint tiers.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
