from __future__ import annotations

import plistlib
from types import SimpleNamespace
from urllib.error import HTTPError, URLError

import pytest

from api import macos_service


def test_install_writes_user_local_agent_without_message_arguments(monkeypatch, tmp_path) -> None:
    agent = tmp_path / "LaunchAgents" / "com.ph.smsd.plist"
    monkeypatch.setattr(macos_service, "launch_agent_path", lambda: agent)
    monkeypatch.setattr(macos_service.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(macos_service.Path, "cwd", lambda: tmp_path / "checkout")
    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    calls = []

    def launchctl(arguments):
        calls.append(arguments)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(macos_service, "_loaded", lambda: False)
    monkeypatch.setattr(macos_service, "_launchctl", launchctl)
    monkeypatch.setattr("src.predict.default_model_path", lambda: tmp_path / "models" / "trusted.pkl")

    assert macos_service.main(["install", "--port", "8123"]) == 0
    definition = plistlib.loads(agent.read_bytes())
    assert definition["Label"] == macos_service.LABEL
    assert definition["ProgramArguments"][-2:] == ["--port", "8123"]
    assert definition["ProgramArguments"][2] == "api.cli"
    assert definition["WorkingDirectory"] == str(tmp_path / "checkout")
    assert definition["EnvironmentVariables"]["SMSD_MODEL_PATH"].endswith("models/trusted.pkl")
    assert definition["KeepAlive"] == {"SuccessfulExit": False}
    assert "StandardErrorPath" in definition
    assert calls == [["bootstrap", f"gui/{macos_service.os.getuid()}", str(agent)]]
    assert macos_service._configured_port(agent) == 8123


def test_restart_reloads_an_installed_agent(monkeypatch, tmp_path) -> None:
    agent = tmp_path / "com.ph.smsd.plist"
    agent.write_text("plist", encoding="utf-8")
    monkeypatch.setattr(macos_service, "launch_agent_path", lambda: agent)
    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    state = {"loaded": True}
    monkeypatch.setattr(macos_service, "_loaded", lambda: state["loaded"])
    calls = []

    def launchctl(arguments):
        calls.append(arguments)
        if arguments[0] == "bootout":
            state["loaded"] = False
        elif arguments[0] == "bootstrap":
            state["loaded"] = True
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(macos_service, "_launchctl", launchctl)
    assert macos_service.main(["restart"]) == 0
    domain = f"gui/{macos_service.os.getuid()}"
    assert calls == [["bootout", domain, str(agent)], ["bootstrap", domain, str(agent)]]


def test_uninstall_removes_agent_after_stopping(monkeypatch, tmp_path) -> None:
    agent = tmp_path / "com.ph.smsd.plist"
    agent.write_text("plist", encoding="utf-8")
    monkeypatch.setattr(macos_service, "launch_agent_path", lambda: agent)
    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    monkeypatch.setattr(macos_service, "_loaded", lambda: True)
    monkeypatch.setattr(macos_service, "_launchctl", lambda _args: SimpleNamespace(returncode=0, stdout="", stderr=""))

    assert macos_service.main(["uninstall"]) == 0
    assert not agent.exists()


def test_status_distinguishes_loaded_process_from_model_readiness(monkeypatch, tmp_path, capsys) -> None:
    agent = tmp_path / "com.ph.smsd.plist"
    agent.write_bytes(plistlib.dumps({"ProgramArguments": ["python", "-m", "api.cli", "--port", "8124"]}))
    monkeypatch.setattr(macos_service, "launch_agent_path", lambda: agent)
    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    monkeypatch.setattr(
        macos_service, "_launchctl", lambda _args: SimpleNamespace(returncode=0, stdout="loaded", stderr="")
    )

    class Healthy:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def check_url(url, timeout):
        assert timeout in {1, 2}
        if url.endswith("/health"):
            return Healthy()
        raise HTTPError(url, 503, "model unavailable", {}, None)

    monkeypatch.setattr(macos_service, "urlopen", check_url)
    assert macos_service.main(["status"]) == 1
    output = capsys.readouterr().out
    assert "LaunchAgent is loaded" in output
    assert "API: reachable" in output
    assert "Model: unavailable" in output


def test_launchctl_wrapper_never_raises_on_command_failure(monkeypatch) -> None:
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=1, stdout="", stderr="service missing")

    monkeypatch.setattr(macos_service.subprocess, "run", run)

    result = macos_service._launchctl(["print", "gui/501/com.ph.smsd"])

    assert result.returncode == 1
    assert calls == [
        (
            ["launchctl", "print", "gui/501/com.ph.smsd"],
            {"capture_output": True, "text": True, "check": False},
        )
    ]


