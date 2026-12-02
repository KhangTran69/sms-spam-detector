"""Additional startup CLI boundary tests."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from api import cli


@pytest.mark.parametrize("port", ["0", "-1", "65536", "not-a-number"])
def test_cli_rejects_invalid_ports_before_starting_server(monkeypatch, capsys, port: str):
    monkeypatch.setattr(cli, "missing_runtime_dependencies", lambda: [])
    monkeypatch.setitem(
        sys.modules,
        "uvicorn",
        SimpleNamespace(run=lambda *args, **kwargs: pytest.fail("server must not start")),
    )

    with pytest.raises(SystemExit) as raised:
        cli.main(["--port", port])

    assert raised.value.code == 2
    assert "port" in capsys.readouterr().err.lower()
