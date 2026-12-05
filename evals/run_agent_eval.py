"""Agent evals: tool-call accuracy (did the LLM parse the query into the right filters?) and
groundedness (LLM-as-judge: does the answer only claim facts present in the tool results?).

  python -m evals.run_agent_eval [--limit 20]
"""
import argparse
import json
import uuid
from pathlib import Path
from statistics import mean

from app.agent import run_turn
from app.config import settings
from app.llm import force_tool

JUDGE_SCHEMA = {"type": "object", "properties": {
    "score": {"type": "integer", "minimum": 1, "maximum": 5,
              "description": "5 = every claim supported by the job data; 1 = mostly fabricated"},
    "unsupported_claims": {"type": "array", "items": {"type": "string"}}}, "required": ["score", "unsupported_claims"]}
JUDGE_SYSTEM = ("You audit a job-search assistant for hallucinations. Given the TOOL DATA and the ASSISTANT ANSWER, "
                "list every factual claim about a job (salary, location, skills, requirements, benefits, company) that "
                "is not supported by the tool data. 'Not listed' statements are fine. Then score 1-5.")


def filter_accuracy(expected: dict, actual: dict) -> float:
    checks = []
    for key, want in expected.items():
        got = actual.get(key)
        if key == "location":
            checks.append(bool(got) and want.lower() in str(got).lower())
        elif key == "skills":
            checks.append({s.lower() for s in want} <= {s.lower() for s in (got or [])})
        else:
            checks.append(got == want)
    return mean(checks) if checks else 1.0


def main(limit: int):
    here = Path(__file__).parent
    qs = [json.loads(l) for l in (here / "queries.jsonl").read_text().splitlines() if l.strip()][:limit]
    tool_acc, ground = [], []
    for q in qs:
        out = run_turn(f"eval-{uuid.uuid4().hex[:8]}", q["query"])
        searches = [t for t in out["trace"] if t["name"] == "search_jobs"]
        tool_acc.append(filter_accuracy(q["filters"], searches[0]["input"]) if searches else 0.0)
        data = json.dumps([t["output"] for t in searches], default=str)[:12000]
        if searches:
            j = force_tool(settings.llm_model, JUDGE_SYSTEM,
                           f"TOOL DATA:\n{data}\n\nASSISTANT ANSWER:\n{out['answer']}", "judge", JUDGE_SCHEMA)
            ground.append(j["score"])
            print(f"{q['query'][:50]!r}: tool_acc={tool_acc[-1]:.2f} grounded={j['score']}/5 {j['unsupported_claims'][:2]}")
    md = (f"| Metric | Score |\n|---|---|\n| Tool-call filter accuracy | {mean(tool_acc):.3f} |\n"
          f"| Groundedness (1-5, LLM judge) | {mean(ground) if ground else float('nan'):.2f} |\n")
    (here / "results_agent.md").write_text(md)
    print("\n" + md)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    main(ap.parse_args().limit)
