"""Verify released model bundles against the independent SHA-256 pins.

The bundle's `.metadata.json` sidecar stores an `artifact_sha256`, but that
sidecar travels with the artifact and is therefore a self-consistency check,
not a trust anchor. This module reads the *independent* pins in
`models/MODEL_PINS.sha256` and fails when a bundle's actual bytes drift from
the pinned digest -- even if its own sidecar was updated to match. The model
bundle itself is git-ignored, so in a normal checkout the pinned paths are
absent and this only validates the pin file format; the check becomes a real
drift gate wherever a release bundle is present (a local release copy, or the
downloaded bundle in the release-provenance workflow).

Only the Python standard library is used, so it can run in CI without
installing the project or deserializing the model pickle.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_PIN_FILE = Path("models/MODEL_PINS.sha256")


class ModelPinError(ValueError):
    """A model bundle drifted from its pinned digest, or a pin is malformed."""


def load_pins(pin_file: Path = _PIN_FILE) -> dict[str, str]:
    """Parse `<hex-digest>  <path>` pin lines into {path: sha256}."""
    if not pin_file.is_file():
        raise ModelPinError(f"Model pin file is missing: {pin_file}")
    pins: dict[str, str] = {}
    for line_number, raw in enumerate(pin_file.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # sha256sum format: `<digest><two spaces><path>`. Accept one or two spaces.
        match = re.match(r"^([0-9a-fA-F]{64})[ \t]+([^ \t]+)$", line)
        if not match:
            raise ModelPinError(
                f"{pin_file}:{line_number}: malformed pin line "
                f"(expected '<64-hex-sha256>  <bundle-path>'): {raw!r}"
            )
        digest, path = match.group(1).lower(), match.group(2)
        if path in pins and pins[path] != digest:
            raise ModelPinError(f"{pin_file}:{line_number}: duplicate path with different digests: {path}")
        pins[path] = digest
    if not pins:
        raise ModelPinError(f"{pin_file}: no model pins found")
    return pins


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sidecar_digest(bundle_path: Path) -> str | None:
    """Return the artifact_sha256 recorded in the same-stem metadata sidecar, if any."""
    sidecar = bundle_path.with_suffix(".metadata.json")
    if not sidecar.is_file():
        return None
    try:
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(metadata, dict):
        return None
    value = metadata.get("artifact_sha256")
    if isinstance(value, str) and _SHA256_RE.fullmatch(value):
        return value.lower()
    return None


def verify_bundle(bundle: Path, expected: str) -> None:
    actual = sha256_of(bundle)
    if actual != expected:
        raise ModelPinError(
            f"Model bundle drifted from its pinned SHA-256: {bundle}\n"
            f"  pinned:  {expected}\n"
            f"  actual:  {actual}\n"
            "Update models/MODEL_PINS.sha256 only when deliberately publishing "
            "a new release bundle, or re-train/re-serialize the artifact to match."
        )
    sidecar = sidecar_digest(bundle)
    if sidecar is not None and sidecar != expected:
        raise ModelPinError(
            f"Model bundle sidecar disagrees with the independent pin: {bundle}\n"
            f"  pin:      {expected}\n"
            f"  sidecar:  {sidecar}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bundle",
        type=Path,
        help="Explicit bundle to verify against its pin (used by release tooling).",
    )
    parser.add_argument(
        "--pin-file",
        type=Path,
        default=_PIN_FILE,
        help="Path to the pin file (default: %(default)s).",
    )
    args = parser.parse_args(argv)

    try:
        pins = load_pins(args.pin_file)
        checked: list[str] = []
        if args.bundle is not None:
            key = str(args.bundle)
            # Match by exact path, then by the bundle's file name across any pin
            # entry, so release tooling can point at a downloaded bundle in any
            # directory regardless of the operator disk convention.
            expected = pins.get(key) or pins.get(key.removeprefix("./"))
            if expected is None:
                for pin_path, digest in pins.items():
                    if Path(pin_path).name == args.bundle.name:
                        expected = digest
                        break
            if expected is None:
                raise ModelPinError(f"No pin entry matches bundle {key}")
            verify_bundle(args.bundle, expected)
            checked.append(key)
        else:
            for path, expected in sorted(pins.items()):
                bundle = Path(path)
                if bundle.is_file():
                    verify_bundle(bundle, expected)
                    checked.append(path)
                # Absent bundles (the normal CI checkout) are skipped: the model
                # artifact is git-ignored, so a missing file is not a drift.
    except ModelPinError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    if checked:
        print("Verified model bundle(s):")
        for path in checked:
            print(f"  {path}")
    else:
        print("No model bundles present to verify; pin file format is valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())