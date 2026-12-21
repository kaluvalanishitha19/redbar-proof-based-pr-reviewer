"""The core rule: decides whether a generated test proves a bug.

A bug is proven only if the test passes on base and fails on head, the same
way, on every run. The head failure must be an assertion, or an exception
raised from the repo's own code. Plain Python decides this, never the LLM.
"""

from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from redbar.outcome import PROOF_OUTCOMES, Outcome, RunResult
from redbar.sandbox import run_test

RUNS = 3

Runner = Callable[[Path, str], RunResult]


class Verdict(BaseModel):
    proven: bool
    reason: str
    base_runs: list[RunResult]
    head_runs: list[RunResult]


def prove(base_dir: Path, head_dir: Path, test_code: str, runs: int = RUNS, runner: Runner = run_test) -> Verdict:
    base_runs: list[RunResult] = []
    for _ in range(runs):
        base_runs.append(runner(base_dir, test_code))
        if base_runs[-1].outcome != Outcome.PASSED:
            return _not_proven(f"test does not pass on base ({_describe(base_runs[-1])})", base_runs, [])

    head_runs = [runner(head_dir, test_code) for _ in range(runs)]
    results = {(run.outcome, run.exc_type) for run in head_runs}
    if len(results) > 1:
        return _not_proven(f"head results differ between runs: {sorted(map(str, results))}", base_runs, head_runs)

    head = head_runs[0]
    if head.outcome == Outcome.PASSED:
        return _not_proven("test passes on head too", base_runs, head_runs)
    if head.outcome not in PROOF_OUTCOMES:
        return _not_proven(f"head failure is not proof ({_describe(head)})", base_runs, head_runs)
    return Verdict(
        proven=True,
        reason=f"passes on base, fails on head with {_describe(head)} on all {runs} runs",
        base_runs=base_runs,
        head_runs=head_runs,
    )


def _not_proven(reason: str, base_runs: list[RunResult], head_runs: list[RunResult]) -> Verdict:
    return Verdict(proven=False, reason=reason, base_runs=base_runs, head_runs=head_runs)


def _describe(run: RunResult) -> str:
    return f"{run.outcome}: {run.detail}" if run.detail else str(run.outcome)
