"""Explicit HTTP authority and operator-token policy for a gateway-backed origin."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit


def valid_operator_token(value: str, *, minimum_length: int = 32) -> bool:
    return minimum_length <= len(value) <= 512 and "," not in value and all(33 <= ord(char) <= 126 for char in value)


def normalize_authority(value: str) -> str:
    """Validate an exact host[:port], never a wildcard or forwarding chain."""
    if (
        not 1 <= len(value) <= 260
        or any(not 33 <= ord(char) <= 126 for char in value)
        or any(char in value for char in "/\\?#@%*,")
        or value.endswith(":")
    ):
        raise ValueError("Invalid trusted authority.")
    try:
        parsed = urlsplit("//" + value)
        host, port = parsed.hostname, parsed.port
        if not host or port == 0:
            raise ValueError
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            if not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in host.split(".")):
                raise ValueError from None
            normalized = host
        else:
            normalized = f"[{address.compressed}]" if address.version == 6 else address.compressed
        # Reject unusual syntax that urlsplit might otherwise reinterpret.
        expected = normalized + (f":{port}" if port is not None else "")
        if expected != value.lower():
            raise ValueError
        return expected
    except ValueError:
        raise ValueError("Invalid trusted authority.") from None


def trusted_authorities(raw: str) -> frozenset[str]:
    return frozenset(normalize_authority(item.strip()) for item in raw.split(",") if item.strip())


def normalize_origin(value: str) -> str:
    if any(not 33 <= ord(char) <= 126 for char in value) or "?" in value or "#" in value:
        raise ValueError("Invalid public browser origin.")
    try:
        parsed = urlsplit(value)
        if parsed.scheme != "https" or parsed.path or not parsed.netloc:
            raise ValueError
        authority = normalize_authority(parsed.netloc)
        if authority.endswith(":443"):
            authority = authority[:-4]
        return "https://" + authority
    except ValueError:
        raise ValueError("Invalid public browser origin.") from None


def public_origins(raw: str) -> frozenset[str]:
    return frozenset(normalize_origin(item.strip()) for item in raw.split(",") if item.strip())


def boundary_status(
    headers: list[tuple[bytes, bytes]],
    method: str,
    authorities: frozenset[str],
    origins: frozenset[str],
) -> int | None:
    if not authorities:
        return None
    hosts = [value for key, value in headers if key.lower() == b"host"]
    try:
        if len(hosts) != 1 or normalize_authority(hosts[0].decode("ascii")) not in authorities:
            return 400
    except (UnicodeError, ValueError):
        return 400
    if method in {"GET", "HEAD"}:
        return None
    supplied = [value for key, value in headers if key.lower() == b"origin"]
    if not supplied:
        # Direct API clients may omit browser metadata. If a browser declares
        # a cross-origin context, an absent Origin is not authorization.
        sites = [value for key, value in headers if key.lower() == b"sec-fetch-site"]
        return None if not sites or sites == [b"same-origin"] else 403
    try:
        if len(supplied) != 1 or normalize_origin(supplied[0].decode("ascii")) not in origins:
            return 403
    except (UnicodeError, ValueError):
        return 403
    return None
