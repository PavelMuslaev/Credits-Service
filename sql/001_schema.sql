CREATE TABLE IF NOT EXISTS accounts (
    user_id VARCHAR(128) PRIMARY KEY,
    balance NUMERIC NOT NULL DEFAULT 0 CHECK (balance >= 0 AND balance = trunc(balance))
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id VARCHAR(128) PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL REFERENCES accounts(user_id),
    amount BIGINT NOT NULL CHECK (amount > 0)
);

CREATE TABLE IF NOT EXISTS generations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL REFERENCES accounts(user_id),
    status VARCHAR(16) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'done', 'failed')),
    cost BIGINT NOT NULL CHECK (cost > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS operations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL REFERENCES accounts(user_id),
    kind VARCHAR(16) NOT NULL CHECK (kind IN ('topup', 'debit', 'refund')),
    amount BIGINT NOT NULL CHECK (amount <> 0),
    payment_id VARCHAR(128) REFERENCES payments(payment_id),
    generation_id BIGINT REFERENCES generations(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (
        (kind = 'topup' AND amount > 0 AND payment_id IS NOT NULL AND generation_id IS NULL)
        OR (kind = 'debit' AND amount < 0 AND payment_id IS NULL AND generation_id IS NOT NULL)
        OR (kind = 'refund' AND amount > 0 AND payment_id IS NULL AND generation_id IS NOT NULL)
    ),
    UNIQUE (payment_id),
    UNIQUE (generation_id, kind)
);
CREATE INDEX IF NOT EXISTS operations_user_id_id_idx ON operations (user_id, id);
