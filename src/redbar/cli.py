"""Command line entry point: redbar review --repo PATH --base REF --head REF"""

import argparse
import json
import sys
from pathlib import Path

from redbar.agents.deps import Deps
from redbar.config import load_dotenv
from redbar.git_snapshot import snapshot
from redbar.graph import run_review
from redbar.llm import LLM, FakeLLM, GroqLLM
from redbar.state import ReviewState

EXIT_NO_BUGS, EXIT_BUGS_FOUND, EXIT_ERROR = 0, 1, 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="redbar")
    commands = parser.add_subparsers(dest="command", required=True)
    review = commands.add_parser("review", help="review the change from BASE to HEAD")
    review.add_argument("--repo", type=Path, required=True)
    review.add_argument("--base", required=True)
    review.add_argument("--head", required=True)
    review.add_argument("--fake-llm", type=Path, help="JSON file of scripted replies (no API key needed)")
    args = parser.parse_args(argv)

    load_dotenv()
    try:
        state = review_change(args.repo, args.base, args.head, _make_llm(args.fake_llm))
    except Exception as exc:  # report any failure as one line, never a half-finished review
        print(f"redbar: error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    print(state.report)
    for error in state.errors:
        print(f"note: {error}", file=sys.stderr)
    return EXIT_BUGS_FOUND if any(p.is_reported for p in state.proofs) else EXIT_NO_BUGS


def review_change(repo: Path, base: str, head: str, llm: LLM) -> ReviewState:
    with snapshot(repo, base) as base_dir, snapshot(repo, head) as head_dir:
        initial = ReviewState(repo=repo, base=base, head=head, base_dir=base_dir, head_dir=head_dir)
        return run_review(Deps(llm=llm), initial)


def _make_llm(fake_script: Path | None) -> LLM:
    if fake_script is None:
        return GroqLLM()
    return FakeLLM(json.loads(fake_script.read_text()))


if __name__ == "__main__":
    sys.exit(main())