def test_load_state_uses_launchctl_result(monkeypatch) -> None:
    monkeypatch.setattr(macos_service.os, "getuid", lambda: 501)
    monkeypatch.setattr(
        macos_service,
        "_launchctl",
        lambda arguments: SimpleNamespace(returncode=0 if arguments[0] == "print" else 1),
    )

    assert macos_service._domain() == "gui/501"
    assert macos_service._loaded() is True


@pytest.mark.parametrize(
    "definition",
    [
        {},
        {"ProgramArguments": ["python", "--port"]},
        {"ProgramArguments": ["python", "--port", "invalid"]},
    ],
)
def test_configured_port_falls_back_for_malformed_agent_files(tmp_path, definition) -> None:
    agent = tmp_path / "agent.plist"
    agent.write_bytes(plistlib.dumps(definition))

    assert macos_service._configured_port(agent) == 8000


def test_configured_port_falls_back_for_invalid_plist_and_missing_file(tmp_path) -> None:
    invalid = tmp_path / "invalid.plist"
    invalid.write_bytes(b"not a plist")

    assert macos_service._configured_port(invalid) == 8000
    assert macos_service._configured_port(tmp_path / "missing.plist") == 8000


def test_start_requires_installed_agent_and_handles_kickstart_failure(monkeypatch, tmp_path, capsys) -> None:
    agent = tmp_path / "agent.plist"
    monkeypatch.setattr(macos_service, "_loaded", lambda: True)
    monkeypatch.setattr(
        macos_service,
        "_launchctl",
        lambda arguments: SimpleNamespace(returncode=1, stdout="", stderr=""),
    )

    assert macos_service._start(agent) == 1
    assert "Run `smsd-macos-service install` first" in capsys.readouterr().err

    agent.touch()
    assert macos_service._start(agent) == 1
    assert "launchctl could not start the detector" in capsys.readouterr().err


def test_stop_loaded_agent_reports_failure_and_success(monkeypatch, tmp_path, capsys) -> None:
    agent = tmp_path / "agent.plist"
    monkeypatch.setattr(macos_service, "_loaded", lambda: True)
    monkeypatch.setattr(
        macos_service,
        "_launchctl",
        lambda arguments: SimpleNamespace(returncode=1, stdout="", stderr="busy"),
    )

    assert macos_service._stop(agent) == 1
    assert "busy" in capsys.readouterr().err


def test_platform_and_port_validation_happen_before_agent_access(monkeypatch, capsys) -> None:
    monkeypatch.setattr(macos_service.sys, "platform", "linux")
    monkeypatch.setattr(
        macos_service,
        "launch_agent_path",
        lambda: pytest.fail("non-macOS must not access LaunchAgents"),
    )
    assert macos_service.main(["start"]) == 2
    assert "must run on macOS" in capsys.readouterr().err

    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    with pytest.raises(SystemExit) as error:
        macos_service.main(["install", "--port", "0"])
    assert error.value.code == 2


def test_lifecycle_actions_and_failures_do_not_start_after_failed_stop(monkeypatch, capsys) -> None:
    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    monkeypatch.setattr(macos_service, "launch_agent_path", lambda: macos_service.Path("/unused/agent.plist"))
    monkeypatch.setattr(macos_service, "_stop", lambda path: 1)
    monkeypatch.setattr(macos_service, "_start", lambda path: pytest.fail("must not start after failed stop"))

    assert macos_service.main(["restart"]) == 1
    assert macos_service.main(["uninstall"]) == 1


