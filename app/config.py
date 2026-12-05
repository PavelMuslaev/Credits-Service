import os


DEFAULT_DATABASE_URL = "postgresql://credits:credits@localhost:5432/credits"
GENERATION_COST = 10
MAX_BIGINT = 2**63 - 1


def get_database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
