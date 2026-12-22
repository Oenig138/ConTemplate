"""The experiment end to end, offline: arms, budget, resume, judging, stats."""

from __future__ import annotations

import json

import pytest

from contemplate.client import CompletionError
from contemplate.models import CompletionResult, Usage
from eval.analysis import decide, judge_score, summarize_pair
from eval.experiment import (
    Experiment,
    Store,
    _manifest,
    build_report,
    load_settings,
    worker_config,
)
from eval.judging import Verdict, interpret
from eval.spend import Budget, BudgetExceeded, MeteredClient, Pricing
from eval.tasks import PILOT
from tests.conftest import make_config

SETTINGS = load_settings()


class FakeLLM:
    """Network stand-in. Each call costs a cent."""

    def __init__(self, tools=("framing", "empirical"), fail_when=None, cost=0.01) -> None:
        self.tools, self.fail_when, self.cost = list(tools), fail_when, cost
        self.calls: list[dict] = []

    async def complete(self, model, messages, *, temperature, json_mode, web, max_tokens):
        text = "\n".join(m["content"] for m in messages)
        self.calls.append({"model": model, "text": text, "web": web, "max_tokens": max_tokens})
        if self.fail_when and self.fail_when(text):
            raise CompletionError("boom", usage=Usage(cost_usd=self.cost))
        return CompletionResult(text=self._reply(text), usage=Usage(cost_usd=self.cost))

    def _reply(self, text: str) -> str:
        if '{"winner"' in text:
            a = text.split("ANSWER A:\n")[1]
            return '{"winner": "A"}' if a.startswith("HARNESS") else '{"winner": "B"}'
        if '{"choice"' in text:
            return '{"choice": 2}'
        if "routing analysis" in text:
            return json.dumps({"fast_path": not self.tools, "selected": self.tools, "rationale": {}})
        if "Reply with exactly one word" in text:
            return "YES"
        if "several critiques" in text:
            return "PANEL answer"
        if "**synthesis** stage" in text:
            return "HARNESS answer"
        if "CONFIDENCE:" in text:
            return "finding\nCONFIDENCE: high"
        return "A plain baseline answer that is long enough to pass."


def build(tmp_path, llm, cap=100.0):
    store = Store(tmp_path, _manifest(SETTINGS, PILOT))
    budget = Budget(cap, tmp_path / "ledger.jsonl")
    pricing = Pricing(SETTINGS.prices, SETTINGS.web_fee)

    def client() -> MeteredClient:
        return MeteredClient(llm, budget, pricing, 1000, backoff_s=0)

    config = worker_config(make_config(), SETTINGS)
    return Experiment(SETTINGS, config, store, client, client), store, budget


async def test_full_run_then_resume_spends_nothing(tmp_path):
    llm = FakeLLM()
    experiment, store, budget = build(tmp_path, llm)
    await experiment.run(PILOT)
    assert len(store.answers) == len(PILOT) * 5
    assert len(store.verdicts) == 2 * 4 * 3 * 2
    assert budget.spent == pytest.approx(0.01 * len(llm.calls))
    assert all(c["max_tokens"] == 1000 for c in llm.calls)

    report = build_report(store, PILOT, budget.spent)
    assert report["prompts_complete"] == "4/4"
    assert report["judged"]["panel"]["harness_score"] == 1.0
    assert report["arms"]["harness"]["degraded"] == 0

    again = FakeLLM()
    resumed, _, budget2 = build(tmp_path, again)
    await resumed.run(PILOT)
    assert again.calls == []
    assert budget2.spent == pytest.approx(budget.spent)


async def test_panel_matches_harness_calls_and_web_without_charters(tmp_path):
    llm = FakeLLM(tools=("framing", "empirical", "adversarial"))
    experiment, _, _ = build(tmp_path, llm)
    await experiment.run(PILOT[:1])
    critics = [c for c in llm.calls if "**critical review**" in c["text"]]
    assert len(critics) == 3
    assert sum(c["web"] for c in critics) == 1
    panel_calls = critics + [c for c in llm.calls if "several critiques" in c["text"]]
    for word in ("framing", "genealogical", "abductive", "premise", "adversarial"):
        assert not any(word in c["text"].lower() for c in panel_calls)


