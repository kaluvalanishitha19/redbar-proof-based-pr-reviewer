from collections.abc import Iterator
from pathlib import Path

from redbar.checker import prove
from redbar.outcome import Outcome, RunResult

BASE = Path("/base")
HEAD = Path("/head")


def fake_runner(base: list[Outcome], head: list[Outcome]):
    """A runner that returns scripted outcomes instead of starting containers."""
    queues: dict[Path, Iterator[Outcome]] = {BASE: iter(base), HEAD: iter(head)}

    def run(code_dir: Path, test_code: str) -> RunResult:
        return RunResult(outcome=next(queues[code_dir]), exc_type="AssertionError")

    return run


PASS, ASSERT = Outcome.PASSED, Outcome.ASSERTION


def test_proven_when_base_passes_and_head_fails_every_time():
    verdict = prove(BASE, HEAD, "test", runner=fake_runner([PASS] * 3, [ASSERT] * 3))
    assert verdict.proven
    assert len(verdict.base_runs) == len(verdict.head_runs) == 3


def test_exception_from_code_counts_as_proof():
    verdict = prove(BASE, HEAD, "test", runner=fake_runner([PASS] * 3, [Outcome.CODE_EXCEPTION] * 3))
    assert verdict.proven


def test_not_proven_when_head_also_passes():
    verdict = prove(BASE, HEAD, "test", runner=fake_runner([PASS] * 3, [PASS] * 3))
    assert not verdict.proven
    assert "passes on head" in verdict.reason


def test_not_proven_when_base_fails_and_head_is_never_run():
    verdict = prove(BASE, HEAD, "test", runner=fake_runner([PASS, ASSERT], []))
    assert not verdict.proven
    assert verdict.head_runs == []


def test_flaky_head_is_not_proof():
    verdict = prove(BASE, HEAD, "test", runner=fake_runner([PASS] * 3, [ASSERT, PASS, ASSERT]))
    assert not verdict.proven
    assert "differ" in verdict.reason


def test_flaky_base_is_not_proof():
    verdict = prove(BASE, HEAD, "test", runner=fake_runner([PASS, PASS, ASSERT], [ASSERT] * 3))
    assert not verdict.proven


def test_non_proof_failures_are_rejected():
    for outcome in [
        Outcome.BROKEN_TEST,
        Outcome.SETUP_ERROR,
        Outcome.TIMEOUT,
        Outcome.TEST_EXCEPTION,
        Outcome.SANDBOX_ERROR,
        Outcome.SKIPPED,
    ]:
        verdict = prove(BASE, HEAD, "test", runner=fake_runner([PASS] * 3, [outcome] * 3))
        assert not verdict.proven, outcome
