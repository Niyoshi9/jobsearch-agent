import math
from typing import Optional


def dcg(grades: list[int]) -> float:
    return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grades))


def ndcg_at_k(ranked: list[str], rel: dict[str, int], k: int) -> float:
    ideal = dcg(sorted(rel.values(), reverse=True)[:k])
    return dcg([rel.get(x, 0) for x in ranked[:k]]) / ideal if ideal > 0 else 0.0


def recall_at_k(ranked: list[str], rel: dict[str, int], k: int, min_grade: int = 1) -> Optional[float]:
    relevant = {x for x, g in rel.items() if g >= min_grade}
    if not relevant:
        return None
    return len(relevant & set(ranked[:k])) / len(relevant)


def mrr(ranked: list[str], rel: dict[str, int], min_grade: int = 1) -> float:
    for i, x in enumerate(ranked, start=1):
        if rel.get(x, 0) >= min_grade:
            return 1.0 / i
    return 0.0
