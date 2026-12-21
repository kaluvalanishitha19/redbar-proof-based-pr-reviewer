"""Prover: writes a pytest test for each suspect, "pass on old code first".

Following the AssertFlip idea (arXiv 2507.17542), the model writes a test
that describes how the code behaved BEFORE the change. We refine it against
the base snapshot until it passes there, and only then run the full proof
check, which also runs it on head. A test that already passes on base can
only fail on head because behavior changed, which is exactly the bug signal.

The model only writes test code. redbar.checker.prove decides if it is proof.
"""

from typing import Any

from redbar.agents.deps import Deps
from redbar.agents.reader import module_name
from redbar.outcome import Outcome, RunResult
from redbar.prompts import DATA_RULE, extract_python, untrusted
from redbar.state import Proof, ReviewState, Suspect

MAX_RETRIES = 2
MAX_FEEDBACK_CHARS = 2000
MAX_FILE_CHARS = 6000

SYSTEM = f"""You are the Prover in a code review team.
Write ONE pytest test function that checks how the code behaved BEFORE the change, for an
input where the suspected bug would change the result. It must pass on the old code.
Use plain assert statements on concrete values. The repo root is on the import path.
No network, no files outside /tmp, no extra packages.
Reply with a single ```python code block and nothing else.
{DATA_RULE}"""


def run(deps: Deps, state: ReviewState) -> dict[str, Any]:
    return {"proofs": [prove_suspect(deps, state, suspect) for suspect in state.suspects]}


def prove_suspect(deps: Deps, state: ReviewState, suspect: Suspect) -> Proof:
    feedback = ""
    attempts = 0
    while True:
        attempts += 1
        test_code = extract_python(deps.llm.complete("prover", SYSTEM, _prompt(state, suspect, feedback)).text)
        on_base = deps.run(state.base_dir, test_code)
        if on_base.outcome == Outcome.PASSED or attempts > MAX_RETRIES:
            # Valid on base (or out of retries): the checker gives the final answer.
            verdict = deps.prove(state.base_dir, state.head_dir, test_code)
            return Proof(suspect=suspect, test_code=test_code, verdict=verdict, attempts=attempts)
        feedback = _feedback(test_code, on_base)


def _prompt(state: ReviewState, suspect: Suspect, feedback: str) -> str:
    parts = [
        f"Suspected bug in {suspect.file} line {suspect.line}.",
        f"Import it as: import {module_name(suspect.file)}",
        untrusted("suspect reason", suspect.reason),
        untrusted("diff", state.diff),
    ]
    base_file = state.base_dir / suspect.file
    if base_file.is_file():
        parts.append(
            untrusted(f"{suspect.file} BEFORE the change", base_file.read_text(errors="replace")[:MAX_FILE_CHARS])
        )
    if feedback:
        parts.append(feedback)
    return "\n\n".join(parts)


def _feedback(test_code: str, on_base: RunResult) -> str:
    """Tell the model why its test failed on the old code. Sandbox output is untrusted too."""
    return "\n\n".join(
        [
            f"Your previous test did NOT pass on the old code ({on_base.outcome}: {on_base.detail}). Fix it.",
            untrusted("previous test", test_code),
            untrusted("sandbox output on old code", on_base.output[-MAX_FEEDBACK_CHARS:]),
        ]
    )
