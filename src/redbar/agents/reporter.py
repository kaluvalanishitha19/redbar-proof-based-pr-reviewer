"""Reporter: fills in the pull request comment from a template. No model.

Every part of the comment is a fact Redbar already has: where the bug is,
why the Hunter suspected it, the test, and the real output. A template is
free, instant, and can't make anything up.
"""

from typing import Any

from redbar.state import Proof, ReviewState

NO_BUGS = "No proven bugs"
MAX_OUTPUT_CHARS = 1500


def run(state: ReviewState) -> dict[str, Any]:
    reported = [proof for proof in state.proofs if proof.is_reported]
    if not reported:
        return {"report": f"{NO_BUGS}. Checked {len(state.suspects)} suspected bug(s)."}
    header = f"Redbar found {len(reported)} proven bug(s). Each test passes before this change and fails after it."
    sections = [section(i, proof) for i, proof in enumerate(reported, start=1)]
    return {"report": "\n\n".join([header, *sections])}


def section(number: int, proof: Proof) -> str:
    return "\n\n".join(
        [
            f"### {number}. `{proof.suspect.file}` line {proof.suspect.line}",
            f"**Why it was suspected:** {proof.suspect.reason}",
            f"**Test**\n```python\n{proof.test_code.rstrip()}\n```",
            f"**Output after the change** ({proof.verdict.reason})\n```\n{failure_output(proof)}\n```",
        ]
    )


def failure_output(proof: Proof) -> str:
    """The head run's pytest output, without Redbar's internal result line."""
    output = proof.verdict.head_runs[-1].output
    lines = [line for line in output.splitlines() if not line.startswith("REDBAR_RESULT ")]
    return "\n".join(lines).strip()[-MAX_OUTPUT_CHARS:]
