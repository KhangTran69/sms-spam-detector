"""Startup checks for the local server command."""

from __future__ import annotations

import errno
import socket
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from api import cli


def test_cli_reports_missing_runtime_dependencies_before_startup(monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli, "missing_runtime_dependencies", lambda: ["uvicorn", "fastapi"])
    called = False

    def run_server(*args, **kwargs):
        nonlocal called
        called = True

    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=run_server))

    assert cli.main([]) == 2
    assert not called
    error = capsys.readouterr().err
    assert "uvicorn, fastapi" in error
    assert "make dev-install" in error


def test_cli_warns_about_missing_model_but_keeps_ui_available(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(cli, "missing_runtime_dependencies", lambda: [])
    missing_model = tmp_path / "missing-model.pkl"
    monkeypatch.setattr("src.predict.default_model_path", lambda: missing_model)
    calls = []
    monkeypatch.setitem(
        sys.modules, "uvicorn", SimpleNamespace(run=lambda *args, **kwargs: calls.append((args, kwargs)))
    )
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()

    assert cli.main(["--host", "127.0.0.1", "--port", str(port), "--reload"]) == 0
    assert calls == [
        (
            ("api.main:app",),
            {"host": "127.0.0.1", "port": port, "reload": True, "access_log": False, "proxy_headers": False},
        )
    ]
    error = capsys.readouterr().err
    assert str(missing_model) in error
    assert "web UI and health endpoint will start" in error
    assert "SMSD_MODEL_PATH" in error


def test_cli_explains_port_conflict(monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli, "missing_runtime_dependencies", lambda: [])
    monkeypatch.setattr("src.predict.default_model_path", lambda: Path(__file__))

    def address_in_use(*args, **kwargs):
        raise OSError(errno.EADDRINUSE, "address already in use")

    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=address_in_use))

    assert cli.main(["--port", "8000"]) == 1
    assert "port is already in use" in capsys.readouterr().err


def test_cli_detects_an_actually_occupied_port(monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli, "missing_runtime_dependencies", lambda: [])
    monkeypatch.setattr("src.predict.default_model_path", lambda: Path(__file__))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    try:
        assert cli.main(["--host", "127.0.0.1", "--port", str(port)]) == 1
        assert "port is already in use" in capsys.readouterr().err
    finally:
        listener.close()


def test_dependency_discovery_handles_unimportable_packages(monkeypatch):
    def find_spec(name):
        if name == "numpy":
            raise ValueError("bad module specification")
        if name == "pandas":
            return None
        return object()

    monkeypatch.setattr(cli.importlib.util, "find_spec", find_spec)
    assert cli.missing_runtime_dependencies() == ["numpy", "pandas"]


def test_dependency_discovery_treats_import_errors_as_missing(monkeypatch):
    def find_spec(name):
        if name == "sklearn":
            raise ImportError("broken optional import")
        return object()

    monkeypatch.setattr(cli.importlib.util, "find_spec", find_spec)

    assert cli.missing_runtime_dependencies() == ["scikit-learn"]


def test_cli_rejects_unsupported_python_before_dependency_or_server_work(monkeypatch, capsys):
    monkeypatch.setattr(cli.sys, "version_info", (3, 10, 14))
    monkeypatch.setattr(
        cli,
        "missing_runtime_dependencies",
        lambda: pytest.fail("dependency discovery must not run on an unsupported interpreter"),
    )

    assert cli.main([]) == 2
    assert "Python 3.11 or newer" in capsys.readouterr().err


def test_cli_reports_predict_import_failure_without_starting(monkeypatch, capsys):
    import builtins

    monkeypatch.setattr(cli, "missing_runtime_dependencies", lambda: [])
    real_import = builtins.__import__

    def fail_predict_import(name, *args, **kwargs):
        if name == "src.predict":
            raise ModuleNotFoundError("No module named 'joblib'", name="joblib")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fail_predict_import)

    assert cli.main([]) == 2
    error = capsys.readouterr().err
    assert "'joblib'" in error
    assert "pip install -r requirements.txt" in error


def test_cli_reports_predict_import_failure_without_package_name(monkeypatch, capsys):
    import builtins

    monkeypatch.setattr(cli, "missing_runtime_dependencies", lambda: [])
    real_import = builtins.__import__

    def fail_predict_import(name, *args, **kwargs):
        if name == "src.predict":
            raise ModuleNotFoundError("runtime dependency unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fail_predict_import)

    assert cli.main([]) == 2
    assert "a runtime dependency" in capsys.readouterr().err


def test_cli_reraises_unexpected_preflight_os_errors(monkeypatch):
    monkeypatch.setattr(cli, "missing_runtime_dependencies", lambda: [])
    monkeypatch.setattr("src.predict.default_model_path", lambda: Path(__file__))
    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=lambda *args, **kwargs: None))

    def permission_denied(*_args, **_kwargs):
        raise OSError(errno.EACCES, "permission denied")

    monkeypatch.setattr(cli.socket, "getaddrinfo", permission_denied)

    with pytest.raises(OSError, match="permission denied"):
        cli.main(["--port", "8000"])


def test_cli_reraises_unexpected_uvicorn_os_errors(monkeypatch):
    monkeypatch.setattr(cli, "missing_runtime_dependencies", lambda: [])
    monkeypatch.setattr("src.predict.default_model_path", lambda: Path(__file__))

    def permission_denied(*_args, **_kwargs):
        raise OSError(errno.EACCES, "permission denied")

    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=permission_denied))
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()

    with pytest.raises(OSError, match="permission denied"):
        cli.main(["--host", "127.0.0.1", "--port", str(port)])
