"""Loads settings from a .env file without adding a dependency."""

import os
from pathlib import Path


def load_dotenv(path: Path = Path(".env")) -> None:
    """Set KEY=VALUE lines from `path` as environment variables, unless already set."""
    if not path.is_file():
        return
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