def test_uninstall_removes_agent_file(monkeypatch, tmp_path, capsys) -> None:
    agent = tmp_path / "agent.plist"
    agent.touch()
    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    monkeypatch.setattr(macos_service, "launch_agent_path", lambda: agent)
    monkeypatch.setattr(macos_service, "_stop", lambda path: 0)

    assert macos_service.main(["uninstall"]) == 0

    assert not agent.exists()
    assert "uninstalled" in capsys.readouterr().out


def test_status_stopped_and_api_unreachable_are_distinct(monkeypatch, tmp_path, capsys) -> None:
    agent = tmp_path / "agent.plist"
    agent.write_bytes(plistlib.dumps({"ProgramArguments": ["python", "-m", "api.cli", "--port", "9876"]}))
    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    monkeypatch.setattr(macos_service, "launch_agent_path", lambda: agent)
    monkeypatch.setattr(
        macos_service,
        "_launchctl",
        lambda arguments: SimpleNamespace(returncode=1, stdout="", stderr=""),
    )

    assert macos_service.main(["status"]) == 1
    assert "LaunchAgent is stopped" in capsys.readouterr().out

    monkeypatch.setattr(
        macos_service,
        "_launchctl",
        lambda arguments: SimpleNamespace(returncode=0, stdout="", stderr=""),
    )

    def offline(*args, **kwargs):
        raise OSError("offline")

    monkeypatch.setattr(macos_service, "urlopen", offline)
    assert macos_service.main(["status"]) == 1
    output = capsys.readouterr().out
    assert "LaunchAgent is loaded" in output
    assert "Detector API: unavailable at 127.0.0.1:9876" in output


def test_status_ready_and_readiness_failure_paths(monkeypatch, tmp_path, capsys) -> None:
    agent = tmp_path / "agent.plist"
    agent.touch()
    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    monkeypatch.setattr(macos_service, "launch_agent_path", lambda: agent)
    monkeypatch.setattr(
        macos_service,
        "_launchctl",
        lambda arguments: SimpleNamespace(returncode=0, stdout="", stderr=""),
    )

    class Healthy:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(macos_service, "urlopen", lambda url, timeout: Healthy())
    assert macos_service.main(["status"]) == 0
    assert "Model: ready (HTTP 200)" in capsys.readouterr().out

    def readiness_unavailable(url, timeout):
        if url.endswith("/health"):
            return Healthy()
        raise HTTPError(url, 503, "not ready", {}, None)

    monkeypatch.setattr(macos_service, "urlopen", readiness_unavailable)
    assert macos_service.main(["status"]) == 1
    assert "Model: unavailable (HTTP 503)" in capsys.readouterr().out

    def readiness_network_error(url, timeout):
        if url.endswith("/health"):
            return Healthy()
        raise URLError("starting")

    monkeypatch.setattr(macos_service, "urlopen", readiness_network_error)
    assert macos_service.main(["status"]) == 1
    assert "Model: readiness check failed" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("failure", "expected_code", "message"),
    [
        (FileNotFoundError("launchctl missing"), 2, "Install Xcode command-line tools"),
        (OSError("permission denied"), 1, "Cannot manage the LaunchAgent"),
    ],
)
def test_main_reports_filesystem_failures_without_traceback(
    monkeypatch, capsys, failure, expected_code, message
) -> None:
    monkeypatch.setattr(macos_service.sys, "platform", "darwin")
    monkeypatch.setattr(macos_service, "launch_agent_path", lambda: macos_service.Path("/unused/agent.plist"))

    def fail(_path):
        raise failure

    monkeypatch.setattr(macos_service, "_start", fail)

    assert macos_service.main(["start"]) == expected_code
    assert message in capsys.readouterr().err
