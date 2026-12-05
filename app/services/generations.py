import asyncpg

from app.config import GENERATION_COST, MAX_BIGINT
from app.exceptions import CompletionConflict, GenerationNotFound, InsufficientCredits


async def create_generation(pool: asyncpg.Pool, user_id: str) -> dict:
    async with pool.acquire() as conn, conn.transaction():
        balance = await conn.fetchval(
            """UPDATE accounts SET balance = balance - $2
               WHERE user_id = $1 AND balance >= $2 RETURNING balance""",
            user_id, GENERATION_COST,
        )
        if balance is None:
            raise InsufficientCredits
        generation = await conn.fetchrow(
            """INSERT INTO generations (user_id, cost) VALUES ($1, $2)
               RETURNING id, user_id, status, cost""",
            user_id, GENERATION_COST,
        )
        await conn.execute(
            """INSERT INTO operations (user_id, kind, amount, generation_id)
               VALUES ($1, 'debit', $2, $3)""",
            user_id, -GENERATION_COST, generation["id"],
        )
        return dict(generation)


async def complete_generation(pool: asyncpg.Pool, generation_id: int, ok: bool) -> dict:
    # PostgreSQL bigint cannot represent identifiers outside this range.
    if not 1 <= generation_id <= MAX_BIGINT:
        raise GenerationNotFound
    async with pool.acquire() as conn, conn.transaction():
        generation = await conn.fetchrow(
            "SELECT id, user_id, status, cost FROM generations WHERE id = $1 FOR UPDATE",
            generation_id,
        )
        if generation is None:
            raise GenerationNotFound
        target = "done" if ok else "failed"
        if generation["status"] != "pending":
            if generation["status"] != target:
                raise CompletionConflict
            return dict(generation)

        if not ok:
            await conn.execute(
                "UPDATE accounts SET balance = balance + $2 WHERE user_id = $1",
                generation["user_id"], generation["cost"],
            )
            await conn.execute(
                """INSERT INTO operations (user_id, kind, amount, generation_id)
                   VALUES ($1, 'refund', $2, $3)""",
                generation["user_id"], generation["cost"], generation_id,
            )
        generation = await conn.fetchrow(
            """UPDATE generations SET status = $2 WHERE id = $1
               RETURNING id, user_id, status, cost""",
            generation_id, target,
        )
        return dict(generation)
