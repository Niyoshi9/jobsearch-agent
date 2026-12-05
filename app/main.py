import json
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request

from . import agent, db
from .config import settings
from .retrieval import search
from .schemas import ChatIn, FeedbackIn, JobSearchArgs


class JsonFormatter(logging.Formatter):
    def format(self, r: logging.LogRecord) -> str:
        return json.dumps({"ts": self.formatTime(r), "level": r.levelname, "logger": r.name, "msg": r.getMessage()})


h = logging.StreamHandler()
h.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[h])
log = logging.getLogger("api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    db.pool()
    yield


app = FastAPI(title="Job Search Agent", lifespan=lifespan)
_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    """Sliding-window limiter (in-memory, per client IP). Use Redis if you run >1 replica."""
    key = request.client.host if request.client else "anon"
    now, q = time.time(), _hits[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.rate_limit_per_minute:
        raise HTTPException(429, "Too many requests, slow down.")
    q.append(now)


@app.middleware("http")
async def access_log(request: Request, call_next):
    t = time.time()
    resp = await call_next(request)
    log.info("%s %s -> %s (%.0f ms)", request.method, request.url.path, resp.status_code, (time.time() - t) * 1000)
    return resp


@app.get("/health")
def health():
    with db.conn() as c:
        n = c.execute("SELECT count(*) AS n FROM jobs WHERE is_active").fetchone()["n"]
    return {"status": "ok", "active_jobs": n}


@app.post("/chat", dependencies=[Depends(rate_limit)])
def chat(body: ChatIn):
    try:
        out = agent.run_turn(body.user_id, body.message, body.conversation_id)
    except Exception:  # noqa: BLE001
        log.exception("chat failed")
        raise HTTPException(502, "The assistant is temporarily unavailable.")
    out.pop("trace", None)
    return out


@app.post("/feedback", dependencies=[Depends(rate_limit)])
def feedback(body: FeedbackIn):
    from .memory import ensure_user
    ensure_user(body.user_id)
    agent._record(body.user_id, body.job_id, body.event_type)
    return {"ok": True}


@app.get("/search", dependencies=[Depends(rate_limit)])
def search_endpoint(q: str, mode: str = "hybrid", location: Optional[str] = None,
                    remote: Optional[bool] = None, limit: int = 10):
    if mode not in {"keyword", "vector", "hybrid", "hybrid_rerank"}:
        raise HTTPException(400, "mode must be keyword|vector|hybrid|hybrid_rerank")
    jobs = search(JobSearchArgs(query=q, location=location, remote=remote, limit=limit), mode=mode)
    return [{k: v for k, v in j.items() if k != "description"} for j in jobs]


@app.post("/admin/ingest")
def admin_ingest(x_admin_token: str = Header(default="")):
    if x_admin_token != settings.admin_token:
        raise HTTPException(401, "bad token")
    from .ingest.pipeline import run
    return run()
