# Knowledge base and retrieval (M4, M5, M6i, M6, M7) — Person A

## Collection
All external data enters through **one service, the tool layer (M5)**. Its allow-list is `config/tools.yaml`: Hacker News (Algolia + Firebase), GitHub REST, Dev.to and Stack Exchange.
- Scouts (M4) never open a socket to the internet. They call `POST /fetch` on M5, and a Kubernetes NetworkPolicy enforces this.
- M5 does three things to every response:
  - honours robots.txt and per-host rate limits;
  - caches the response;
  - strips markup and prompt-injection patterns before returning text, which is always treated as data, never as instructions.
- Reddit and Product Hunt were left out because of their terms of service and authentication requirements (DDR-003).

The 2026-12-04 collection holds **2,611 evidence cards**:

| Source | Cards |
|---|---|
| Hacker News | 713 |
| GitHub | 700 |
| Dev.to | 698 |
| Stack Exchange | 500 |

1,170 cards were published in the last 365 days and 380 in the last 90 days.

Each card keeps:
- the source URL, the retrieval time and the publish date;
- niche tags;
- chunks with stable ids of the form `card_<hash>#c<n>`. Scores cite these ids.

## Ingestion (M6i)
- Cards are de-duplicated by URL and content hash, chunked, and embedded with `BAAI/bge-small-en-v1.5` (384-d, CPU, fastembed).
- They are stored in Postgres 16 + pgvector.
- Ingestion is idempotent: re-running it on the same file adds 0 rows.
- A snapshot (`cards.jsonl.gz` and a `pg_dump`) is published as the release `kb-snapshot-2026-12-04`. A fresh cluster or CI job restores it in about a minute instead of re-scraping.

## Retrieval (M6)
Hybrid search:
1. pgvector cosine search and Postgres full-text search run side by side.
2. Their results are merged with reciprocal rank fusion.
3. The merged list is re-ranked by the cross-encoder `ms-marco-MiniLM-L-6-v2`.
4. Optional filters: source, niche and date range.

Every hit returns the evidence id, quote, URL and date, so a scorer can only cite something that exists.

| Configuration (20 labelled queries) | recall@5 | MRR |
|---|---|---|
| Hybrid, no rerank | 0.621 | 0.727 |
| **Hybrid + rerank (deployed)** | **0.754** | **0.785** |

The CI job `retrieval-gate` restores the snapshot and fails a PR that drops below `eval/retrieval/baseline.json` (0.72 / 0.75).

## Niches and gaps (M7)
- M7 clusters card embeddings with KMeans and labels each cluster with its top keywords.
- A "gap" is a cluster with many complaint or request signals and few existing products.
- Ideation (M8) uses gaps as seeds, and every proposed idea must cite the gap evidence.

## Limitations
- Coverage is skewed towards developer audiences, because all four sources are developer sites.
- Dates are missing on some GitHub cards, so the recency feature is computed only over dated cards.
- The embedding model is small and English-only.

Screenshots: KB coverage (26) and the retrieval gate (25). A `/search` response was not captured on its own; evidence ids appear on every verdict card (16, 17).
