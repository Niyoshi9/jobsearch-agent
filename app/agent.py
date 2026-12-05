"""Tool-using job search agent with short-term (conversation) and long-term (DB preferences) memory."""
import json
import logging

from pydantic import ValidationError

from . import db, memory
from .config import settings
from .llm import client
from .retrieval import fetch_jobs, search
from .schemas import JobSearchArgs, PreferencesPatch

log = logging.getLogger("agent")
MAX_STEPS = 6

SYSTEM = """You are a job-search assistant helping people find roles from a live jobs database.

Rules:
- For any request to find jobs, call search_jobs with structured filters parsed from the user's words. Use
  'intern' for internships, 'junior' for 0-2 years of experience. Merge in the user's saved preferences when
  they do not contradict the request.
- When the user states a durable preference ("I only want remote", "I know Python and SQL"), call
  update_preferences (send full lists, not deltas).
- ONLY state facts that appear in tool results. If salary, location, or any detail is not in the data, say it
  is not listed. Never invent companies, salaries, requirements, or benefits.
- For each recommended job give: title, company, location/remote, link, and one or two lines on WHY it fits,
  referring to the user's criteria. Mention the job id so the user can say "save 12" or "compare 12 and 15".
- If nothing matches, say so, relax ONE filter (e.g. drop location), and tell the user you did.
- Keep answers concise.

Saved preferences for this user: {prefs}
"""

TOOLS = [
    {"name": "search_jobs", "description": "Search the live jobs index (hybrid keyword+semantic, reranked, personalised).",
     "input_schema": JobSearchArgs.model_json_schema()},
    {"name": "get_job_details", "description": "Get the full posting text for one job id.",
     "input_schema": {"type": "object", "properties": {"job_id": {"type": "integer"}}, "required": ["job_id"]}},
    {"name": "save_job", "description": "Save a job for the user (strong positive signal).",
     "input_schema": {"type": "object", "properties": {"job_id": {"type": "integer"}}, "required": ["job_id"]}},
    {"name": "dismiss_job", "description": "User is not interested in this job (hide and down-rank similar).",
     "input_schema": {"type": "object", "properties": {"job_id": {"type": "integer"}}, "required": ["job_id"]}},
    {"name": "update_preferences", "description": "Store durable user preferences for future sessions.",
     "input_schema": PreferencesPatch.model_json_schema()},
    {"name": "compare_jobs", "description": "Side-by-side comparison data for 2-4 job ids.",
     "input_schema": {"type": "object", "properties": {"job_ids": {"type": "array", "items": {"type": "integer"},
                      "minItems": 2, "maxItems": 4}}, "required": ["job_ids"]}},
]


def compact(j: dict, chars: int = 500) -> dict:
    sal = None
    if j.get("salary_min") or j.get("salary_max"):
        sal = f"{j.get('salary_min') or '?'}-{j.get('salary_max') or '?'} USD/yr"
    return {"id": j["id"], "title": j["title"], "company": j["company"], "location": j["location"] or "not listed",
            "remote": j["remote"], "seniority": j["seniority"] or "not listed", "skills": j["skills"],
            "salary": sal or "not listed", "url": j["url"], "excerpt": j["description"][:chars]}


def _record(user_id: str, job_id: int, event: str) -> None:
    with db.conn() as c:
        c.execute("INSERT INTO feedback_events (user_id, job_id, event_type) VALUES (%s, %s, %s)", (user_id, job_id, event))
        if event == "save":
            c.execute("INSERT INTO saved_jobs (user_id, job_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", (user_id, job_id))
        c.commit()


def run_tool(name: str, inp: dict, user_id: str, shown: list[dict]) -> dict:
    if name == "search_jobs":
        args = JobSearchArgs.model_validate(inp)
        jobs = search(args, mode="hybrid_rerank", user_id=user_id, prefs=memory.get_prefs(user_id))
        out = [compact(j) for j in jobs]
        shown[:] = out
        for j in out:
            _record(user_id, j["id"], "impression")
        return {"count": len(out), "jobs": out}
    if name == "get_job_details":
        jobs = fetch_jobs([int(inp["job_id"])])
        if not jobs:
            return {"error": "job not found"}
        _record(user_id, jobs[0]["id"], "click")
        return compact(jobs[0], chars=4000)
    if name in ("save_job", "dismiss_job"):
        if not fetch_jobs([int(inp["job_id"])]):
            return {"error": "job not found"}
        _record(user_id, int(inp["job_id"]), "save" if name == "save_job" else "dismiss")
        return {"ok": True}
    if name == "update_preferences":
        return {"preferences": memory.update_prefs(user_id, PreferencesPatch.model_validate(inp))}
    if name == "compare_jobs":
        return {"jobs": [compact(j, chars=800) for j in fetch_jobs([int(i) for i in inp["job_ids"]])]}
    return {"error": f"unknown tool {name}"}


def run_turn(user_id: str, message: str, conversation_id: str | None = None) -> dict:
    conv = memory.start_or_get_conversation(user_id, conversation_id)
    system = SYSTEM.format(prefs=memory.prefs_for_prompt(memory.get_prefs(user_id)))
    messages = memory.load_history(conv) + [{"role": "user", "content": message}]
    shown: list[dict] = []
    trace: list[dict] = []
    answer = ""
    for _ in range(MAX_STEPS):
        resp = client().messages.create(model=settings.llm_model, max_tokens=1500, system=system,
                                        tools=TOOLS, messages=messages)
        if resp.stop_reason != "tool_use":
            answer = "".join(b.text for b in resp.content if b.type == "text").strip()
            break
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            try:
                out, err = run_tool(b.name, b.input, user_id, shown), False
            except ValidationError as e:  # bad structured args: let the model self-correct
                out, err = {"error": "invalid arguments", "details": json.loads(e.json())}, True
            except Exception as e:  # noqa: BLE001
                log.exception("tool %s failed", b.name)
                out, err = {"error": str(e)}, True
            trace.append({"name": b.name, "input": b.input, "output": out, "error": err})
            results.append({"type": "tool_result", "tool_use_id": b.id, "is_error": err,
                            "content": json.dumps(out, default=str)})
        messages.append({"role": "user", "content": results})
    else:
        answer = "Sorry, I couldn't finish that request. Could you rephrase it?"
    memory.save_messages(conv, message, answer, [{"name": t["name"], "input": t["input"]} for t in trace])
    return {"conversation_id": conv, "answer": answer, "jobs": shown,
            "tool_calls": [{"name": t["name"], "input": t["input"]} for t in trace], "trace": trace}
