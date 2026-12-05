import asyncio
import os
from urllib.parse import urlparse

import httpx
import pytest
import pytest_asyncio

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError("Set TEST_DATABASE_URL to a dedicated PostgreSQL database named credits_test")
url = urlparse(TEST_DATABASE_URL)
if url.scheme not in {"postgres", "postgresql"} or url.path != "/credits_test":
    raise RuntimeError("Tests require a dedicated PostgreSQL database named credits_test")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from app.main import app  # noqa: E402


@pytest_asyncio.fixture
async def client():
    async with app.router.lifespan_context(app):
        async with app.state.pool.acquire() as conn:
            assert await conn.fetchval("SELECT current_database()") == "credits_test"
            assert "PostgreSQL" in await conn.fetchval("SELECT version()")
            await conn.execute(
                "TRUNCATE operations, generations, payments, accounts RESTART IDENTITY CASCADE"
            )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client


async def add_credits(client, amount=10, payment_id="payment-1", user_id="user-1"):
    return await client.post("/topup", json={
        "user_id": user_id, "payment_id": payment_id, "amount": amount,
    })


async def get_balance(client, user_id="user-1"):
    response = await client.get("/balance", params={"user_id": user_id})
    assert response.status_code == 200
    return response.json()


@pytest.mark.asyncio
async def test_insufficient_credit_does_not_create_generation(client):
    await add_credits(client, amount=9)
    response = await client.post("/generations", json={"user_id": "user-1"})
    assert response.status_code == 402
    balance = await get_balance(client)
    assert balance["balance"] == 9
    assert [op["kind"] for op in balance["operations"]] == ["topup"]
    assert (await client.post("/generations", json={"user_id": "unknown"})).status_code == 402


@pytest.mark.asyncio
async def test_payment_is_idempotent_and_conflicting_reuse_is_rejected(client):
    first, second = await asyncio.gather(add_credits(client), add_credits(client))
    assert first.status_code == second.status_code == 200
    assert sorted([first.json()["credited"], second.json()["credited"]]) == [False, True]
    assert (await add_credits(client, amount=11)).status_code == 409
    assert (await add_credits(client, user_id="other")).status_code == 409
    balance = await get_balance(client)
    assert balance["balance"] == 10
    assert len(balance["operations"]) == 1
    assert (await get_balance(client, "other"))["balance"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("amount", [0, -1, 1.5, True])
async def test_invalid_amount_is_rejected(client, amount):
    assert (await add_credits(client, amount=amount)).status_code == 422
    assert (await get_balance(client))["operations"] == []


@pytest.mark.asyncio
async def test_failure_refunds_once_even_under_concurrent_callbacks(client):
    await add_credits(client)
    created = await client.post("/generations", json={"user_id": "user-1"})
    assert created.status_code == 201
    assert created.json()["status"] == "pending"
    generation_id = created.json()["id"]
    assert (await get_balance(client))["balance"] == 0
    responses = await asyncio.gather(*[
        client.post(f"/generations/{generation_id}/complete", json={"ok": False})
        for _ in range(10)
    ])
    assert all(r.status_code == 200 and r.json()["status"] == "failed" for r in responses)
    balance = await get_balance(client)
    assert balance["balance"] == 10
    assert [op["kind"] for op in balance["operations"]] == ["topup", "debit", "refund"]
    assert [op["amount"] for op in balance["operations"]] == [10, -10, 10]
    assert (await client.post(f"/generations/{generation_id}/complete", json={"ok": True})).status_code == 409
    assert (await get_balance(client)) == balance


@pytest.mark.asyncio
async def test_successful_complete_is_idempotent_and_rejects_conflict(client):
    await add_credits(client)
    generation_id = (await client.post("/generations", json={"user_id": "user-1"})).json()["id"]
    url = f"/generations/{generation_id}/complete"
    first = await client.post(url, json={"ok": True})
    repeat = await client.post(url, json={"ok": True})
    assert first.status_code == repeat.status_code == 200
    assert first.json() == repeat.json()
    assert first.json()["status"] == "done"
    assert (await client.post(url, json={"ok": False})).status_code == 409
    for unknown_id in ("99999", "0", "-1", str(2**63)):
        response = await client.post(f"/generations/{unknown_id}/complete", json={"ok": False})
        assert response.status_code == 404
    balance = await get_balance(client)
    assert balance["balance"] == 0
    assert [op["kind"] for op in balance["operations"]] == ["topup", "debit"]


@pytest.mark.asyncio
async def test_parallel_debits_on_postgresql(client):
    await add_credits(client, amount=30)
    ready = asyncio.Event()

    async def debit():
        await ready.wait()
        return await client.post("/generations", json={"user_id": "user-1"})

    tasks = [asyncio.create_task(debit()) for _ in range(20)]
    ready.set()
    responses = await asyncio.gather(*tasks)
    assert sum(r.status_code == 201 for r in responses) == 3
    assert sum(r.status_code == 402 for r in responses) == 17
    balance = await get_balance(client)
    assert balance["balance"] == 0
    assert [op["kind"] for op in balance["operations"]].count("debit") == 3
    async with app.state.pool.acquire() as conn:
        assert await conn.fetchval("SELECT count(*) FROM generations") == 3


@pytest.mark.asyncio
async def test_competing_completion_results_have_one_winner(client):
    await add_credits(client)
    generation_id = (await client.post("/generations", json={"user_id": "user-1"})).json()["id"]
    url = f"/generations/{generation_id}/complete"
    ok, fail = await asyncio.gather(
        client.post(url, json={"ok": True}), client.post(url, json={"ok": False})
    )
    assert sorted([ok.status_code, fail.status_code]) == [200, 409]
    balance = await get_balance(client)
    assert balance["balance"] == (10 if fail.status_code == 200 else 0)
    assert [op["kind"] for op in balance["operations"]].count("refund") == (fail.status_code == 200)
