# Proof Bot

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
# → ghcr.io/cmcclellan79/proofbot-lean:0.1.0
```

After the first release, make both packages **public** in GitHub's package settings. Akash providers pull images anonymously.

Then bump the tags in `deploy/` and in the awesome-akash template.

## Deploying on Akash

Use the [awesome-akash template](https://github.com/akash-network/awesome-akash/tree/master/proof-bot), or deploy `deploy/deploy.yaml` from this repo with Akash Console or `akt deploy`. Validate first with `akt sdl validate deploy/deploy.yaml`.

Before deploying, replace `CHANGE_ME_DB`, `CHANGE_ME_API` and `CHANGE_ME_LEAN`. Each appears in more than one service, and the copies must match.

## Choosing a prover

| | `deploy/deploy.yaml` | `deploy/deploy-kimina-72b.yaml` |
|---|---|---|
| Model | DeepSeek-Prover-V2-7B | [Kimina-Prover-72B](https://huggingface.co/project-numina/Kimina-Prover-72B) (MIT, 84.0% pass@32 on miniF2F-test) |
| GPUs | 1x 24 GB+ | 4x 80 GB (A100/H100) on one node, tensor parallel |
| Attempts | Fast, cheap | Slow (long reasoning before each answer), much stronger |
| Best for | Bulk mode, everyday use | Assurance mode on hard theorems |

Switching models only changes environment variables on `worker` (`PROVER_MODEL`, `PROVER_PROMPT_STYLE`, sampling settings) and the `prover` service's resources. `PROVER_PROMPT_STYLE=kimina` uses the prompt format from the Kimina model card.

Notes on the 72B variant:
- Providers with 4 matching 80 GB GPUs on one node are scarce and expensive. Check availability in Akash Console first.
- The model card's example uses 8 GPUs; 4x 80 GB fits the ~146 GB of BF16 weights with room for a 32k context. If vLLM runs out of memory, lower `--max-model-len` or move to 8 GPUs.
- Lean/Mathlib version: the model card doesn't say, but the Kimina team stated on the Lean Zulip that Kimina-Prover was trained with **v4.15.0**, the default in `lean/Dockerfile`. That was said about the Preview release; it's the best available evidence for the 72B model too, but not a guarantee.
- Middle option: Kimina also released distilled 1.5B and 7B versions. They run on one GPU, use the same Lean version and `PROVER_PROMPT_STYLE=kimina`, and need only env var changes in `deploy/deploy.yaml`.

## Configuration

Orchestrator settings (all environment variables; see `orchestrator/proofbot/config.py`):

| Variable | Default | Meaning |
|---|---|---|
| `API_TOKEN` | none (required) | Bearer token for the API |
| `DATABASE_URL` | | Postgres connection string |
| `PROVER_URL` | `http://prover:8000/v1` | OpenAI-compatible prover endpoint |
| `PROVER_MODEL` | `deepseek-ai/DeepSeek-Prover-V2-7B` | Model name sent to the prover |
| `PROVER_PROMPT_STYLE` | `deepseek` | `deepseek` or `kimina` |
| `PROVER_TEMPERATURE` / `PROVER_TOP_P` / `PROVER_MAX_TOKENS` | `0.8` / `0.95` / `8192` | Sampling |
| `LEAN_URL` / `LEAN_API_KEY` | `http://lean:8000` / none | Lean checker |
| `CHECK_TIMEOUT_S` | `60` | Per-check Lean timeout |
| `ASSURANCE_MAX_ATTEMPTS` / `ASSURANCE_TIMEOUT_S` | `256` / `1800` | Assurance budget |
| `BULK_MAX_ATTEMPTS` / `BULK_TIMEOUT_S` | `16` / `120` | Bulk budget |
| `RESTART_EVERY` | `4` | Fresh attempt every N tries |
| `WORKER_CONCURRENCY` | `8` | Jobs per worker replica at once |

## Scaling for bulk mode

| Bottleneck | Sign | Fix |
|---|---|---|
| Lean | Workers waiting on `/api/check` | Raise `lean` count (4–8) |
| Prover | GPU near 100% | Raise `prover` count |
| Workers | Queue growing, GPU and Lean idle | Raise `WORKER_CONCURRENCY` or `worker` count |

## API

All endpoints except `/health` need `Authorization: Bearer <API_TOKEN>`.

```bash
# Submit
curl -X POST https://<host>/jobs -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"mode": "assurance", "statements": ["theorem add_zero_eq (n : ℕ) : n + 0 = n"]}'

# Status
curl https://<host>/jobs/<id> -H "Authorization: Bearer $TOKEN"

# Proof (.lean text; first line says VERIFIED or DRAFT; X-Proof-Status header too)
curl https://<host>/jobs/<id>/proof -H "Authorization: Bearer $TOKEN"
```

`header` (optional, default `import Mathlib`) may only contain `import`, `open` and `set_option` lines.

Job statuses: `queued`, `running`, `verified`, `draft` (budget used up, best attempt saved), `failed` (an error, recorded in `last_feedback`).

## What it proves, and what it doesn't

It proves the statement it was given, in Lean. It does **not** prove that the statement captures what you meant, or that a Lean model of a system matches the deployed code. Review statements by hand, especially in assurance mode.

## Known gaps

- `orchestrator/proofbot/lean.py` assumes Kimina's `/api/check` request and response format. Confirm it at `http://<lean>:8000/docs` for the version pinned in `lean/Dockerfile`.
- Pin the vLLM image tag (not `latest`) and the Python dependencies before production.
- `lean/Dockerfile` uses the `kimina-ast-server` PyPI package because its setup command is documented. It's a variant of Project Numina's original server.

## License

MIT. Prover models and Lean components carry their own licenses (Kimina-Prover-72B and Kimina Lean Server are MIT; check DeepSeek-Prover's license on its model card).
