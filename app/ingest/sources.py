"""Public job-board adapters. Each returns list[RawJob]; failures are isolated per source."""
import logging
import time
from datetime import datetime, timezone
from typing import Callable, Optional

import httpx

from ..config import settings
from .normalize import RawJob, looks_remote, strip_html

log = logging.getLogger("ingest.sources")
HEADERS = {"User-Agent": "jobsearch-agent/0.1 (portfolio project)"}


def get_json(url: str, params: Optional[dict] = None, retries: int = 3):
    for attempt in range(retries):
        try:
            r = httpx.get(url, params=params, headers=HEADERS, timeout=30, follow_redirects=True)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            if attempt == retries - 1:
                raise
            wait = 2 ** attempt
            log.warning("GET %s failed (%s); retry in %ss", url, e, wait)
            time.sleep(wait)


def _dt(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=timezone.utc)
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def remotive() -> list[RawJob]:
    data = get_json("https://remotive.com/api/remote-jobs")
    return [RawJob("remotive", str(j["id"]), j["title"], j["company_name"], strip_html(j.get("description", "")),
                   j.get("candidate_required_location") or "Worldwide", True, j.get("url"),
                   _dt(j.get("publication_date")), tags=j.get("tags") or [])
            for j in data.get("jobs", [])]


def remoteok() -> list[RawJob]:
    data = get_json("https://remoteok.com/api")
    out = []
    for j in data:
        if not isinstance(j, dict) or "id" not in j:  # first element is a legal notice
            continue
        out.append(RawJob("remoteok", str(j["id"]), j.get("position", ""), j.get("company", "Unknown"),
                          strip_html(j.get("description", "")), j.get("location") or "Worldwide", True,
                          j.get("url"), _dt(j.get("date")), j.get("salary_min") or None,
                          j.get("salary_max") or None, j.get("tags") or []))
    return out


def greenhouse(board: str) -> list[RawJob]:
    data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", {"content": "true"})
    out = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        out.append(RawJob(f"greenhouse:{board}", str(j["id"]), j["title"], j.get("company_name") or board.title(),
                          strip_html(j.get("content", "")), loc, looks_remote(loc),
                          j.get("absolute_url"), _dt(j.get("updated_at"))))
    return out


def lever(company: str) -> list[RawJob]:
    data = get_json(f"https://api.lever.co/v0/postings/{company}", {"mode": "json"})
    out = []
    for j in data:
        loc = (j.get("categories") or {}).get("location", "") or ""
        out.append(RawJob(f"lever:{company}", j["id"], j["text"], company.title(),
                          j.get("descriptionPlain") or strip_html(j.get("description", "")), loc,
                          j.get("workplaceType") == "remote" or looks_remote(loc),
                          j.get("hostedUrl"), _dt(j.get("createdAt"))))
    return out


def ashby(board: str) -> list[RawJob]:
    data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
    out = []
    for j in data.get("jobs", []):
        loc = j.get("location") or ""
        out.append(RawJob(f"ashby:{board}", j["id"], j["title"], board.title(),
                          j.get("descriptionPlain") or strip_html(j.get("descriptionHtml", "")), loc,
                          bool(j.get("isRemote")) or looks_remote(loc), j.get("jobUrl"), _dt(j.get("publishedAt"))))
    return out


def all_fetchers() -> list[tuple[str, Callable[[], list[RawJob]]]]:
    f: list[tuple[str, Callable[[], list[RawJob]]]] = [("remotive", remotive), ("remoteok", remoteok)]
    f += [(f"greenhouse:{b}", lambda b=b: greenhouse(b)) for b in settings.greenhouse_boards]
    f += [(f"lever:{c}", lambda c=c: lever(c)) for c in settings.lever_companies]
    f += [(f"ashby:{b}", lambda b=b: ashby(b)) for b in settings.ashby_boards]
    return f
