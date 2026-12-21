"""What every agent is given besides the state: a model, a test runner and the proof checker."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from redbar.checker import Verdict, prove
from redbar.llm import LLM
from redbar.outcome import RunResult
from redbar.sandbox import run_test

ProveFn = Callable[[Path, Path, str], Verdict]
RunFn = Callable[[Path, str], RunResult]


@dataclass(frozen=True)
class Deps:
    llm: LLM
    prove: ProveFn = prove  # full proof check: 3 runs on base, 3 on head
    run: RunFn = run_test  # one run, used to refine a test against base
