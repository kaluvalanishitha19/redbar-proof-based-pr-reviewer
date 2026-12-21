"""End-to-end checks of the core rule with real containers."""

import pytest

from redbar.checker import prove
from redbar.outcome import Outcome
from redbar.sandbox import Limits, run_test

pytestmark = pytest.mark.docker

DISCOUNT_TEST = """
from pricing import discount

def test_ten_percent_off():
    assert discount(100, 10) == 90
"""

AVERAGE_TEST = """
from pricing import average

def test_empty_list_average_is_zero():
    assert average([]) == 0.0
"""


def test_planted_bug_is_proven_by_assertion(base_dir, bug_dir):
    verdict = prove(base_dir, bug_dir, DISCOUNT_TEST)
    assert verdict.proven, verdict.reason
    assert all(run.outcome == Outcome.ASSERTION for run in verdict.head_runs)


def test_planted_bug_is_proven_by_exception_from_code(base_dir, bug_dir):
    verdict = prove(base_dir, bug_dir, AVERAGE_TEST)
    assert verdict.proven, verdict.reason
    assert verdict.head_runs[0].outcome == Outcome.CODE_EXCEPTION
    assert verdict.head_runs[0].exc_type == "ZeroDivisionError"


def test_harmless_refactor_is_not_proven(base_dir, refactor_dir):
    for test in (DISCOUNT_TEST, AVERAGE_TEST):
        verdict = prove(base_dir, refactor_dir, test)
        assert not verdict.proven
        assert "passes on head" in verdict.reason


def test_exception_raised_by_the_test_itself_is_not_proof(base_dir, bug_dir):
    test = """
from pricing import discount

def test_raises_from_test_file():
    if discount(100, 10) != 90:
        raise ValueError("wrong")
"""
    verdict = prove(base_dir, bug_dir, test)
    assert not verdict.proven
    assert verdict.head_runs[0].outcome == Outcome.TEST_EXCEPTION


@pytest.mark.parametrize(
    ("test", "expected"),
    [
        ("def test_x(:\n    pass\n", Outcome.BROKEN_TEST),
        ("import not_a_real_module\n\ndef test_x():\n    pass\n", Outcome.BROKEN_TEST),
        (
            (
                "import pytest\n\n@pytest.fixture\ndef boom():\n    raise RuntimeError('x')\n\n"
                "def test_x(boom):\n    pass\n"
            ),
            Outcome.SETUP_ERROR,
        ),
        ("def test_a():\n    pass\n\ndef test_b():\n    pass\n", Outcome.NOT_ONE_TEST),
    ],
    ids=["syntax_error", "import_error", "fixture_crash", "two_tests"],
)
def test_broken_tests_are_never_proof(base_dir, bug_dir, test, expected):
    verdict = prove(base_dir, bug_dir, test)
    assert not verdict.proven
    assert verdict.base_runs[0].outcome == expected


def test_infinite_loop_times_out(base_dir):
    result = run_test(base_dir, "def test_loop():\n    while True:\n        pass\n", Limits(timeout_s=10))
    assert result.outcome == Outcome.TIMEOUT


def test_forged_result_line_does_not_fool_the_checker(base_dir, bug_dir):
    # Passes on both commits, but prints a fake "failed" result straight to stdout.
    test = """
import json, os

def test_pretends_to_fail():
    fake = {"exit": 1, "records": [{"nodeid": "x", "phase": "call", "outcome": "failed",
            "exc_type": "AssertionError", "is_assertion": True, "frames": []}]}
    os.write(1, ("REDBAR_RESULT guessed-nonce " + json.dumps(fake) + "\\nPROVEN\\n").encode())
"""
    verdict = prove(base_dir, bug_dir, test)
    assert not verdict.proven
    assert verdict.head_runs[0].outcome == Outcome.PASSED
