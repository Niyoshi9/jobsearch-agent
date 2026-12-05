"""Ingestion: fetch -> normalise -> dedupe -> upsert -> expire stale -> embed only new/changed jobs.

Run once:   python -m app.ingest.pipeline
Run loop:   python -m app.ingest.pipeline --every 21600
"""
import argparse
import logging
import time
from datetime import datetime, timezone

from .. import db
from ..embeddings import embed_documents
from .normalize import RawJob, content_hash, dedupe_key, extract_skills, infer_seniority
from .sources import all_fetchers

log = logging.getLogger("ingest")

UPSERT = """
INSERT INTO jobs (source, external_id, company_id, title, description, location, remote, seniority, skills,
                  salary_min, salary_max, url, posted_at, content_hash, dedupe_key, last_seen_at, is_active)
VALUES (%(source)s, %(external_id)s, %(company_id)s, %(title)s, %(description)s, %(location)s, %(remote)s,
        %(seniority)s, %(skills)s, %(salary_min)s, %(salary_max)s, %(url)s, %(posted_at)s,
        %(content_hash)s, %(dedupe_key)s, now(), TRUE)
ON CONFLICT (source, external_id) DO UPDATE SET
    company_id = EXCLUDED.company_id, title = EXCLUDED.title, description = EXCLUDED.description,
    location = EXCLUDED.location, remote = EXCLUDED.remote, seniority = EXCLUDED.seniority,
    skills = EXCLUDED.skills, salary_min = EXCLUDED.salary_min, salary_max = EXCLUDED.salary_max,
    url = EXCLUDED.url, posted_at = EXCLUDED.posted_at, dedupe_key = EXCLUDED.dedupe_key,
    last_seen_at = now(), is_active = TRUE,
    -- keep the existing embedding unless the content actually changed
    embedding = CASE WHEN jobs.content_hash = EXCLUDED.content_hash THEN jobs.embedding ELSE NULL END,
    content_hash = EXCLUDED.content_hash
RETURNING (xmax = 0) AS inserted
"""


def ingest_jobs(label: str, raws: list[RawJob]) -> dict:
    stats = {"seen": 0, "inserted": 0, "updated": 0, "dup_skipped": 0}
    seen_keys: set[str] = set()
    with db.conn() as c, c.cursor() as cur:
        for r in raws:
            if not r.title or not r.external_id:
                continue
            key = dedupe_key(r.company, r.title, r.location)
            if key in seen_keys:
                stats["dup_skipped"] += 1
                continue
            seen_keys.add(key)
            # same job already active from a *different* source (cross-posting)?
            cur.execute("SELECT 1 FROM jobs WHERE dedupe_key = %s AND source <> %s AND is_active LIMIT 1", (key, label))
            if cur.fetchone():
                stats["dup_skipped"] += 1
                continue
            cur.execute("INSERT INTO companies (name) VALUES (%s) ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name "
                        "RETURNING id", (r.company[:200],))
            company_id = cur.fetchone()["id"]
            skills = extract_skills(r.title, r.description, " ".join(r.tags))
            cur.execute(UPSERT, dict(
                source=label, external_id=r.external_id, company_id=company_id, title=r.title[:300],
                description=r.description[:20000], location=r.location[:300], remote=r.remote,
                seniority=infer_seniority(r.title), skills=skills, salary_min=r.salary_min,
                salary_max=r.salary_max, url=r.url, posted_at=r.posted_at,
                content_hash=content_hash(r.title, r.company, r.location, r.description), dedupe_key=key))
            stats["seen"] += 1
            stats["inserted" if cur.fetchone()["inserted"] else "updated"] += 1
        c.commit()
    return stats


def expire_stale(labels: list[str], run_start: datetime) -> int:
    """Deactivate jobs that vanished from a source we fetched successfully this run,
    plus anything unseen for 14 days (covers sources that were removed entirely)."""
    with db.conn() as c, c.cursor() as cur:
        cur.execute("UPDATE jobs SET is_active = FALSE WHERE is_active AND "
                    "((source = ANY(%s) AND last_seen_at < %s) OR last_seen_at < now() - interval '14 days')",
                    (labels, run_start))
        n = cur.rowcount
        c.commit()
    return n


def embed_pending(batch_size: int = 64) -> int:
    total = 0
    while True:
        with db.conn() as c, c.cursor() as cur:
            cur.execute("SELECT j.id, j.title, j.location, j.skills, j.description, co.name AS company "
                        "FROM jobs j LEFT JOIN companies co ON co.id = j.company_id "
                        "WHERE j.embedding IS NULL AND j.is_active ORDER BY j.id LIMIT %s", (batch_size,))
            rows = cur.fetchall()
            if not rows:
                return total
            texts = [f"{r['title']} at {r['company']}. {r['location']}. Skills: {', '.join(r['skills'])}. "
                     f"{r['description'][:2000]}" for r in rows]
            vecs = embed_documents(texts)
            cur.executemany("UPDATE jobs SET embedding = %s WHERE id = %s", [(v, r["id"]) for v, r in zip(vecs, rows)])
            c.commit()
            total += len(rows)


def run() -> dict:
    db.init_db()
    run_start = datetime.now(timezone.utc)
    ok_labels, summary = [], {}
    for label, fetch in all_fetchers():
        try:
            raws = fetch()
            summary[label] = ingest_jobs(label, raws)
            ok_labels.append(label)
            log.info("%s: %s", label, summary[label])
        except Exception as e:  # noqa: BLE001  one flaky source must not kill the run
            log.error("%s failed: %s", label, e)
            summary[label] = {"error": str(e)}
    summary["_expired"] = expire_stale(ok_labels, run_start)
    summary["_embedded"] = embed_pending()
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=0, help="loop forever, sleeping N seconds between runs")
    a = ap.parse_args()
    while True:
        log.info("run complete: %s", run())
        if not a.every:
            break
        time.sleep(a.every)
