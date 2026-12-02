"""Lean checking via Kimina Lean Server, plus the integrity rules a proof must pass first."""
import re

import httpx

from . import config

# Anything that would let a "proof" pass without the kernel checking it, or run code.
#   sorry / admit      -> unfinished proof
#   axiom              -> assumes what it should prove
#   native_decide      -> trusts compiled code instead of the kernel
#   #eval / run_cmd / run_tac / #exit -> executes code or cuts the file short
FORBIDDEN = re.compile(
    r"\b(sorry|admit|native_decide)\b"
    r"|^\s*(private\s+)?axiom\s"
    r"|#eval|#exit|\brun_cmd\b|\brun_tac\b|\brun_elab\b",
    re.MULTILINE,
)

# Headers may only import modules, open namespaces, or set options.
_HEADER_LINE = re.compile(r"^\s*(import\s+[\w.]+|open\s+.+|set_option\s+.+|--.*)?\s*$")


def header_ok(header: str) -> bool:
    return all(_HEADER_LINE.match(line) for line in header.splitlines())


def _norm(text: str) -> str:
    return " ".join(text.split())


def keeps_statement(code: str, statement: str) -> bool:
    """The proof must contain the submitted statement verbatim (whitespace-insensitive),
    so the prover can't 'succeed' by quietly proving an easier claim."""
    stmt = re.sub(r":=\s*(by)?\s*(sorry)?\s*$", "", statement.strip())
    return _norm(stmt) in _norm(code)


async def check(code: str) -> tuple[bool, str]:
    """Run code through the Lean kernel. Returns (verified, feedback for the prover).

    NOTE: request/response shape follows Kimina Lean Server's /api/check. Confirm it
    against http://lean:8000/docs for the version pinned in lean/Dockerfile.
    """
    headers = {"Authorization": f"Bearer {config.LEAN_API_KEY}"} if config.LEAN_API_KEY else {}
    payload = {"snippets": [{"id": "0", "code": code}], "timeout": config.CHECK_TIMEOUT_S}
    async with httpx.AsyncClient(timeout=config.CHECK_TIMEOUT_S + 30) as client:
        resp = await client.post(f"{config.LEAN_URL}/api/check", json=payload, headers=headers)
        resp.raise_for_status()

    result = resp.json()["results"][0]
    if result.get("error"):
        return False, f"error: {result['error']}"

    messages = (result.get("response") or {}).get("messages", [])
    feedback = "\n".join(f"{m.get('severity')}: {m.get('data')}" for m in messages)
    has_error = any(m.get("severity") == "error" for m in messages)
    uses_sorry = any("sorry" in (m.get("data") or "") for m in messages)
    return (not has_error and not uses_sorry), feedback
