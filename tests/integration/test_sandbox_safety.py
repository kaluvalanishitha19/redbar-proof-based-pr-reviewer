"""Each test runs probe code inside the sandbox. The probe passes only if the limit holds."""

import pytest

from redbar.outcome import Outcome
from redbar.sandbox import run_test

pytestmark = pytest.mark.docker


def assert_probe_passes(code_dir, probe: str) -> None:
    result = run_test(code_dir, probe)
    assert result.outcome == Outcome.PASSED, result.output


def test_network_is_blocked(base_dir):
    assert_probe_passes(
        base_dir,
        """
import socket, pytest

def test_no_network():
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 53), timeout=3)
""",
    )


def test_runs_as_non_root(base_dir):
    assert_probe_passes(
        base_dir,
        """
import os

def test_not_root():
    assert os.getuid() == 65534
""",
    )


def test_filesystem_is_read_only_except_tmp(base_dir):
    assert_probe_passes(
        base_dir,
        """
import pytest

def test_writes():
    for path in ["/work/evil.py", "/etc/evil", "/tests/evil.py"]:
        with pytest.raises(OSError):
            open(path, "w")
    with open("/tmp/ok.txt", "w") as f:
        f.write("fine")
""",
    )


def test_host_environment_variables_do_not_leak(base_dir, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "super-secret")
    assert_probe_passes(
        base_dir,
        """
import os

def test_env_is_clean():
    assert "GROQ_API_KEY" not in os.environ
    assert "super-secret" not in str(os.environ)
""",
    )


def test_fork_bomb_hits_the_process_limit(base_dir):
    assert_probe_passes(
        base_dir,
        """
import subprocess

def test_process_limit():
    started = []
    try:
        for _ in range(500):
            started.append(subprocess.Popen(["sleep", "30"]))
    except OSError:
        pass
    assert len(started) < 64
""",
    )


def test_memory_limit_kills_a_memory_hog(base_dir):
    result = run_test(
        base_dir,
        """
def test_hog():
    blocks = [bytearray(50 * 1024 * 1024) for _ in range(40)]  # about 2 GB
""",
    )
    assert result.outcome != Outcome.PASSED
