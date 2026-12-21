import json

from redbar.outcome import Outcome, classify

NONCE = "abc123"


def result_line(records: list[dict], exit_status: int, nonce: str = NONCE) -> str:
    return f"REDBAR_RESULT {nonce} {json.dumps({'exit': exit_status, 'records': records})}\n"


def call(outcome: str, **extra) -> dict:
    return {"nodeid": "t", "phase": "call", "outcome": outcome, **extra}


def test_passing_test():
    assert classify(result_line([call("passed")], 0), 0, False, NONCE).outcome == Outcome.PASSED


def test_assertion_failure():
    record = call("failed", exc_type="AssertionError", is_assertion=True, frames=["/tests/test_redbar.py"])
    result = classify(result_line([record], 1), 1, False, NONCE)
    assert result.outcome == Outcome.ASSERTION
    assert result.exc_type == "AssertionError"


def test_exception_from_repo_code():
    frames = ["/tests/test_redbar.py", "/work/pricing.py"]
    record = call("failed", exc_type="ZeroDivisionError", is_assertion=False, frames=frames)
    assert classify(result_line([record], 1), 1, False, NONCE).outcome == Outcome.CODE_EXCEPTION


def test_exception_only_in_test_file_is_not_from_code():
    record = call("failed", exc_type="ValueError", is_assertion=False, frames=["/tests/test_redbar.py"])
    assert classify(result_line([record], 1), 1, False, NONCE).outcome == Outcome.TEST_EXCEPTION


def test_import_error_during_test_is_broken_test():
    record = call("failed", exc_type="ModuleNotFoundError", is_import_or_syntax=True, frames=["/work/a.py"])
    assert classify(result_line([record], 1), 1, False, NONCE).outcome == Outcome.BROKEN_TEST


def test_collection_error_is_broken_test():
    record = {"nodeid": "t", "phase": "collect", "outcome": "failed"}
    assert classify(result_line([record], 2), 2, False, NONCE).outcome == Outcome.BROKEN_TEST


def test_fixture_failure_is_setup_error():
    record = {"nodeid": "t", "phase": "setup", "outcome": "failed", "exc_type": "RuntimeError"}
    assert classify(result_line([record], 1), 1, False, NONCE).outcome == Outcome.SETUP_ERROR


def test_two_tests_are_rejected():
    line = result_line([call("passed"), call("passed")], 0)
    assert classify(line, 0, False, NONCE).outcome == Outcome.NOT_ONE_TEST


def test_timeout_wins():
    assert classify("", -1, True, NONCE).outcome == Outcome.TIMEOUT


def test_missing_result_line():
    assert classify("some output", 1, False, NONCE).outcome == Outcome.SANDBOX_ERROR


def test_killed_container():
    result = classify("", 137, False, NONCE)
    assert result.outcome == Outcome.SANDBOX_ERROR
    assert "killed" in result.detail


def test_forged_line_with_wrong_nonce_is_ignored():
    forged = result_line([call("failed", is_assertion=True)], 1, nonce="guess")
    real = result_line([call("passed")], 0)
    assert classify(forged + real, 0, False, NONCE).outcome == Outcome.PASSED


def test_second_line_with_right_nonce_is_rejected():
    line = result_line([call("passed")], 0)
    assert classify(line + line, 0, False, NONCE).outcome == Outcome.SANDBOX_ERROR


def test_exit_code_mismatch_is_rejected():
    assert classify(result_line([call("passed")], 0), 1, False, NONCE).outcome == Outcome.SANDBOX_ERROR
