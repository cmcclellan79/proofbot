"""Calls the prover model (vLLM, OpenAI-compatible API).

Prompt style is per model family (PROVER_PROMPT_STYLE):
  deepseek  DeepSeek-Prover style: plain "complete this Lean code" request.
  kimina    Kimina-Prover style: expert system message + "think step by step" request,
            as shown on the Kimina-Prover model card. It reasons at length before the
            final ```lean4 block, so give it a large PROVER_MAX_TOKENS.
"""
import re

from openai import AsyncOpenAI

from . import config

client = AsyncOpenAI(base_url=config.PROVER_URL, api_key="not-needed")

SYSTEM = {
    "deepseek": None,
    "kimina": "You are an expert in mathematics and proving theorems in Lean 4.",
}

FRESH = {
    "deepseek": """Complete the following Lean 4 code. Keep the theorem statement exactly as given.

```lean4
{header}

{statement} := by
```
""",
    "kimina": """Think about and solve the following problem step by step in Lean 4.
# Formal statement:
```lean4
{header}

{statement} := by
```
""",
}

REPAIR = """This Lean 4 proof attempt failed.

```lean4
{code}
```

Lean reported:
{feedback}

Write a corrected, complete version. Keep the theorem statement exactly as given.
Reply with the full Lean 4 file in one ```lean4 block.
"""

_BLOCK = re.compile(r"```lean4?\s*\n(.*?)```", re.DOTALL)


def extract_lean(text: str) -> str:
    # Reasoning models may show drafts first; the last block is the final answer.
    blocks = _BLOCK.findall(text)
    return blocks[-1].strip() if blocks else text.strip()


def build_messages(header: str, statement: str, code: str | None, feedback: str | None) -> list[dict]:
    style = config.PROVER_PROMPT_STYLE
    if code is None:
        user = FRESH[style].format(header=header, statement=statement.strip())
    else:
        user = REPAIR.format(code=code, feedback=(feedback or "(no messages)")[:4000])
    messages = [{"role": "system", "content": SYSTEM[style]}] if SYSTEM[style] else []
    messages.append({"role": "user", "content": user})
    return messages


async def propose(header: str, statement: str, code: str | None = None, feedback: str | None = None) -> str:
    resp = await client.chat.completions.create(
        model=config.PROVER_MODEL,
        messages=build_messages(header, statement, code, feedback),
        temperature=config.PROVER_TEMPERATURE,
        top_p=config.PROVER_TOP_P,
        max_tokens=config.PROVER_MAX_TOKENS,
    )
    return extract_lean(resp.choices[0].message.content or "")
