"""Turns the raw output of one sandboxed test run into a single Outcome.

This is plain Python on the host. The LLM never decides what a run means.
"""

import json
from enum import StrEnum

from pydantic import BaseModel

REPO_MOUNT = "/work"  # where the repo snapshot is mounted inside the sandbox
OOM_EXIT_CODE = 137  # the container was killed, usually by the memory limit


class Outcome(StrEnum):
    PASSED = "passed"
    ASSERTION = "assertion"  # an assert (or pytest.fail / pytest.raises) failed
    CODE_EXCEPTION = "code_exception"  # an exception raised inside the repo's own code
    TEST_EXCEPTION = "test_exception"  # an exception raised only by the test or a library
    BROKEN_TEST = "broken_test"  # syntax, import or collection error
    SETUP_ERROR = "setup_error"  # a fixture failed in setup or teardown
    SKIPPED = "skipped"
    NOT_ONE_TEST = "not_one_test"  # the test file must contain exactly one test
    TIMEOUT = "timeout"
    SANDBOX_ERROR = "sandbox_error"  # killed, crashed, or the result line is missing


# The only outcomes that can count as proof of a bug on the head commit.
PROOF_OUTCOMES = frozenset({Outcome.ASSERTION, Outcome.CODE_EXCEPTION})


class RunResult(BaseModel):
    outcome: Outcome
    detail: str = ""
    exc_type: str | None = None
    output: str = ""  # stdout + stderr, trimmed, kept for the report


def classify(stdout: str, exit_code: int, timed_out: bool, nonce: str) -> RunResult:
    """Decide the outcome of one run from the container's stdout and exit code."""
    output = stdout[-4000:]
    if timed_out:
        return RunResult(outcome=Outcome.TIMEOUT, detail="hit the time limit", output=output)

    prefix = f"REDBAR_RESULT {nonce} "
    lines = [line for line in stdout.splitlines() if line.startswith(prefix)]
    if len(lines) != 1:
        detail = f"expected 1 result line, found {len(lines)} (exit code {exit_code})"
        if exit_code == OOM_EXIT_CODE:
            detail = "container was killed (memory limit?)"
        return RunResult(outcome=Outcome.SANDBOX_ERROR, detail=detail, output=output)

    data = json.loads(lines[0].removeprefix(prefix))
    if data["exit"] != exit_code:
        return RunResult(outcome=Outcome.SANDBOX_ERROR, detail="exit code mismatch", output=output)
    result = _classify_records(data["records"], data["exit"])
    return result.model_copy(update={"output": output})


def _classify_records(records: list[dict], exit_status: int) -> RunResult:
    if any(r["phase"] == "collect" for r in records):
        return RunResult(outcome=Outcome.BROKEN_TEST, detail="test file failed to collect")

    for r in records:
        if r["phase"] in ("setup", "teardown"):
            outcome = Outcome.BROKEN_TEST if r.get("is_import_or_syntax") else Outcome.SETUP_ERROR
            return RunResult(outcome=outcome, detail=f"{r['phase']} failed", exc_type=r.get("exc_type"))

    calls = [r for r in records if r["phase"] == "call"]
    if len(calls) != 1:
        return RunResult(outcome=Outcome.NOT_ONE_TEST, detail=f"found {len(calls)} tests")

    call = calls[0]
    if call["outcome"] == "passed":
        if exit_status != 0:
            return RunResult(outcome=Outcome.SANDBOX_ERROR, detail="test passed but pytest failed")
        return RunResult(outcome=Outcome.PASSED)
    if call["outcome"] == "skipped":
        return RunResult(outcome=Outcome.SKIPPED)
    return _classify_failure(call)


def _classify_failure(call: dict) -> RunResult:
    exc_type = call.get("exc_type")
    if call.get("is_import_or_syntax"):
        outcome = Outcome.BROKEN_TEST
    elif call.get("is_assertion"):
        outcome = Outcome.ASSERTION
    elif any(frame.startswith(REPO_MOUNT + "/") for frame in call.get("frames", [])):
        outcome = Outcome.CODE_EXCEPTION
    else:
        outcome = Outcome.TEST_EXCEPTION
    return RunResult(outcome=outcome, detail=f"{exc_type} raised", exc_type=exc_type)
