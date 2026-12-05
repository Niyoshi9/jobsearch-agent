"""Build evals/golden_set.jsonl by POOLING candidates from every retrieval mode and grading them with an LLM.

  python -m evals.build_golden_set

Grades: 0 = irrelevant, 1 = relevant, 2 = ideal. IMPORTANT: review/edit the output by hand for the queries you
care about. Pooled LLM labels are a bootstrap, not ground truth; pooling also slightly favours the systems that
contributed candidates. Snapshot your DB (pg_dump) so labels stay valid as the live index changes.
"""
import json
from pathlib import Path

from app.config import settings
from app.llm import force_tool
from app.retrieval import candidate_ids, fetch_jobs
from app.schemas import JobSearchArgs

SCHEMA = {"type": "object", "properties": {"grades": {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "integer"}, "grade": {"type": "integer", "minimum": 0, "maximum": 2}}, "required": ["id", "grade"]}}},
    "required": ["grades"]}
SYSTEM = ("You are a strict relevance judge for job search. Grade each job for the query: 2 = ideal match "
          "(role, skills, seniority, location all fit), 1 = acceptable/partial match, 0 = not relevant.")


def main(pool_depth: int = 20):
    here = Path(__file__).parent
    out = []
    for line in (here / "queries.jsonl").read_text().splitlines():
        q = json.loads(line)
        args = JobSearchArgs(query=q["query"], **q["filters"])
        ids = list(dict.fromkeys(i for m in ("keyword", "vector", "hybrid") for i in candidate_ids(args, m, pool_depth)))
        jobs = fetch_jobs(ids)
        if not jobs:
            continue
        txt = "\n".join(f"[{j['id']}] {j['title']} | {j['company']} | {j['location']} | {j['description'][:300]!r}" for j in jobs)
        res = force_tool(settings.llm_model, SYSTEM, f"Query: {q['query']}\n\nJobs:\n{txt}", "grade_jobs", SCHEMA)
        key = {j["id"]: f"{j['source']}:{j['external_id']}" for j in jobs}
        rel = {key[g["id"]]: g["grade"] for g in res["grades"] if g["id"] in key and g["grade"] > 0}
        out.append({**q, "relevance": rel})
        print(f"{q['query'][:60]!r}: {len(rel)} relevant / {len(jobs)} pooled")
    (here / "golden_set.jsonl").write_text("\n".join(json.dumps(r) for r in out) + "\n")


if __name__ == "__main__":
    main()
