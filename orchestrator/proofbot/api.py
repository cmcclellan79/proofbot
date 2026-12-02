"""Public HTTP API. Run with:  uvicorn proofbot.api:app --host 0.0.0.0 --port 8000"""
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from . import config, db, lean


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not config.API_TOKEN:
        raise RuntimeError("API_TOKEN must be set")
    await db.init()
    yield
    await db.pool.close()


app = FastAPI(title="Proof Bot", lifespan=lifespan)


def require_token(authorization: str | None = Header(default=None)) -> None:
    if authorization != f"Bearer {config.API_TOKEN}":
        raise HTTPException(status_code=401, detail="invalid or missing token")


class JobsIn(BaseModel):
    mode: Literal["assurance", "bulk"]
    statements: list[str] = Field(min_length=1, max_length=10_000)
    header: str = "import Mathlib"


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/jobs", dependencies=[Depends(require_token)])
async def create_jobs(body: JobsIn):
    if not lean.header_ok(body.header):
        raise HTTPException(400, "header may only contain import, open, and set_option lines")
    for s in body.statements:
        if lean.FORBIDDEN.search(s):
            raise HTTPException(400, f"statement uses a forbidden construct: {s[:80]}")
    ids = await db.enqueue(body.mode, body.header, body.statements)
    return {"mode": body.mode, "job_ids": ids}


@app.get("/jobs/{job_id}", dependencies=[Depends(require_token)])
async def get_job(job_id: str):
    job = await db.get(job_id)
    if job is None:
        raise HTTPException(404, "no such job")
    return {k: job[k] for k in ("id", "mode", "status", "attempts", "statement", "created_at", "finished_at")}


@app.get("/jobs/{job_id}/proof", dependencies=[Depends(require_token)], response_class=PlainTextResponse)
async def get_proof(job_id: str):
    job = await db.get(job_id)
    if job is None or job["best_code"] is None:
        raise HTTPException(404, "no proof yet")
    label = "VERIFIED by the Lean kernel" if job["status"] == "verified" else "DRAFT, not verified"
    return PlainTextResponse(
        f"-- {label}\n{job['best_code']}\n",
        headers={"X-Proof-Status": job["status"]},
    )
