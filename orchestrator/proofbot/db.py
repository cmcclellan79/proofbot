"""Postgres access: schema setup, job queue, results."""
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from . import config

pool = AsyncConnectionPool(
    config.DATABASE_URL,
    open=False,
    kwargs={"autocommit": True, "row_factory": dict_row},
)


async def init() -> None:
    await pool.open()
    async with pool.connection() as conn:
        await conn.execute((Path(__file__).parent / "schema.sql").read_text())


async def enqueue(mode: str, header: str, statements: list[str]) -> list[str]:
    budget = config.MODES[mode]
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            INSERT INTO jobs (mode, header, statement, max_attempts, timeout_s)
            SELECT %s, %s, s, %s, %s FROM unnest(%s::text[]) AS s
            RETURNING id
            """,
            (mode, header, budget["max_attempts"], budget["timeout_s"], statements),
        )
        return [str(r["id"]) for r in await cur.fetchall()]


# Claims one job. Also reclaims jobs whose worker died (running far past their budget).
CLAIM_SQL = """
UPDATE jobs SET status = 'running', started_at = now()
WHERE id = (
    SELECT id FROM jobs
    WHERE status = 'queued'
       OR (status = 'running' AND started_at < now() - make_interval(secs => timeout_s * 2))
    ORDER BY (mode = 'assurance') DESC, created_at
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
RETURNING *
"""


async def claim() -> dict | None:
    async with pool.connection() as conn:
        cur = await conn.execute(CLAIM_SQL)
        return await cur.fetchone()


async def finish(job_id, status: str, attempts: int, code: str | None, feedback: str | None) -> None:
    async with pool.connection() as conn:
        await conn.execute(
            """
            UPDATE jobs
            SET status = %s, attempts = %s, best_code = %s, last_feedback = %s, finished_at = now()
            WHERE id = %s
            """,
            (status, attempts, code, feedback, job_id),
        )


async def get(job_id: str) -> dict | None:
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT * FROM jobs WHERE id = %s", (job_id,))
        return await cur.fetchone()
