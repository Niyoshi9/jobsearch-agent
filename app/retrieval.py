"""Hybrid retrieval: Postgres full-text + pgvector, merged with RRF, then optional rerank/personalisation."""
import re
from typing import Optional

import numpy as np

from . import db
from .embeddings import embed_query
from .fusion import reciprocal_rank_fusion
from .schemas import JobSearchArgs

COLS = ("j.id, j.source, j.external_id, j.title, c.name AS company, j.location, j.remote, j.seniority, "
        "j.skills, j.salary_min, j.salary_max, j.url, j.posted_at, j.description")


def _where(a: JobSearchArgs) -> tuple[str, dict]:
    """Hard filters only. Seniority and skills are SOFT signals (applied in ranking) because many
    postings don't state them and a hard filter would silently drop good matches."""
    cl, p = ["j.is_active"], {}
    if a.remote is not None:
        cl.append("j.remote = %(remote)s"); p["remote"] = a.remote
    if a.location:
        cl.append("(j.location ILIKE %(loc)s OR j.location ~* 'worldwide|anywhere|global')")
        p["loc"] = f"%{a.location}%"
    if a.min_salary_usd:
        cl.append("(j.salary_max IS NULL OR j.salary_max >= %(minsal)s)"); p["minsal"] = a.min_salary_usd
    if a.exclude_unpaid:
        cl.append("NOT (j.title ~* 'unpaid|volunteer' OR j.description ~* 'unpaid|volunteer')")
    return " AND ".join(cl), p


def _tsquery(text: str) -> str:
    words = list(dict.fromkeys(re.findall(r"[A-Za-z0-9_]{2,}", text.lower())))
    return " | ".join(words)


def _query_text(a: JobSearchArgs) -> str:
    return " ".join([a.query] + a.skills)


def keyword_ids(a: JobSearchArgs, n: int = 50) -> list[int]:
    tsq = _tsquery(_query_text(a))
    if not tsq:
        return []
    where, p = _where(a)
    sql = (f"SELECT j.id FROM jobs j, to_tsquery('english', %(tsq)s) q WHERE {where} AND j.tsv @@ q "
           f"ORDER BY ts_rank_cd(j.tsv, q) DESC LIMIT %(n)s")
    with db.conn() as c:
        return [r["id"] for r in c.execute(sql, {**p, "tsq": tsq, "n": n}).fetchall()]


def vector_ids(a: JobSearchArgs, n: int = 50) -> list[int]:
    where, p = _where(a)
    qv = np.array(embed_query(_query_text(a)))
    sql = (f"SELECT j.id FROM jobs j WHERE {where} AND j.embedding IS NOT NULL "
           f"ORDER BY j.embedding <=> %(qv)s LIMIT %(n)s")
    with db.conn() as c:
        return [r["id"] for r in c.execute(sql, {**p, "qv": qv, "n": n}).fetchall()]


def fetch_jobs(ids: list[int]) -> list[dict]:
    if not ids:
        return []
    with db.conn() as c:
        rows = c.execute(f"SELECT {COLS} FROM jobs j LEFT JOIN companies c ON c.id = j.company_id "
                         f"WHERE j.id = ANY(%s)", (ids,)).fetchall()
    by_id = {r["id"]: r for r in rows}
    return [by_id[i] for i in ids if i in by_id]


def candidate_ids(a: JobSearchArgs, mode: str, n: int = 50) -> list[int]:
    if mode == "keyword":
        return keyword_ids(a, n)
    if mode == "vector":
        return vector_ids(a, n)
    fused = reciprocal_rank_fusion([keyword_ids(a, n), vector_ids(a, n)])
    return [i for i, _ in fused[:n]]


def search(a: JobSearchArgs, mode: str = "hybrid_rerank", user_id: Optional[str] = None,
           prefs: Optional[dict] = None, k: Optional[int] = None, n_candidates: int = 50) -> list[dict]:
    """mode: keyword | vector | hybrid | hybrid_rerank. If user_id is given, personalisation is applied."""
    k = k or a.limit
    base_mode = "hybrid" if mode.startswith("hybrid") else mode
    jobs = fetch_jobs(candidate_ids(a, base_mode, n_candidates))
    if mode == "hybrid_rerank":
        from .rerank import rerank
        jobs = rerank(a, jobs, top_k=max(k, 10) if user_id else k)
    if user_id:
        from .personalization import personalize
        jobs = personalize(jobs, a, user_id, prefs or {})
    return jobs[:k]
