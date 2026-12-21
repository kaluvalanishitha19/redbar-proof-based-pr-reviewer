from pathlib import Path

import pytest

from redbar import sandbox
from redbar.sandbox import Limits, SandboxUnavailable, docker_run_args


def test_every_safety_flag_is_present():
    args = docker_run_args(Path("/code"), Path("/t"), "n", "nonce", Limits())
    joined = " ".join(args)
    for flag in [
        "--network none",
        "--user 65534:65534",
        "--read-only",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--memory 512m",
        "--memory-swap 512m",
        "--cpus 1.0",
        "--pids-limit 64",
        "/code:/work:ro",
        "/t:/tests:ro",
    ]:
        assert flag in joined, flag
    assert "/tmp:rw,noexec,nosuid,size=64m" in args


def test_only_the_nonce_is_passed_as_environment():
    args = docker_run_args(Path("/code"), Path("/t"), "n", "nonce", Limits())
    env_values = [args[i + 1] for i, arg in enumerate(args) if arg in ("-e", "--env", "--env-file")]
    assert env_values == ["REDBAR_NONCE=nonce"]


def test_missing_docker_raises_instead_of_running_locally(monkeypatch):
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: None)
    with pytest.raises(SandboxUnavailable):
        sandbox.run_test(Path("/code"), "def test_x(): pass")
