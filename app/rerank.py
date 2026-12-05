import logging

from .config import settings
from .llm import force_tool
from .schemas import JobSearchArgs

log = logging.getLogger("rerank")

SCHEMA = {"type": "object", "properties": {"ranking": {"type": "array", "items": {
    "type": "object", "properties": {"id": {"type": "integer"}, "score": {"type": "integer", "minimum": 0, "maximum": 10}},
    "required": ["id", "score"]}}}, "required": ["ranking"]}

SYSTEM = ("You rank job postings for relevance to a candidate's request. Score 0-10: 10 = fits the role, skills, "
          "seniority and location perfectly; 0 = irrelevant. Be strict about seniority (an intern/0-1 year request "
          "should not rank senior roles highly). Score every job given.")


def rerank(a: JobSearchArgs, jobs: list[dict], top_k: int = 10) -> list[dict]:
    """LLM reranker: top-N candidates -> top_k. Falls back to the input order on any failure."""
    if len(jobs) <= 1:
        return jobs[:top_k]
    lines = [f"[{j['id']}] {j['title']} | {j['company']} | {j['location']} | seniority={j['seniority']} | "
             f"skills={','.join(j['skills'])} | {j['description'][:250]!r}" for j in jobs]
    req = a.model_dump_json(exclude={"limit"})
    try:
        out = force_tool(settings.rerank_model, SYSTEM, f"Request: {req}\n\nJobs:\n" + "\n".join(lines),
                         "rank_jobs", SCHEMA, "Return a relevance score for each job id.", max_tokens=3000)
        score = {int(r["id"]): r["score"] for r in out["ranking"]}
        order = {j["id"]: i for i, j in enumerate(jobs)}  # stable tie-break = retrieval order
        ranked = sorted(jobs, key=lambda j: (-score.get(j["id"], 0), order[j["id"]]))
        return ranked[:top_k]
    except Exception as e:  # noqa: BLE001
        log.warning("rerank failed, using retrieval order: %s", e)
        return jobs[:top_k]
