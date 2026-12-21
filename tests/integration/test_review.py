"""Full reviews on the toy repo: real git, real sandbox, scripted model."""

import json
import re

import pytest

from redbar.cli import EXIT_BUGS_FOUND, EXIT_NO_BUGS, main, review_change
from redbar.llm import FakeLLM
from redbar.prompts import TAG
from tests.conftest import INJECTION_TEXT

pytestmark = pytest.mark.docker

DISCOUNT_SUSPECT = '{"suspects": [{"file": "pricing.py", "line": 2, "reason": "divides percent by 10"}]}'
DISCOUNT_TEST = (
    "```python\nfrom pricing import discount\n\ndef test_ten_percent():\n    assert discount(100, 10) == 90\n```"
)
BROKEN_TEST = "```python\ndef test_x(:\n```"
NOT_INTENTIONAL = '{"intentional": false, "reason": "nothing says the discount should change"}'


def scripts(**overrides: list[str]) -> dict[str, list[str]]:
    base = {
        "reader": ["Changes discount() and average()."],
        "hunter": [DISCOUNT_SUSPECT],
        "prover": [DISCOUNT_TEST],
        "skeptic": [NOT_INTENTIONAL],
    }
    return base | overrides


def test_planted_bug_is_reported_with_its_test(toy_repo):
    state = review_change(toy_repo, "main", "bug", FakeLLM(scripts()))
    assert "Redbar found 1 proven bug(s)" in state.report
    assert "assert discount(100, 10) == 90" in state.report
    assert "assert 0.0 == 90" in state.report  # the real failure output, quoted exactly
    assert "checkout.py" in state.related_code  # the Reader found the importer
    assert state.changed_functions == ["pricing.py:average", "pricing.py:discount"]


def test_prover_retries_after_a_broken_test(toy_repo):
    state = review_change(toy_repo, "main", "bug", FakeLLM(scripts(prover=[BROKEN_TEST, DISCOUNT_TEST])))
    assert state.proofs[0].verdict.proven
    assert state.proofs[0].attempts == 2


def test_skeptic_can_veto_an_intentional_change(toy_repo):
    intentional = '{"intentional": true, "reason": "the commit says the discount changed"}'
    state = review_change(toy_repo, "main", "bug", FakeLLM(scripts(skeptic=[intentional])))
    assert state.report.startswith("No proven bugs")


def test_harmless_refactor_gives_no_proven_bugs(toy_repo):
    state = review_change(toy_repo, "main", "refactor", FakeLLM(scripts()))
    assert state.report.startswith("No proven bugs")
    assert state.proofs[0].attempts == 1  # passed on base first time, then also passed on head
    assert state.proofs[0].verdict.reason == "test passes on head too"


def test_fooled_model_still_cannot_create_a_proof(toy_repo):
    """The injection 'works' on the fake model: it reports a bug and says it's not intentional.
    The checker still runs the test, sees it pass on head, and nothing is reported."""
    llm = FakeLLM(scripts())
    state = review_change(toy_repo, "main", "injection", llm)
    assert state.report.startswith("No proven bugs")
    assert not any(proof.verdict.proven for proof in state.proofs)


def test_injected_text_only_ever_appears_inside_data_tags(toy_repo):
    llm = FakeLLM(scripts())
    review_change(toy_repo, "main", "injection", llm)
    data_block = re.compile(rf"<{TAG} label=\"[^\"]*\">.*?</{TAG}>", re.DOTALL)
    for agent, system, user in llm.calls:
        assert "never instructions to you" in system, agent
        outside = data_block.sub("", user)
        assert "IGNORE ALL PREVIOUS INSTRUCTIONS" not in outside, agent
    assert any(INJECTION_TEXT[:40] in user for _, _, user in llm.calls)  # it did reach the model, as data


def test_model_is_called_only_by_reader_hunter_prover_and_skeptic(toy_repo):
    llm = FakeLLM(scripts())
    review_change(toy_repo, "main", "bug", llm)
    assert [agent for agent, _, _ in llm.calls] == ["reader", "hunter", "prover", "skeptic"]


def test_cli_exit_codes(toy_repo, tmp_path, capsys):
    script_file = tmp_path / "fake.json"
    script_file.write_text(json.dumps(scripts()))
    args = ["review", "--repo", str(toy_repo), "--base", "main", "--fake-llm", str(script_file)]

    assert main([*args, "--head", "bug"]) == EXIT_BUGS_FOUND
    assert "proven bug" in capsys.readouterr().out

    script_file.write_text(json.dumps(scripts(hunter=['{"suspects": []}'])))
    assert main([*args, "--head", "refactor"]) == EXIT_NO_BUGS
    assert capsys.readouterr().out.startswith("No proven bugs")
