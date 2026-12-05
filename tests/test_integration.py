"""Needs Postgres+pgvector. Skipped automatically if DATABASE_URL is not reachable.
Run with: EMBEDDING_BACKEND=hash DATABASE_URL=... pytest tests/test_integration.py"""
import os

import pytest

psycopg = pytest.importorskip("psycopg")
URL = os.getenv("DATABASE_URL")
if not URL:
    pytest.skip("DATABASE_URL not set", allow_module_level=True)
try:
    psycopg.connect(URL, connect_timeout=2).close()
except Exception:
    pytest.skip("database unreachable", allow_module_level=True)

from app import db  # noqa: E402
from app.ingest.normalize import RawJob  # noqa: E402
from app.ingest.pipeline import embed_pending, expire_stale, ingest_jobs  # noqa: E402
from app.retrieval import search  # noqa: E402
from app.schemas import JobSearchArgs  # noqa: E402
from datetime import datetime, timezone  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def seeded():
    db.init_db()
    with db.conn() as c:
        c.execute("TRUNCATE jobs, companies RESTART IDENTITY CASCADE"); c.commit()
    from scripts.seed_demo import J
    raws = [RawJob("demo", str(i), t, co, d, loc, rem) for i, (t, co, loc, rem, d) in enumerate(J, 1)]
    ingest_jobs("demo", raws)
    embed_pending()


def titles(**kw):
    mode = kw.pop("mode", "hybrid")
    return [j["title"] for j in search(JobSearchArgs(**kw), mode=mode)]


def test_all_modes_return_results():
    for m in ("keyword", "vector", "hybrid"):
        assert titles(query="python backend intern", mode=m)


def test_hard_filters():
    res = search(JobSearchArgs(query="backend python", remote=True, location="India", exclude_unpaid=True), mode="hybrid")
    assert res and all(j["remote"] for j in res)
    assert not any("Unpaid" in j["title"] for j in res)


def test_reingest_is_idempotent_and_keeps_embeddings():
    from scripts.seed_demo import J
    raws = [RawJob("demo", str(i), t, co, d, loc, rem) for i, (t, co, loc, rem, d) in enumerate(J, 1)]
    stats = ingest_jobs("demo", raws)
    assert stats["inserted"] == 0
    assert embed_pending() == 0  # nothing changed => nothing re-embedded


def test_changed_job_is_reembedded_and_missing_job_expires():
    from scripts.seed_demo import J
    start = datetime.now(timezone.utc)
    raws = [RawJob("demo", str(i), t, co, d + (" Now with Rust." if i == 1 else ""), loc, rem)
            for i, (t, co, loc, rem, d) in enumerate(J[:-1], 1)]  # drop the last job
    ingest_jobs("demo", raws)
    assert embed_pending() == 1
    assert expire_stale(["demo"], start) == 1
