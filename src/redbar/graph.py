"""Wires the five agents into a LangGraph pipeline.

reader -> hunter -> prover -> skeptic -> reporter
The model is used by the Hunter, Prover and Skeptic, plus one summary line in the Reader.
The graph skips ahead to the reporter when there is nothing left to check.
"""

from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph

from redbar.agents import hunter, prover, reader, reporter, skeptic
from redbar.agents.deps import Deps
from redbar.state import ReviewState


def build_graph(deps: Deps) -> Any:
    graph = StateGraph(ReviewState)
    for name, agent in [("reader", reader), ("hunter", hunter), ("prover", prover), ("skeptic", skeptic)]:
        graph.add_node(name, partial(agent.run, deps))
    graph.add_node("reporter", reporter.run)  # a template: needs no model

    graph.add_edge(START, "reader")
    graph.add_edge("reader", "hunter")
    graph.add_conditional_edges("hunter", _after_hunter, ["prover", "reporter"])
    graph.add_conditional_edges("prover", _after_prover, ["skeptic", "reporter"])
    graph.add_edge("skeptic", "reporter")
    graph.add_edge("reporter", END)
    return graph.compile()


def _after_hunter(state: ReviewState) -> str:
    return "prover" if state.suspects else "reporter"


def _after_prover(state: ReviewState) -> str:
    return "skeptic" if any(proof.verdict.proven for proof in state.proofs) else "reporter"


def run_review(deps: Deps, initial: ReviewState) -> ReviewState:
    result = build_graph(deps).invoke(initial)
    return ReviewState.model_validate(result)
