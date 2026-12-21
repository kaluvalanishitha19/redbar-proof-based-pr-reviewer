"""Hunter: lists up to 5 suspected bugs, each with a file, line and reason."""

from typing import Any

from pydantic import ValidationError

from redbar.agents.deps import Deps
from redbar.prompts import DATA_RULE, extract_json, untrusted
from redbar.state import ReviewState, Suspect

MAX_SUSPECTS = 5

SYSTEM = f"""You are the Hunter in a code review team.
Find behavior that this change breaks: inputs that worked before the change and now give a
wrong result or crash. Ignore style, naming and brand-new features.
Reply with JSON only, in this shape, with at most {MAX_SUSPECTS} items, most likely first:
{{"suspects": [{{"file": "path/in/repo.py", "line": 12, "reason": "what breaks and for which input"}}]}}
Reply {{"suspects": []}} if you find nothing.
{DATA_RULE}"""


def run(deps: Deps, state: ReviewState) -> dict[str, Any]:
    parts = [
        untrusted("summary", state.summary),
        untrusted("changed functions", ", ".join(state.changed_functions) or "none found"),
        untrusted("diff", state.diff),
    ]
    parts += [untrusted(path, code) for path, code in state.related_code.items()]
    reply = deps.llm.complete("hunter", SYSTEM, "\n\n".join(parts)).text

    try:
        raw = extract_json(reply)
        items = raw.get("suspects", []) if isinstance(raw, dict) else []
    except ValueError:
        return {"suspects": [], "errors": [*state.errors, "hunter: reply was not JSON"]}

    suspects, errors = [], list(state.errors)
    for item in items:
        try:
            suspect = Suspect.model_validate(item)
        except ValidationError:
            errors.append(f"hunter: dropped malformed suspect {item!r:.200}")
            continue
        if suspect.file not in state.changed_files:
            errors.append(f"hunter: dropped suspect in unchanged file {suspect.file!r}")
            continue
        suspects.append(suspect)
    return {"suspects": suspects[:MAX_SUSPECTS], "errors": errors}
