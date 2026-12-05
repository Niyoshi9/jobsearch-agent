import math

from . import db

SKILL_AFF = """
SELECT lower(s) AS k, sum(CASE f.event_type WHEN 'save' THEN 2 WHEN 'click' THEN 1 WHEN 'dismiss' THEN -2 ELSE 0 END) AS w
FROM feedback_events f JOIN jobs j ON j.id = f.job_id, unnest(j.skills) AS s
WHERE f.user_id = %s GROUP BY lower(s)"""
COMPANY_AFF = """
SELECT c.name AS k, sum(CASE f.event_type WHEN 'save' THEN 2 WHEN 'click' THEN 1 WHEN 'dismiss' THEN -2 ELSE 0 END) AS w
FROM feedback_events f JOIN jobs j ON j.id = f.job_id JOIN companies c ON c.id = j.company_id
WHERE f.user_id = %s GROUP BY c.name"""
DISMISSED = "SELECT DISTINCT job_id FROM feedback_events WHERE user_id = %s AND event_type = 'dismiss'"


def load_profile(user_id: str) -> dict:
    with db.conn() as c:
        return {
            "skills": {r["k"]: r["w"] for r in c.execute(SKILL_AFF, (user_id,)).fetchall()},
            "companies": {r["k"]: r["w"] for r in c.execute(COMPANY_AFF, (user_id,)).fetchall()},
            "dismissed": {r["job_id"] for r in c.execute(DISMISSED, (user_id,)).fetchall()},
        }


def score_job(job: dict, rank: int, n: int, profile: dict, want_skills: set[str], want_seniority) -> float:
    base = 1 - rank / max(n, 1)  # position from the reranker/RRF
    jskills = {s.lower() for s in job["skills"]}
    overlap = len(want_skills & jskills) / len(want_skills) if want_skills else 0.0
    sen = 0 if not want_seniority or not job["seniority"] else (1 if job["seniority"] == want_seniority else -1)
    skill_aff = math.tanh(sum(profile["skills"].get(s, 0) for s in jskills) / 4)
    comp_aff = math.tanh(profile["companies"].get(job["company"], 0) / 2)
    return base + 0.25 * overlap + 0.15 * sen + 0.20 * skill_aff + 0.10 * comp_aff


def personalize(jobs: list[dict], a, user_id: str, prefs: dict) -> list[dict]:
    profile = load_profile(user_id)
    want = {s.lower() for s in (a.skills or prefs.get("skills") or [])}
    sen = a.seniority or prefs.get("seniority")
    jobs = [j for j in jobs if j["id"] not in profile["dismissed"]]
    scored = [(score_job(j, i, len(jobs), profile, want, sen), j) for i, j in enumerate(jobs)]
    return [j for _, j in sorted(scored, key=lambda t: t[0], reverse=True)]
