# proofbot
A Lean 4 theorem-proving agent. An open-weight prover model proposes proofs, and the Lean kernel checks every one. Each result is either **verified** (the kernel accepted it) or a **draft** (it didn't). The model can be wrong as often as it likes; a bad proof never passes as verified.

Built to run on [Akash](https://akash.network). The one-click template lives in [awesome-akash/proof-bot](https://github.com/akash-network/awesome-akash/tree/master/proof-bot).

One engine, two modes:

| | Assurance mode | Bulk mode |
|---|---|---|
| For | Proving properties of a chain, module or algorithm | Generating machine-checked proofs at scale (e.g. training data) |
| Input | A few human-reviewed theorem statements | Thousands of statements |
| Search | Long and patient (256 attempts, 30 min) | Short limits (16 attempts, 2 min) |
| Queue | Runs first | Runs after assurance jobs |
| Output | A `.lean` file someone will rely on | A dataset of verified proofs |

## Repository layout

```
orchestrator/     API + worker image (Python, FastAPI, LangGraph)
lean/             Lean checker image (Lean 4 + Mathlib + Kimina Lean Server)
deploy/           Akash SDLs: deploy.yaml (1 GPU) and deploy-kimina-72b.yaml (4 GPUs)
tests/            Proof-loop tests with stubbed prover and Lean
docker-compose.yml  Local run
.github/workflows/  Tests on every push; builds and pushes images on version tags
```

## Architecture

```
api ──► db ◄── worker ──► prover (GPU)
                  └─────► lean   (CPU)
```

| Service | Image | Role |
|---|---|---|
| `api` | `proofbot-orchestrator` | Public HTTP API. Validates and queues jobs, serves results. |
| `worker` | `proofbot-orchestrator` (worker command) | Pulls jobs from Postgres and runs the proof loop. Scale for bulk. |
| `prover` | `vllm/vllm-openai` | Prover model on a GPU, OpenAI-compatible API. |
| `lean` | `proofbot-lean` | Lean 4 + Mathlib REPL pool behind a REST API ([Kimina Lean Server](https://github.com/project-numina/kimina-lean-server)). |
| `db` | `postgres:16` | Job queue and results. |

### The proof loop

`orchestrator/proofbot/graph.py` is a LangGraph graph:

1. **Propose:** the prover writes a full Lean file for the statement. On retries it gets the previous attempt plus Lean's error messages. Every few attempts it starts fresh (`RESTART_EVERY`) so the search doesn't get stuck on one bad idea.
2. **Check:** before Lean sees it, the attempt must
   - contain the submitted statement verbatim, so the prover can't swap in an easier claim, and
   - avoid `sorry`, `admit`, `axiom`, `native_decide`, `#eval`, `run_cmd`, `#exit`.

   Then Lean checks it. Verified means no errors and no `sorry` warnings.
3. **Stop** when verified, out of attempts, or out of time. Otherwise go back to 1.

## Running locally

```bash
# With a local NVIDIA GPU
docker compose --profile gpu up --build

# Or with a prover running elsewhere (any OpenAI-compatible endpoint)
PROVER_URL=https://<host>/v1 docker compose up --build
```

The first build of the Lean image takes a long time because it builds Mathlib. The API is at `http://localhost:8000` with token `dev-token`.

Tests (no GPU or Lean needed):

```bash
pip install -r orchestrator/requirements.txt
python tests/test_loop.py
```

## Releasing images

Push a version tag and CI builds and pushes both images to GHCR:

```bash
git tag v0.1.0 && git push origin v0.1.0
# → ghcr.io/cmcclellan79/proofbot-orchestrator:0.1.0
