"""Compare keyword vs vector vs hybrid vs hybrid+rerank.  python -m evals.run_retrieval_eval [--k 10]"""
import argparse
import json
from pathlib import Path
from statistics import mean

from app.retrieval import search
from app.schemas import JobSearchArgs
from evals.metrics import mrr, ndcg_at_k, recall_at_k

MODES = ["keyword", "vector", "hybrid", "hybrid_rerank"]


def main(k: int):
    here = Path(__file__).parent
    golden = [json.loads(l) for l in (here / "golden_set.jsonl").read_text().splitlines() if l.strip()]
    golden = [g for g in golden if g["relevance"]]
    rows = []
    for mode in MODES:
        nd, rc, mr = [], [], []
        for g in golden:
            args = JobSearchArgs(query=g["query"], **g["filters"])
            ranked = [f"{j['source']}:{j['external_id']}" for j in search(args, mode=mode, k=k)]
            nd.append(ndcg_at_k(ranked, g["relevance"], k))
            rc.append(recall_at_k(ranked, g["relevance"], k))
            mr.append(mrr(ranked, g["relevance"]))
        rows.append((mode, mean(nd), mean(r for r in rc if r is not None), mean(mr)))
    table = [f"| Method | nDCG@{k} | Recall@{k} | MRR |", "|---|---|---|---|"]
    table += [f"| {m} | {n:.3f} | {r:.3f} | {x:.3f} |" for m, n, r, x in rows]
    md = f"Queries: {len(golden)}\n\n" + "\n".join(table)
    (here / "results_retrieval.md").write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=10)
    main(ap.parse_args().k)
