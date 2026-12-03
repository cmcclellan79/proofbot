"""Run the proof loop with stubbed prover and Lean to check control flow and guards."""
import asyncio
import sys

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "orchestrator"))

from proofbot import graph as G, lean, prover  # noqa: E402

STMT = "theorem t (n : Nat) : n + 0 = n"
HEADER = "import Mathlib"


def run(script, max_attempts=10, timeout=60):
    """script: list of (code_from_prover, lean_ok) per attempt."""
    calls = {"propose": [], "lean": 0}
    it = iter(script)

    async def fake_propose(header, statement, code=None, feedback=None):
        calls["propose"].append("fresh" if code is None else "repair")
        return next(it)

    async def fake_check(code):
        calls["lean"] += 1
        return (True, "") if "GOOD" in code else (False, "error: type mismatch")

    prover.propose = fake_propose
    lean.check = fake_check
    g = G.build()
    st = G.initial_state(HEADER, STMT, max_attempts, timeout)
    out = asyncio.run(g.ainvoke(st, config=G.run_config(max_attempts)))
    return out, calls


good = f"{STMT} := by simp -- GOOD"
bad = f"{STMT} := by rfl"

# 1. Verified on 3rd attempt; header prepended
out, c = run([bad, bad, good])
assert out["verified"] and out["attempt"] == 3 and out["code"].startswith("import Mathlib"), out
print("1 ok: verified on attempt 3, modes", c["propose"])

# 2. Budget exhausted -> draft
out, c = run([bad] * 5, max_attempts=5)
assert not out["verified"] and out["attempt"] == 5
print("2 ok: draft after 5")

# 3. Changed statement rejected before Lean
out, c = run(["theorem t (n : Nat) : True := by trivial -- GOOD"], max_attempts=1)
assert not out["verified"] and c["lean"] == 0 and "statement was changed" in out["feedback"]
print("3 ok: statement swap blocked")

# 4. sorry / native_decide / #eval rejected before Lean
for cheat in ["sorry", "native_decide", "by\n  #eval IO.println 1\n  simp"]:
    out, c = run([f"{STMT} := by {cheat} -- GOOD"], max_attempts=1)
    assert not out["verified"] and c["lean"] == 0, cheat
print("4 ok: forbidden constructs blocked")

# 5. Long search beyond LangGraph default recursion limit (25 steps)
out, c = run([bad] * 39 + [good], max_attempts=40)
assert out["verified"] and out["attempt"] == 40
print("5 ok: 40-attempt search completes")

# 6. Restart cadence: fresh at attempts 0,4,8
out, c = run([bad] * 9, max_attempts=9)
assert [i for i, m in enumerate(c["propose"]) if m == "fresh"] == [0, 4, 8], c["propose"]
print("6 ok: restarts at", [0, 4, 8])

# 7. Header + statement validation
assert lean.header_ok("import Mathlib\nopen Nat\nset_option maxHeartbeats 400000")
assert not lean.header_ok("import Mathlib\n#eval IO.println 1")
assert lean.keeps_statement(f"{HEADER}\n\ntheorem t (n : Nat) :\n   n + 0 = n := by simp", STMT + " := by sorry")
print("7 ok: header and statement checks")

# 8. Prover output extraction
assert prover.extract_lean("blah\n```lean4\nA\n```\nmore\n```lean4\nB\n```") == "B"
print("8 ok: extract last lean block")

# 9. Prompt styles
from proofbot import config  # noqa: E402
config.PROVER_PROMPT_STYLE = "kimina"
m = prover.build_messages(HEADER, STMT, None, None)
assert m[0]["role"] == "system" and "expert in mathematics" in m[0]["content"]
assert m[1]["content"].startswith("Think about and solve") and STMT in m[1]["content"]
config.PROVER_PROMPT_STYLE = "deepseek"
m = prover.build_messages(HEADER, STMT, None, None)
assert len(m) == 1 and m[0]["content"].startswith("Complete the following")
m = prover.build_messages(HEADER, STMT, "old code", "error: x")
assert "old code" in m[0]["content"] and "error: x" in m[0]["content"]
print("9 ok: deepseek and kimina prompt styles")

# 10. Interpreting Lean responses fails closed (shapes from kimina-ast-client 0.2.2)
I = lean.interpret
ok = {"results": [{"id": "0", "time": 1.2, "response": {"env": 0, "messages": [
    {"severity": "info", "pos": {"line": 1, "column": 0}, "data": "Goals accomplished"}]}}]}
assert I(ok)[0] is True
assert I({"results": [{"id": "0", "response": {"env": 0}}]})[0] is True            # no messages at all
assert I({"results": [{"id": "0", "response": {"message": "Lean process timed out"}}]})[0] is False
assert I({"results": [{"id": "0", "error": "no REPL available"}]})[0] is False
assert I({"results": [{"id": "0", "response": None}]})[0] is False
assert I({"results": [{"id": "0"}]})[0] is False
assert I({"results": []})[0] is False
assert I({})[0] is False
assert I({"results": [{"id": "0", "response": {"env": 0, "messages": [
    {"severity": "error", "pos": {"line": 3, "column": 2}, "data": "unsolved goals"}]}}]})[0] is False
assert I({"results": [{"id": "0", "response": {"env": 0, "sorries": [{"goal": "⊢ True"}]}}]})[0] is False
assert I({"results": [{"id": "0", "response": {"env": 0, "messages": [
    {"severity": "warning", "pos": {"line": 3, "column": 2}, "data": "declaration uses 'sorry'"}]}}]})[0] is False
print("10 ok: Lean response interpretation fails closed")
print("ALL PASSED")
