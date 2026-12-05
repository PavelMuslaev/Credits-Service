from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI

from app.config import get_database_url
from app.routers import accounts, generations


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = await asyncpg.create_pool(get_database_url(), min_size=1, max_size=10)
    try:
        yield
    finally:
        await app.state.pool.close()


app = FastAPI(title="Credits and generations", lifespan=lifespan)
app.include_router(accounts.router)
app.include_router(generations.router)
