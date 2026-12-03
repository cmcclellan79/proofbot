# Lean checker: Lean 4 + Mathlib + REPL pool behind a REST API (Kimina Lean Server).
#
# Uses the kimina-ast-server package from PyPI because its setup command is documented.
# The original project is github.com/project-numina/kimina-lean-server; switch to it
# if you prefer, keeping the same Lean version.
#
# LEAN_VERSION must match the Mathlib your prover model was trained against.
# A mismatch shows up as many "unknown identifier" errors on otherwise good proofs.
# v4.15.0 is what the Kimina team said Kimina-Prover was trained with (Lean Zulip,
# Apr 2025), and it's the version Numina's Lean datasets use. Keep it for Kimina models.
FROM python:3.12-slim

ARG LEAN_VERSION=v4.15.0
ARG KIMINA_VERSION=2.1.2

RUN apt-get update \
 && apt-get install -y --no-install-recommends git curl ca-certificates build-essential jq \
 && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "kimina-ast-server==${KIMINA_VERSION}"

ENV LEAN_SERVER_WORKSPACE=/workspace \
    PATH="/root/.elan/bin:${PATH}"
WORKDIR /workspace

# Installs elan + Lean, clones and builds repl, ast_export and mathlib4.
# Slow (tens of minutes) and large (several GB): do it once at build time, not at startup.
RUN kimina-ast-server setup --workspace /workspace --lean-version "${LEAN_VERSION}"

ENV LEAN_SERVER_HOST=0.0.0.0 \
    LEAN_SERVER_PORT=8000 \
    LEAN_SERVER_ENVIRONMENT=prod

EXPOSE 8000
CMD ["kimina-ast-server", "run"]
