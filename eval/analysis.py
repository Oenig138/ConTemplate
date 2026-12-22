"""Statistics. The unit is the prompt; judges' votes are averaged within it."""

from __future__ import annotations

import random
from collections import defaultdict
from statistics import mean

from .judging import Verdict

BOOTSTRAP_SAMPLES = 10_000
MIN_PROMPTS = 20  # below this, an interval is too unreliable to support a verdict


def judge_score(first: str, second: str) -> float | None:
    """One judge's score for the harness over both orders. A flip is a tie."""
    points = {"harness": 1.0, "opponent": 0.0, "tie": 0.5}
    if first not in points or second not in points:
        return None
    total = points[first] + points[second]
    return 1.0 if total > 1 else 0.0 if total < 1 else 0.5


def prompt_scores(verdicts: list[Verdict], opponent: str) -> tuple[dict[str, float], dict]:
    """Harness score per prompt, plus judge-quality stats."""
    pairs: dict[tuple[str, str], dict[bool, str]] = defaultdict(dict)
    for v in verdicts:
        if v.opponent == opponent:
            pairs[(v.prompt_id, v.judge)][v.harness_first] = v.outcome
    by_prompt: dict[str, list[float]] = defaultdict(list)
    by_judge: dict[str, list[float]] = defaultdict(list)
    decided: dict[str, int] = defaultdict(int)
    flips: dict[str, int] = defaultdict(int)
    unusable = 0
    for (prompt_id, judge), orders in pairs.items():
        score = judge_score(orders.get(True, "invalid"), orders.get(False, "invalid"))
        if score is None:
            unusable += 1
            continue
        by_prompt[prompt_id].append(score)
        by_judge[judge].append(score)
        if "tie" not in orders.values():
            decided[judge] += 1
            flips[judge] += orders[True] != orders[False]
    stats = {
        "score_by_judge": {j: round(mean(s), 3) for j, s in sorted(by_judge.items())},
        "unusable_judgements": unusable,
        "flip_rate": {j: round(flips[j] / n, 3) for j, n in decided.items()},
    }
    return {p: mean(s) for p, s in by_prompt.items()}, stats


def bootstrap_interval(scores: list[float], seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    means = sorted(mean(rng.choices(scores, k=len(scores))) for _ in range(BOOTSTRAP_SAMPLES))
    return means[int(0.025 * len(means))], means[int(0.975 * len(means)) - 1]


def decide(low: float, high: float, n: int) -> str:
    """The decision rule from EXPERIMENT_PLAN.md."""
    if n < MIN_PROMPTS:
        return "too few prompts"
    if low > 0.5:
        return "harness better"
    if high < 0.5:
        return "harness worse"
    return "inconclusive"


def summarize_pair(
    verdicts: list[Verdict], opponent: str, lengths: dict[tuple[str, str], int],
    exclude: frozenset[str] = frozenset(),
) -> dict:
    """Win rate, interval, decision and length check for harness vs one arm."""
    scores, stats = prompt_scores(
        [v for v in verdicts if v.prompt_id not in exclude], opponent
    )
    if not scores:
        return {"n": 0, **stats}
    values = [scores[p] for p in sorted(scores)]
    low, high = bootstrap_interval(values)
    longer_wins, decisive, similar = 0, 0, []
    for prompt_id, score in scores.items():
        ours, theirs = lengths[(prompt_id, "harness")], lengths[(prompt_id, opponent)]
        if abs(ours - theirs) <= 0.15 * max(ours, theirs):
            similar.append(score)
        if score != 0.5 and ours != theirs:
            decisive += 1
            longer_wins += (score > 0.5) == (ours > theirs)
    return {
        "n": len(values),
        "harness_score": round(mean(values), 3),
        "interval_95": [round(low, 3), round(high, 3)],
        "decision": decide(low, high, len(values)),
        "longer_answer_won": f"{longer_wins}/{decisive}",
        "score_at_similar_length": round(mean(similar), 3) if similar else None,
        "n_similar_length": len(similar),
        **stats,
    }
