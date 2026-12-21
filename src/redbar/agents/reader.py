"""Reader: collects the facts about a change. Almost all plain Python.

Git gives the diff and changed files, `ast` finds which functions changed,
and a regex finds files that import the changed modules. The model writes
only a one-line summary.
"""

import ast
import re
from pathlib import Path
from typing import Any

from redbar import git_info
from redbar.agents.deps import Deps
from redbar.prompts import DATA_RULE, untrusted
from redbar.state import ReviewState

MAX_FILE_CHARS = 6000
MAX_IMPORTERS = 3

SYSTEM = f"""You are the Reader in a code review team.
Summarize what this change does in ONE sentence of at most 30 words.
{DATA_RULE}"""


def run(deps: Deps, state: ReviewState) -> dict[str, Any]:
    diff = git_info.diff(state.repo, state.base, state.head)
    files = git_info.changed_files(state.repo, state.base, state.head)
    messages = git_info.commit_messages(state.repo, state.base, state.head)
    related = related_code(state.head_dir, files)
    functions = [
        f"{path}:{name}" for path in files if path.endswith(".py")
        for name in changed_functions(_source(state.base_dir / path), _source(state.head_dir / path))
    ]  # fmt: skip

    prompt = "\n\n".join([untrusted("commit messages", messages), untrusted("diff", diff)])
    reply_lines = deps.llm.complete("reader", SYSTEM, prompt).text.strip().splitlines()
    summary = (reply_lines or [""])[0][:300]  # enforce one line, whatever the model sends
    return {
        "diff": diff,
        "changed_files": files,
        "changed_functions": functions,
        "commit_messages": messages,
        "related_code": related,
        "summary": summary,
    }


def changed_functions(base_source: str, head_source: str) -> list[str]:
    """Names of functions and methods that were added, removed or edited."""
    base, head = _functions(base_source), _functions(head_source)
    return sorted(name for name in base.keys() | head.keys() if base.get(name) != head.get(name))


def _functions(source: str) -> dict[str, str]:
    """Map 'func' or 'Class.method' to its code, ignoring formatting and comments."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {}
    found: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    found[f"{node.name}.{item.name}"] = ast.dump(item)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.col_offset == 0:
            found[node.name] = ast.dump(node)
    return found


def _source(path: Path) -> str:
    return path.read_text(errors="replace") if path.is_file() else ""


def related_code(head_dir: Path, changed: list[str]) -> dict[str, str]:
    """Changed Python files, plus up to MAX_IMPORTERS other files that import each one."""
    related: dict[str, str] = {}
    python_files = sorted(p.relative_to(head_dir).as_posix() for p in head_dir.rglob("*.py"))
    for path in changed:
        if not path.endswith(".py") or not (head_dir / path).is_file():
            continue  # deleted files and non-Python files are only seen in the diff
        related[path] = _read(head_dir / path)
        module = module_name(path)
        pattern = re.compile(rf"^\s*(from\s+{re.escape(module)}\s+import|import\s+{re.escape(module)}\b)", re.M)
        importers = [f for f in python_files if f not in related and pattern.search(_read(head_dir / f))]
        for importer in importers[:MAX_IMPORTERS]:
            related[importer] = _read(head_dir / importer)
    return related


def module_name(path: str) -> str:
    """'pkg/mod.py' -> 'pkg.mod' (how a test inside the sandbox imports it)."""
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def _read(path: Path) -> str:
    return path.read_text(errors="replace")[:MAX_FILE_CHARS]
