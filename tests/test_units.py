import pytest
from pydantic import ValidationError

from app.embeddings import _hash_embed
from app.fusion import reciprocal_rank_fusion
from app.ingest.normalize import dedupe_key, extract_skills, infer_seniority, strip_html
from app.personalization import score_job
from app.retrieval import _tsquery
from app.schemas import JobSearchArgs
from evals.metrics import mrr, ndcg_at_k, recall_at_k
from evals.run_agent_eval import filter_accuracy


def test_rrf_prefers_docs_in_both_lists():
    out = reciprocal_rank_fusion([[1, 2, 3], [3, 1, 4]])
    assert [i for i, _ in out][:2] == [1, 3]
    assert dict(out)[1] == pytest.approx(1 / 61 + 1 / 62)


def test_metrics():
    rel = {"a": 2, "b": 1}
    assert ndcg_at_k(["a", "b"], rel, 2) == pytest.approx(1.0)
    assert ndcg_at_k(["x", "y"], rel, 2) == 0.0
    assert ndcg_at_k(["b", "a"], rel, 2) < 1.0
    assert recall_at_k(["a", "x"], rel, 2) == 0.5
    assert recall_at_k(["a"], {}, 2) is None
    assert mrr(["x", "b"], rel) == 0.5


def test_normalize():
    assert infer_seniority("Backend Engineer Intern") == "intern"
    assert infer_seniority("Senior Backend Engineer") == "senior"
    assert infer_seniority("Junior Python Developer") == "junior"
    assert infer_seniority("Backend Engineer") is None
    assert extract_skills("We use Python, C++ and PostgreSQL on AWS") == ["aws", "c++", "postgresql", "python"]
    assert "go" not in extract_skills("We are going to grow")
    assert strip_html("&lt;p&gt;Hello &amp;amp; <b>world</b>&lt;/p&gt;").replace("\n", " ").split() == ["Hello", "&", "world"]
    assert dedupe_key("Acme", "SDE Intern", "Delhi") == dedupe_key("ACME ", "sde  intern", "delhi")


def test_tsquery_is_safe_and_or_joined():
    assert _tsquery("C++ backend (python)!") == "backend | python"
    assert _tsquery("!!!") == ""


def test_schema_validation():
    assert JobSearchArgs(query="x", seniority="intern").limit == 10
    with pytest.raises(ValidationError):
        JobSearchArgs(query="x", seniority="wizard")
    with pytest.raises(ValidationError):
        JobSearchArgs(query="x", limit=500)


def test_hash_embedding_normalised():
    v = _hash_embed("python backend", 384)
    assert len(v) == 384 and sum(x * x for x in v) == pytest.approx(1.0)


def test_personalization_boosts_affinity_and_penalises_seniority_mismatch():
    prof = {"skills": {"python": 4}, "companies": {}, "dismissed": set()}
    job = {"skills": ["python"], "seniority": "intern", "company": "A"}
    other = {"skills": ["java"], "seniority": "senior", "company": "B"}
    assert score_job(job, 0, 2, prof, {"python"}, "intern") > score_job(other, 0, 2, prof, {"python"}, "intern")


def test_filter_accuracy():
    exp = {"location": "Bangalore", "remote": True, "skills": ["python"]}
    assert filter_accuracy(exp, {"location": "Bangalore, India", "remote": True, "skills": ["Python", "sql"]}) == 1.0
    assert filter_accuracy(exp, {"remote": False}) == 0.0
