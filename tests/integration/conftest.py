"""Fixtures for tests that start real containers."""

import pytest

from redbar.sandbox import ensure_image


@pytest.fixture(scope="session", autouse=True)
def sandbox_image() -> None:
    ensure_image()
