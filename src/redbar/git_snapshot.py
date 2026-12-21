"""Exports one commit of a git repo into a temporary folder.

We copy files out with `git archive` instead of checking out in place, so the
user's working copy is never touched and the sandbox only sees committed files.
"""

import subprocess
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path


class SnapshotError(RuntimeError):
    pass


@contextmanager
def snapshot(repo: Path, ref: str) -> Iterator[Path]:
    """Yield a folder holding the files of `ref`; delete it afterwards."""
    archive = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", ref],
        capture_output=True,
        check=False,  # we read the return code ourselves
    )
    if archive.returncode != 0:
        raise SnapshotError(archive.stderr.decode(errors="replace").strip())

    with tempfile.TemporaryDirectory(prefix="redbar-snap-") as folder:
        dest = Path(folder)
        with tarfile.open(fileobj=BytesIO(archive.stdout)) as tar:
            # The "data" filter blocks absolute paths and links that escape the folder.
            tar.extractall(dest, filter="data")
        _make_readable(dest)
        yield dest


def _make_readable(root: Path) -> None:
    # The sandbox runs as user 65534, so files must be world-readable.
    for path in [root, *root.rglob("*")]:
        if path.is_symlink():
            continue
        path.chmod(0o755 if path.is_dir() else 0o644)
