import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

SKILL_VOCAB = [
    "python", "java", "javascript", "typescript", "go", "golang", "rust", "c++", "c#", "ruby", "php", "kotlin",
    "swift", "scala", "sql", "postgresql", "postgres", "mysql", "mongodb", "redis", "kafka", "elasticsearch",
    "fastapi", "django", "flask", "node.js", "react", "next.js", "vue", "angular", "graphql", "rest",
    "docker", "kubernetes", "aws", "gcp", "azure", "terraform", "linux", "git", "ci/cd",
    "machine learning", "deep learning", "nlp", "llm", "pytorch", "tensorflow", "pandas", "spark",
    "airflow", "dbt", "rag", "embeddings", "data engineering", "devops", "android", "ios", "figma",
]
_SKILL_RE = {s: re.compile(r"(?<![\w+#])" + re.escape(s) + r"(?![\w+#])", re.I) for s in SKILL_VOCAB}


@dataclass
class RawJob:
    source: str
    external_id: str
    title: str
    company: str
    description: str = ""
    location: str = ""
    remote: bool = False
    url: Optional[str] = None
    posted_at: Optional[datetime] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    tags: list[str] = field(default_factory=list)


def strip_html(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<(br|/p|/li|/h\d)\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", html.unescape(text))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", text)).strip()


def infer_seniority(title: str) -> Optional[str]:
    t = title.lower()
    if re.search(r"\bintern(ship)?\b", t):
        return "intern"
    if re.search(r"\b(lead|principal|staff|head|director|manager|vp)\b", t):
        return "lead"
    if re.search(r"\b(senior|sr\.?)\b", t):
        return "senior"
    if re.search(r"\b(junior|jr\.?|entry|graduate|new grad|associate|sde[- ]?1|sde i)\b", t):
        return "junior"
    return None


def extract_skills(*texts: str) -> list[str]:
    blob = " ".join(texts)
    found = [s for s, rx in _SKILL_RE.items() if rx.search(blob)]
    return sorted(set(found))


def looks_remote(*texts: str) -> bool:
    return any(re.search(r"\b(remote|anywhere|work from home|wfh)\b", t or "", re.I) for t in texts)


def content_hash(title: str, company: str, location: str, description: str) -> str:
    return hashlib.sha256("\x1f".join([title, company, location, description]).encode()).hexdigest()


def dedupe_key(company: str, title: str, location: str) -> str:
    norm = lambda s: re.sub(r"\W+", " ", s.lower()).strip()
    return hashlib.sha1("|".join(map(norm, (company, title, location))).encode()).hexdigest()
