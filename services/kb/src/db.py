"""KB storage: cards, sources, chunks (pgvector), ingestion runs."""
import os

import psycopg
from pgvector.psycopg import register_vector

DIM = 384
SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS cards (
  id text PRIMARY KEY, name text NOT NULL, summary text, problem text, customer text,
  niche_tags text[], stage text, funding_usd double precision, source text NOT NULL,
  url text UNIQUE NOT NULL, published_at date, fetched_at date, text text, name_key text);
CREATE INDEX IF NOT EXISTS cards_name_key ON cards(name_key);
CREATE TABLE IF NOT EXISTS card_sources (
  card_id text REFERENCES cards(id) ON DELETE CASCADE, platform text, url text,
  fetched_at date, PRIMARY KEY (card_id, url));
CREATE TABLE IF NOT EXISTS chunks (
  chunk_id text PRIMARY KEY, card_id text REFERENCES cards(id) ON DELETE CASCADE,
  embedding vector({DIM}), date date, text text,
  tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED);
CREATE INDEX IF NOT EXISTS chunks_tsv ON chunks USING gin(tsv);
CREATE INDEX IF NOT EXISTS chunks_emb ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE TABLE IF NOT EXISTS ingestion_runs (
  run_id text PRIMARY KEY, source text, added int, dropped int, at timestamptz DEFAULT now());
"""


def connect(url: str | None = None) -> psycopg.Connection:
    conn = psycopg.connect(url or os.environ["DATABASE_URL"], autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)
    return conn


def migrate(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA)
