# Job Search Agent

A conversational job-search agent over a continuously refreshed jobs index. Type
*"remote backend roles in Bangalore, Python, 0-1 years, no unpaid stuff"* and it parses the request into a
validated schema, runs hybrid retrieval + LLM reranking, personalises from your feedback, remembers your
preferences across sessions, and explains why each job fits (grounded only in the posting text).

```
 Job boards ─► ingest worker ─► Postgres + pgvector ◄─ hybrid search (FTS + vectors → RRF → LLM rerank → personalise)
 (Remotive, RemoteOK,   dedupe · expire stale ·          ▲                         ▲
  Greenhouse, Lever,    re-embed only changed            │ tools                   │ preferences / feedback
  Ashby)                                                 └──────── Claude tool-using agent ◄─── FastAPI ◄── Streamlit UI
```

## Status
Schema, ingestion logic, hybrid retrieval, API and unit/integration tests are tested against Postgres 16 + pgvector
(see `tests/`). The Claude-powered parts (agent loop, reranker, LLM-judge evals) and the live job-board adapters
require an `ANTHROPIC_API_KEY` and network access. Not yet deployed.

## Quickstart (Docker)
```bash
cp .env.example .env            # add ANTHROPIC_API_KEY
docker compose up --build       # db + api (:8000) + ingest worker + UI (:8501)
docker compose exec api python -m scripts.seed_demo     # optional: demo data without network
docker compose exec api python -m app.ingest.pipeline   # or pull real jobs now
```
Open http://localhost:8501. API docs at http://localhost:8000/docs.

## Local dev
```bash
pip install -r requirements.txt -r requirements-dev.txt
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/jobs   # needs pgvector installed
pytest                           # unit tests; integration tests run if DATABASE_URL is reachable
EMBEDDING_BACKEND=hash pytest    # offline embeddings for CI (not semantic!)
```

## What's inside
| Area | Where | Notes |
|---|---|---|
| Schema (8 tables, HNSW/GIN/partial indexes) | `sql/schema.sql` | tsvector is a generated column; `content_hash` drives incremental embedding |
| Non-trivial SQL | `sql/queries.sql` | window functions, DISTINCT ON, pure-SQL RRF hybrid search |
| Ingestion | `app/ingest/` | per-source failure isolation, cross-source dedupe, expiry only for sources fetched OK |
| Hybrid retrieval | `app/retrieval.py`, `app/fusion.py` | OR-joined tsquery + cosine kNN → reciprocal rank fusion |
| Reranker | `app/rerank.py` | LLM scores top-50 → top-10; falls back to retrieval order on failure |
| Personalisation | `app/personalization.py` | skill/company affinity from save/click/dismiss, seniority + skill match, dismissed jobs hidden |
| Agent | `app/agent.py` | tools: `search_jobs`, `get_job_details`, `save_job`, `dismiss_job`, `update_preferences`, `compare_jobs` |
| Structured outputs | `app/schemas.py` | tool inputs validated by Pydantic; validation errors are fed back so the model self-corrects |
| Memory | `app/memory.py` | short-term: last 20 messages; long-term: JSONB preferences loaded into the system prompt |
| Evals | `evals/` | retrieval (nDCG/recall/MRR), tool-call accuracy, LLM-judge groundedness |
| Ops | `app/main.py`, `Dockerfile`, `.github/` | JSON logs, rate limit, `/health`, retries (HTTP + SDK), CI with pgvector service |

## Evals
```bash
python -m app.ingest.pipeline                 # or scripts.seed_demo, then SNAPSHOT the DB (pg_dump)
python -m evals.build_golden_set              # pools candidates from all modes, LLM-grades them -> golden_set.jsonl
#  review/edit golden_set.jsonl by hand, and grow evals/queries.jsonl beyond the 20 starter queries
python -m evals.run_retrieval_eval            # keyword vs vector vs hybrid vs hybrid+rerank
python -m evals.run_agent_eval                # tool-call accuracy + groundedness
```
The evaluation harness is included and reports nDCG@10, Recall@10 and MRR for keyword-only, embedding-only, hybrid (RRF)
and hybrid + LLM rerank, plus tool-call accuracy and LLM-judge groundedness. Results are written to
`evals/results_retrieval.md` and `evals/results_agent.md`.

Caveats: pooled LLM labels are a bootstrap and favour the pooled systems slightly; the live index drifts, so
evaluate against a pinned snapshot.

## Design decisions / trade-offs
- **pgvector over a dedicated vector DB:** one system, transactional with the filters/joins I need, plenty fast for
  ~10^5-10^6 jobs; I'd revisit past that or if I needed heavy multi-tenant ANN.
- **Hard vs soft filters:** location/remote/salary/unpaid are hard SQL filters; seniority and skills are *soft* ranking
  signals because many postings don't state them and a hard filter silently drops good matches.
- **Stale listings:** every upsert bumps `last_seen_at`; after a fully successful fetch of a source, jobs it no longer
  returns are deactivated. A failed source never expires its jobs. A 14-day backstop catches removed sources.
- **Incremental embeddings:** `content_hash` comparison on upsert nulls the embedding only when content changed.
- **Hallucination control:** the prompt restricts claims to tool results with "not listed" for missing fields, tool
  outputs are compact and structured, and `run_agent_eval` measures groundedness with an LLM judge.
- **RRF over score blending:** BM25-style and cosine scores aren't comparable; ranks are.

## Known limitations / next steps
- Adzuna and the HN "Who is hiring" thread are not implemented yet (add adapters in `app/ingest/sources.py`).
- The embedding dimension (384) is fixed in the schema; changing models means migrating the column.
- Rate limiting is in-memory (use Redis for multiple replicas). No auth: `user_id` is a client-supplied anonymous id.
- Salary data is sparse and unit-inconsistent across boards; only RemoteOK supplies structured USD figures.
- Anonymous demo ids mean anyone can read another id's preferences if they know it; add real auth before real users.

## Deploy
Managed Postgres with pgvector (Neon/Supabase) + `fly deploy` (see `fly.toml`), or Railway with the Dockerfile. Run the
ingest worker as a scheduled machine/cron: `python -m app.ingest.pipeline`.