"""Each agent on its own, with a fake model and a fake proof checker (no Docker)."""

from pathlib import Path

from redbar.agents import hunter, prover, reporter, skeptic
from redbar.agents.deps import Deps
from redbar.agents.reader import changed_functions, module_name, related_code
from redbar.checker import Verdict
from redbar.llm import FakeLLM
from redbar.outcome import Outcome, RunResult
from redbar.state import Proof, ReviewState, Suspect

SUSPECT = Suspect(file="pricing.py", line=2, reason="divides by 10 instead of 100")
TEST = "def test_x():\n    assert 1 == 1\n"


def make_state(**extra) -> ReviewState:
    base = {"repo": Path("/r"), "base": "main", "head": "bug", "base_dir": Path("/b"), "head_dir": Path("/h")}
    return ReviewState(**base, changed_files=["pricing.py"], **extra)


def verdict(proven: bool, reason: str = "test passes on head too") -> Verdict:
    head = RunResult(
        outcome=Outcome.ASSERTION if proven else Outcome.PASSED, output="E assert 80 == 90\nREDBAR_RESULT x {}"
    )
    return Verdict(proven=proven, reason=reason, base_runs=[RunResult(outcome=Outcome.PASSED)], head_runs=[head])


def fake_prove(results: list[Verdict]):
    queue = list(results)
    return lambda base, head, test: queue.pop(0)


def test_module_name():
    assert module_name("pkg/mod.py") == "pkg.mod"
    assert module_name("pkg/__init__.py") == "pkg"


def test_related_code_includes_files_that_import_the_changed_module(tmp_path):
    (tmp_path / "pricing.py").write_text("def discount(): ...\n")
    (tmp_path / "checkout.py").write_text("from pricing import discount\n")
    (tmp_path / "other.py").write_text("import pricing_tools\n")
    assert set(related_code(tmp_path, ["pricing.py", "README.md"])) == {"pricing.py", "checkout.py"}


def test_changed_functions_ignores_comments_and_formatting():
    base = """
def a():
    return 1

def b():
    return 2

class C:
    def m(self):
        return 3
"""
    head = """
def a():
    # a comment
    return (1)

def b():
    return 20

class C:
    def m(self):
        return 4

def new():
    pass
"""
    assert changed_functions(base, head) == ["C.m", "b", "new"]


def test_changed_functions_survives_a_syntax_error():
    assert changed_functions("def a(:\n", "def a():\n    pass\n") == ["a"]


def test_hunter_keeps_valid_suspects_and_drops_the_rest():
    reply = """{"suspects": [
        {"file": "pricing.py", "line": 2, "reason": "a"},
        {"file": "secrets.py", "line": 1, "reason": "not in the diff"},
        {"file": "pricing.py", "line": 0, "reason": "bad line"}
    ]}"""
    update = hunter.run(Deps(llm=FakeLLM({"hunter": [reply]})), make_state())
    assert [s.reason for s in update["suspects"]] == ["a"]
    assert len(update["errors"]) == 2


def test_hunter_caps_suspects_at_five():
    items = ",".join(f'{{"file": "pricing.py", "line": {i}, "reason": "r"}}' for i in range(1, 9))
    update = hunter.run(Deps(llm=FakeLLM({"hunter": [f'{{"suspects": [{items}]}}']})), make_state())
    assert len(update["suspects"]) == 5


def test_hunter_survives_a_non_json_reply():
    update = hunter.run(Deps(llm=FakeLLM({"hunter": ["I think it's fine"]})), make_state())
    assert update["suspects"] == []
    assert "not JSON" in update["errors"][0]


def fake_run(outcomes: list[Outcome]):
    queue = list(outcomes)
    return lambda code_dir, test: RunResult(outcome=queue.pop(0), detail="d", output="base output")


def test_prover_refines_against_base_until_the_test_passes_there():
    llm = FakeLLM({"prover": [TEST, TEST]})
    deps = Deps(llm=llm, run=fake_run([Outcome.BROKEN_TEST, Outcome.PASSED]), prove=fake_prove([verdict(True)]))
    proof = prover.prove_suspect(deps, make_state(), SUSPECT)
    assert proof.verdict.proven
    assert proof.attempts == 2
    assert "did NOT pass on the old code (broken_test" in llm.calls[1][2]  # feedback reached the retry


def test_prover_checks_head_once_the_test_passes_on_base():
    # Passes on base first time; the checker says head passes too. No retry: that suspect was wrong.
    deps = Deps(llm=FakeLLM({"prover": [TEST]}), run=fake_run([Outcome.PASSED]), prove=fake_prove([verdict(False)]))
    proof = prover.prove_suspect(deps, make_state(), SUSPECT)
    assert not proof.verdict.proven
    assert proof.attempts == 1


def test_prover_stops_after_two_retries():
    llm = FakeLLM({"prover": [TEST] * 3})
    deps = Deps(llm=llm, run=fake_run([Outcome.ASSERTION] * 3), prove=fake_prove([verdict(False)]))
    proof = prover.prove_suspect(deps, make_state(), SUSPECT)
    assert not proof.verdict.proven
    assert proof.attempts == 3
    assert len(llm.calls) == 3


def proven_proof() -> Proof:
    return Proof(suspect=SUSPECT, test_code=TEST, verdict=verdict(True, "fails on head"), attempts=1)


def test_skeptic_rejects_an_intentional_change():
    llm = FakeLLM({"skeptic": ['{"intentional": true, "reason": "commit says so"}']})
    update = skeptic.run(Deps(llm=llm), make_state(proofs=[proven_proof()]))
    assert update["proofs"][0].skeptic_accepted is False
    assert not update["proofs"][0].is_reported


def test_skeptic_keeps_the_proof_when_its_reply_is_unreadable():
    update = skeptic.run(Deps(llm=FakeLLM({"skeptic": ["hmm"]})), make_state(proofs=[proven_proof()]))
    assert update["proofs"][0].is_reported
    assert "unreadable" in update["errors"][0]


def test_reporter_says_no_proven_bugs():
    update = reporter.run(make_state(suspects=[SUSPECT]))
    assert update["report"].startswith("No proven bugs")


def test_reporter_quotes_the_test_and_output_exactly():
    update = reporter.run(make_state(proofs=[proven_proof()]))
    report = update["report"]
    assert TEST.strip() in report
    assert "E assert 80 == 90" in report
    assert "REDBAR_RESULT" not in report
    assert SUSPECT.reason in report
