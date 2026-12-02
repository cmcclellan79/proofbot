"""The proof loop as a LangGraph graph: propose -> check -> (done | propose again)."""
import time
from typing import TypedDict

from langgraph.graph import END, StateGraph

from . import config, lean, prover


class ProofState(TypedDict):
    header: str
    statement: str
    max_attempts: int
    deadline: float          # time.monotonic() value
    attempt: int
    code: str | None
    feedback: str | None
    verified: bool


async def propose(state: ProofState) -> dict:
    fresh = state["code"] is None or state["attempt"] % config.RESTART_EVERY == 0
    code = await prover.propose(
        state["header"],
        state["statement"],
        None if fresh else state["code"],
        None if fresh else state["feedback"],
    )
    if not code.lstrip().startswith("import"):
        code = f"{state['header']}\n\n{code}"
    return {"code": code, "attempt": state["attempt"] + 1}


async def check(state: ProofState) -> dict:
    code = state["code"] or ""
    if not lean.keeps_statement(code, state["statement"]):
        return {"verified": False, "feedback": "The theorem statement was changed. Keep it exactly as given."}
    if lean.FORBIDDEN.search(code):
        return {"verified": False, "feedback": "Not allowed: sorry, admit, axiom, native_decide, #eval, run_cmd."}
    verified, feedback = await lean.check(code)
    return {"verified": verified, "feedback": feedback}


def route(state: ProofState) -> str:
    if state["verified"]:
        return END
    if state["attempt"] >= state["max_attempts"] or time.monotonic() >= state["deadline"]:
        return END
    return "propose"


def build():
    g = StateGraph(ProofState)
    g.add_node("propose", propose)
    g.add_node("check", check)
    g.set_entry_point("propose")
    g.add_edge("propose", "check")
    g.add_conditional_edges("check", route, {"propose": "propose", END: END})
    return g.compile()


graph = build()


def initial_state(header: str, statement: str, max_attempts: int, timeout_s: int) -> ProofState:
    return ProofState(
        header=header,
        statement=statement,
        max_attempts=max_attempts,
        deadline=time.monotonic() + timeout_s,
        attempt=0,
        code=None,
        feedback=None,
        verified=False,
    )


def run_config(max_attempts: int) -> dict:
    # Two graph steps per attempt; LangGraph's default limit (25) would cut long searches short.
    return {"recursion_limit": max_attempts * 2 + 10}
