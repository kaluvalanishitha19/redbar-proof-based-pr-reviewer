"""Read-only facts about a change, taken from git with plain subprocess calls."""

import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise GitError(result.stderr.strip())
    return result.stdout


def diff(repo: Path, base: str, head: str) -> str:
    return _git(repo, "diff", f"{base}...{head}")


def changed_files(repo: Path, base: str, head: str) -> list[str]:
    return [line for line in _git(repo, "diff", "--name-only", f"{base}...{head}").splitlines() if line]


def commit_messages(repo: Path, base: str, head: str) -> str:
    return _git(repo, "log", "--format=%s%n%b", f"{base}..{head}").strip()
