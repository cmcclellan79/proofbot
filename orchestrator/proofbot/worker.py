"""Worker: pulls jobs from Postgres and runs the proof loop. Scale replicas for bulk mode.

Run with:  python -m proofbot.worker
"""
import asyncio
import logging

from . import config, db
from .graph import graph, initial_state, run_config

log = logging.getLogger("proofbot.worker")


async def run_job(job: dict) -> None:
    state = initial_state(job["header"], job["statement"], job["max_attempts"], job["timeout_s"])
    try:
        out = await asyncio.wait_for(
            graph.ainvoke(state, config=run_config(job["max_attempts"])),
            timeout=job["timeout_s"] + 120,  # hard stop if a single call hangs
        )
        status = "verified" if out["verified"] else "draft"
        await db.finish(job["id"], status, out["attempt"], out["code"], out["feedback"])
        log.info("job %s -> %s after %d attempts", job["id"], status, out["attempt"])
    except Exception as exc:  # keep the worker alive; record the failure
        log.exception("job %s failed", job["id"])
        await db.finish(job["id"], "failed", 0, None, repr(exc)[:4000])


async def slot(n: int) -> None:
    while True:
        job = await db.claim()
        if job is None:
            await asyncio.sleep(2)
            continue
        await run_job(job)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    await db.init()
    log.info("worker started with %d slots", config.WORKER_CONCURRENCY)
    await asyncio.gather(*(slot(i) for i in range(config.WORKER_CONCURRENCY)))


if __name__ == "__main__":
    asyncio.run(main())