async def test_best_of_n_spends_about_what_the_harness_did(tmp_path):
    experiment, store, _ = build(tmp_path, FakeLLM())
    await experiment.run(PILOT[:1])
    ours = store.answers[(PILOT[0].id, "harness")]
    theirs = store.answers[(PILOT[0].id, "best_of_n")]
    assert theirs.cost == pytest.approx(ours.cost)


async def test_fast_path_makes_panel_identical_and_judging_free(tmp_path):
    llm = FakeLLM(tools=())
    experiment, store, _ = build(tmp_path, llm)
    await experiment.run(PILOT[:1])
    pid = PILOT[0].id
    assert store.answers[(pid, "harness")].answer == store.answers[(pid, "panel")].answer
    assert all(v.outcome == "tie" for v in store.verdicts.values() if v.opponent == "panel")


@pytest.mark.parametrize(
    ("trigger", "reason"),
    [("DIAGNOSTIC — ", "synthesis_failed"), ("routing analysis", "orchestrator_failed")],
)
async def test_harness_failure_is_recorded_not_hidden(tmp_path, trigger, reason):
    experiment, store, budget = build(tmp_path, FakeLLM(fail_when=lambda t: trigger in t))
    await experiment.run(PILOT[:1])
    answer = store.answers[(PILOT[0].id, "harness")]
    assert answer.fallback == reason and answer.failed_calls == 1
    report = build_report(store, PILOT[:1], budget.spent)
    assert report["arms"]["harness"]["degraded"] == 1
    assert report["judged_clean_runs_only"]["panel"]["n"] == 0


async def test_budget_stops_the_run_and_is_never_exceeded(tmp_path):
    experiment, store, budget = build(tmp_path, FakeLLM(), cap=0.12)
    with pytest.raises(BudgetExceeded):
        await experiment.run(PILOT)
    assert 0 < budget.spent <= 0.12
    assert store.answers  # finished work was kept


async def test_unreported_cost_is_charged_at_worst_case(tmp_path):
    _, _, budget = build(tmp_path, None)
    pricing = Pricing({"m": [1.0, 1.0]}, 0.0)
    client = MeteredClient(FakeLLM(cost=None), budget, pricing, 1000)
    await client.complete("m", [{"role": "user", "content": "hello"}], temperature=0)
    assert budget.spent == pytest.approx(pricing.worst_case("m", [{"content": "hello"}], 1000, False))


def test_changed_settings_refuse_to_mix_with_saved_results(tmp_path):
    Store(tmp_path, {"prompts": "a"})
    with pytest.raises(RuntimeError, match="different prompts"):
        Store(tmp_path, {"prompts": "b"})


def test_verdict_parsing():
    assert interpret('{"winner": "A"}', harness_first=True) == "harness"
    assert interpret('{"winner": "A"}', harness_first=False) == "opponent"
    assert interpret('```json\n{"winner": "tie"}\n```', harness_first=True) == "tie"
    for bad in ("Both are good", "A", '{"winner": "C"}', '{"best": "A"}', ""):
        assert interpret(bad, harness_first=True) == "invalid"


def test_order_flip_counts_as_tie():
    assert judge_score("harness", "opponent") == 0.5
    assert judge_score("harness", "harness") == 1.0
    assert judge_score("harness", "tie") == 1.0
    assert judge_score("tie", "opponent") == 0.0
    assert judge_score("harness", "invalid") is None


def test_summary_detects_real_and_position_only_preferences():
    def votes(outcomes):
        return [
            Verdict(prompt_id=f"p{i}", opponent="panel", judge="j", harness_first=f, outcome=o)
            for i in range(24) for f, o in zip((True, False), outcomes, strict=True)
        ]

    lengths = {(f"p{i}", arm): 100 for i in range(24) for arm in ("harness", "panel")}
    real = summarize_pair(votes(("harness", "harness")), "panel", lengths)
    assert real["decision"] == "harness better" and real["flip_rate"] == {"j": 0.0}
    biased = summarize_pair(votes(("harness", "opponent")), "panel", lengths)
    assert biased["decision"] == "inconclusive" and biased["flip_rate"] == {"j": 1.0}
    assert decide(0.2, 0.4, 24) == "harness worse"
    assert decide(0.6, 0.9, 2) == "too few prompts"
    assert real["score_by_judge"] == {"j": 1.0}
