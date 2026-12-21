"""Runs one generated pytest file against a repo snapshot inside Docker.

Pull request code is untrusted, so every run uses a fresh container with
no network, a non-root user, a read-only filesystem, a small temp folder,
no Linux capabilities, and limits on memory, CPU, processes and time.
There is deliberately no code path that runs tests outside Docker.
"""

import os
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel

from redbar.outcome import RunResult, classify

IMAGE = "redbar-sandbox:2"
IMAGE_DIR = Path(__file__).parent / "sandbox_image"
TEST_FILE = "test_redbar.py"
# Only these host variables reach the docker CLI itself, never the container.
DOCKER_CLI_ENV = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_CONFIG")


class SandboxUnavailable(RuntimeError):
    """Docker is missing or not running. Redbar refuses to run code without it."""


class Limits(BaseModel):
    timeout_s: float = 60
    memory_mb: int = 512
    cpus: float = 1.0
    pids: int = 64
    tmp_mb: int = 64


def ensure_docker() -> None:
    if shutil.which("docker") is None:
        raise SandboxUnavailable("docker command not found")
    check = _docker(["version", "--format", "{{.Server.Version}}"], timeout=20)
    if check.returncode != 0:
        raise SandboxUnavailable(f"docker daemon not reachable: {check.stderr.strip()}")


def ensure_image() -> None:
    """Build the sandbox image if it is missing. Only this step uses the network.

    Bump the tag in IMAGE whenever the Dockerfile changes, so a stale image is never reused.
    """
    ensure_docker()
    if _docker(["image", "inspect", IMAGE], timeout=20).returncode == 0:
        return
    result = _docker(["build", "-t", IMAGE, str(IMAGE_DIR)], timeout=600)
    if result.returncode != 0:
        raise SandboxUnavailable(f"image build failed: {result.stderr[-2000:]}")


def docker_run_args(code_dir: Path, tests_dir: Path, name: str, nonce: str, limits: Limits) -> list[str]:
    """The full `docker run` command. Every safety setting lives in this list."""
    # fmt: off
    return [
        "run", "--rm", "--name", name,
        "--network", "none",                       # no network at all
        "--user", "65534:65534",                   # "nobody", not root
        "--read-only",                             # filesystem is read-only...
        "--tmpfs", f"/tmp:rw,noexec,nosuid,size={limits.tmp_mb}m",  # ...except a small /tmp
        "--cap-drop", "ALL",                       # no Linux capabilities
        "--security-opt", "no-new-privileges",     # setuid binaries can't gain privileges
        "--memory", f"{limits.memory_mb}m",
        "--memory-swap", f"{limits.memory_mb}m",   # same as memory: no swap
        "--cpus", str(limits.cpus),
        "--pids-limit", str(limits.pids),          # stops fork bombs
        "-e", f"REDBAR_NONCE={nonce}",             # the only variable passed in
        "-v", f"{code_dir}:/work:ro",              # repo snapshot, read-only
        "-v", f"{tests_dir}:/tests:ro",            # the generated test, read-only
        IMAGE,
        "python", "-m", "pytest", "-p", "redbar_reporter", "-p", "no:cacheprovider",
        "-q", "--rootdir=/tests", f"/tests/{TEST_FILE}",
    ]
    # fmt: on


def run_test(code_dir: Path, test_code: str, limits: Limits | None = None) -> RunResult:
    """Run `test_code` once against the snapshot in `code_dir` and classify the result."""
    limits = limits or Limits()
    ensure_docker()
    name = f"redbar-{secrets.token_hex(6)}"
    nonce = secrets.token_hex(16)
    with tempfile.TemporaryDirectory(prefix="redbar-test-") as tests_dir:
        _write_readable(Path(tests_dir), test_code)
        args = docker_run_args(Path(code_dir).resolve(), Path(tests_dir), name, nonce, limits)
        try:
            proc = _docker(args, timeout=limits.timeout_s)
        except subprocess.TimeoutExpired as exc:
            _docker(["rm", "-f", name], timeout=30)  # the CLI died; kill the container too
            return classify(_as_text(exc.stdout), -1, timed_out=True, nonce=nonce)
    return classify(proc.stdout + proc.stderr, proc.returncode, timed_out=False, nonce=nonce)


def _write_readable(tests_dir: Path, test_code: str) -> None:
    # The container user (65534) must be able to read the mounted folder.
    tests_dir.chmod(0o755)
    test_path = tests_dir / TEST_FILE
    test_path.write_text(test_code)
    test_path.chmod(0o644)


def _as_text(data: bytes | str | None) -> str:
    # On timeout, subprocess may hand back partial output as bytes even in text mode.
    if isinstance(data, bytes):
        return data.decode(errors="replace")
    return data or ""


def _docker(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    env = {key: os.environ[key] for key in DOCKER_CLI_ENV if key in os.environ}
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, env=env, check=False)
