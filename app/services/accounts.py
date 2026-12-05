import asyncpg

from app.exceptions import PaymentConflict


async def topup(pool: asyncpg.Pool, user_id: str, payment_id: str, amount: int) -> dict:
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "INSERT INTO accounts (user_id) VALUES ($1) ON CONFLICT DO NOTHING", user_id
        )
        payment = await conn.fetchrow(
            """INSERT INTO payments (payment_id, user_id, amount) VALUES ($1, $2, $3)
               ON CONFLICT (payment_id) DO NOTHING RETURNING payment_id""",
            payment_id, user_id, amount,
        )
        if payment is None:
            existing = await conn.fetchrow(
                "SELECT user_id, amount FROM payments WHERE payment_id = $1", payment_id
            )
            if existing["user_id"] != user_id or existing["amount"] != amount:
                raise PaymentConflict
            balance = await conn.fetchval(
                "SELECT balance FROM accounts WHERE user_id = $1", user_id
            )
            return {"payment_id": payment_id, "credited": False, "balance": balance}

        balance = await conn.fetchval(
            "UPDATE accounts SET balance = balance + $2 WHERE user_id = $1 RETURNING balance",
            user_id, amount,
        )
        await conn.execute(
            """INSERT INTO operations (user_id, kind, amount, payment_id)
               VALUES ($1, 'topup', $2, $3)""",
            user_id, amount, payment_id,
        )
        return {"payment_id": payment_id, "credited": True, "balance": balance}


async def get_balance(pool: asyncpg.Pool, user_id: str) -> dict:
    # The balance and the ledger must come from the same database snapshot.
    async with pool.acquire() as conn:
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            balance = await conn.fetchval(
                "SELECT balance FROM accounts WHERE user_id = $1", user_id
            )
            operations = await conn.fetch(
                """SELECT id, kind, amount, payment_id, generation_id, created_at
                   FROM operations WHERE user_id = $1 ORDER BY id""",
                user_id,
            )
    return {
        "user_id": user_id,
        "balance": balance or 0,
        "operations": [dict(row) for row in operations],
    }
