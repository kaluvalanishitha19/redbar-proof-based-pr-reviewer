import subprocess
from pathlib import Path

import pytest

from redbar.git_snapshot import SnapshotError, snapshot


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def test_snapshot_exports_the_requested_commit(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@t")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "a.py").write_text("x = 1\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "one")
    (tmp_path / "a.py").write_text("x = 2\n")
    git(tmp_path, "commit", "-qam", "two")

    with snapshot(tmp_path, "HEAD~1") as folder:
        assert (folder / "a.py").read_text() == "x = 1\n"
        assert oct(folder.stat().st_mode)[-3:] == "755"
    assert not folder.exists()


def test_unknown_ref_raises(tmp_path):
    git(tmp_path, "init", "-q")
    with pytest.raises(SnapshotError), snapshot(tmp_path, "nope"):
        pass
