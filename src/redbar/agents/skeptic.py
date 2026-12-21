"""Skeptic: rejects proofs where the behavior change looks intentional.

The Skeptic can only remove proofs, never add one. If its reply can't be
read, the proof is kept and the problem is recorded, because a human
approves every comment anyway.
"""

from typing import Any

from redbar.agents.deps import Deps
from redbar.prompts import DATA_RULE, extract_json, untrusted
from redbar.state import Proof, ReviewState

SYSTEM = f"""You are the Skeptic in a code review team.
A test proves that this change altered behavior. Decide if the author most likely MEANT to
change that behavior (for example the commit message or a docstring says so, or a test in
the diff expects the new result). If unsure, answer false.
Reply with JSON only: {{"intentional": true or false, "reason": "one sentence"}}
{DATA_RULE}"""


def run(deps: Deps, state: ReviewState) -> dict[str, Any]:
    errors = list(state.errors)
    proofs = [_judge(deps, state, proof, errors) if proof.verdict.proven else proof for proof in state.proofs]
    return {"proofs": proofs, "errors": errors}


def _judge(deps: Deps, state: ReviewState, proof: Proof, errors: list[str]) -> Proof:
    prompt = "\n\n".join(
        [
            untrusted("commit messages", state.commit_messages),
            untrusted("diff", state.diff),
            untrusted("suspect reason", proof.suspect.reason),
            untrusted("proving test", proof.test_code),
        ]
    )
    try:
        answer = extract_json(deps.llm.complete("skeptic", SYSTEM, prompt).text)
        if not isinstance(answer, dict) or not isinstance(answer.get("intentional"), bool):
            raise ValueError("missing 'intentional'")
    except ValueError as exc:
        errors.append(f"skeptic: unreadable reply ({exc}); proof kept for human review")
        return proof
    return proof.model_copy(
        update={"skeptic_accepted": not answer["intentional"], "skeptic_reason": str(answer.get("reason", ""))}
    )
