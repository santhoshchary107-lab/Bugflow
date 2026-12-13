-- Run once in pgAdmin's Query Tool on bugflow_db.
-- The Python API also explicitly assigns Tester to newly registered accounts.
ALTER TABLE users ALTER COLUMN role SET DEFAULT 'Tester';
