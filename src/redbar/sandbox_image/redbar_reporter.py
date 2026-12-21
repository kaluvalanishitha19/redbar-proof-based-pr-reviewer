"""Pytest plugin that runs INSIDE the sandbox and prints one result line.

The host never trusts pytest's human-readable output. Instead this plugin
records facts about each test (phase, outcome, exception type, traceback
files) and prints them as one JSON line tagged with a per-run nonce.
The host decides what the facts mean (see redbar/outcome.py).
"""

import json
import os

import pytest

# Copy the real stdout now, before pytest starts capturing output,
# so the result line always reaches the host.
_out = os.fdopen(os.dup(1), "w")
_records: list[dict] = []


def _describe(nodeid: str, phase: str, outcome: str, excinfo) -> dict:
    record: dict[str, object] = {"nodeid": nodeid, "phase": phase, "outcome": outcome}
    if excinfo is not None:
        exc = excinfo.value
        record["exc_type"] = type(exc).__name__
        # pytest.fail() and pytest.raises(...) "DID NOT RAISE" count as assertions.
        record["is_assertion"] = isinstance(exc, (AssertionError, pytest.fail.Exception))
        record["is_import_or_syntax"] = isinstance(exc, (ImportError, SyntaxError))
        record["frames"] = [str(entry.path) for entry in excinfo.traceback]
    return record


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    result = yield
    report = result.get_result()
    # Always record the test body; record setup/teardown only when they break.
    if report.when == "call" or report.failed:
        _records.append(_describe(item.nodeid, report.when, report.outcome, call.excinfo))


def pytest_collectreport(report):
    if report.failed:
        _records.append({"nodeid": report.nodeid, "phase": "collect", "outcome": "failed"})


def pytest_sessionfinish(session, exitstatus):
    nonce = os.environ.get("REDBAR_NONCE", "")
    payload = json.dumps({"exit": int(exitstatus), "records": _records})
    # Start on a fresh line: pytest's progress dots may not end with a newline.
    _out.write(f"\nREDBAR_RESULT {nonce} {payload}\n")
    _out.flush()
