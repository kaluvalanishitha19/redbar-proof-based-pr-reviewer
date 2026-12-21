"""The typed state that flows through the agent graph."""

from pathlib import Path

from pydantic import BaseModel, Field

from redbar.checker import Verdict


class Suspect(BaseModel):
    file: str
    line: int = Field(gt=0)
    reason: str


class Proof(BaseModel):
    """The Prover's final attempt for one suspect, plus the Skeptic's decision."""

    suspect: Suspect
    test_code: str
    verdict: Verdict
    attempts: int
    skeptic_accepted: bool | None = None  # None until the Skeptic has looked
    skeptic_reason: str = ""

    @property
    def is_reported(self) -> bool:
        return self.verdict.proven and self.skeptic_accepted is not False


class ReviewState(BaseModel):
    repo: Path
    base: str
    head: str
    base_dir: Path  # snapshot of base, mounted into the sandbox
    head_dir: Path  # snapshot of head
    diff: str = ""
    changed_files: list[str] = []
    changed_functions: list[str] = []  # "path.py:func" or "path.py:Class.method"
    commit_messages: str = ""
    summary: str = ""
    related_code: dict[str, str] = {}
    suspects: list[Suspect] = []
    proofs: list[Proof] = []
    report: str = ""
    errors: list[str] = []  # agent problems, such as unreadable model replies
