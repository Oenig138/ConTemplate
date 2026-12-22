"""Run the budget-matched control experiment (see EXPERIMENT_PLAN.md).

    python -m eval.experiment pilot            # show what would run, spend nothing
    python -m eval.experiment pilot --spend    # run it, up to the configured cap
    python -m eval.experiment pilot --report   # recompute the report from saved data

Every answer and verdict is saved as it arrives, so rerunning resumes.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from collections.abc import Callable
from pathlib import Path

import yaml
from pydantic import BaseModel

from contemplate.client import CompletionError, LLMClient
from contemplate.config import Config, Specs, Tiers, load_config

from . import arms
from .analysis import summarize_pair
from .arms import ARMS, ArmAnswer
from .judging import Verdict, judge_once
from .sandbox import extract_code, passes
from .spend import Budget, BudgetExceeded, MeteredClient, Pricing
from .tasks import CORE, PILOT, Task, fact_correct, fingerprint

logger = logging.getLogger("contemplate.eval.experiment")

SETTINGS_PATH = Path(__file__).with_name("experiment.yaml")
RESULTS_DIR = Path(__file__).with_name("results") / "experiment"
STAGES: dict[str, list[Task]] = {"pilot": PILOT, "core": CORE}
OPPONENTS = tuple(a for a in ARMS if a != "harness")


class Worker(BaseModel):
    model: str
    provider: str | None
    max_tokens: int


class Settings(BaseModel):
    worker: Worker
    specs: Specs
    judges: list[str]
    judge_max_tokens: int
    prices: dict[str, list[float]]
    web_fee: float
    caps: dict[str, float]
    concurrency: int
    max_samples: int


class Store:
    """Append-only results for one stage."""

    def __init__(self, directory: Path, manifest: dict) -> None:
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "manifest.json"
        if not path.exists():
            path.write_text(json.dumps(manifest, indent=2))
        elif json.loads(path.read_text()) != manifest:
            raise RuntimeError(
                f"{path} was written with different prompts, models or settings. "
                "Mixing them would invalidate the results; move that directory first."
            )
        self.answers = {(a.prompt_id, a.arm): a for a in self._load("answers", ArmAnswer)}
        self.verdicts = {_key(v): v for v in self._load("verdicts", Verdict)}

    def _load(self, name: str, model: type[BaseModel]) -> list:
        path = self.directory / f"{name}.jsonl"
        if not path.exists():
            return []
        return [model.model_validate_json(line) for line in path.read_text().splitlines()]

    def _append(self, name: str, item: BaseModel) -> None:
        with (self.directory / f"{name}.jsonl").open("a") as fh:
            fh.write(item.model_dump_json() + "\n")

    def add_answer(self, answer: ArmAnswer) -> ArmAnswer:
        self.answers[(answer.prompt_id, answer.arm)] = answer
        self._append("answers", answer)
        return answer

    def add_verdict(self, verdict: Verdict) -> None:
        self.verdicts[_key(verdict)] = verdict
        self._append("verdicts", verdict)


def _key(v: Verdict) -> tuple[str, str, str, bool]:
    return (v.prompt_id, v.opponent, v.judge, v.harness_first)


class Experiment:
    def __init__(
        self, settings: Settings, config: Config, store: Store,
        new_worker: Callable[[], MeteredClient], new_judge: Callable[[], MeteredClient],
    ) -> None:
        self.settings = settings
        self.config = config
        self.store = store
        self._new_worker = new_worker
        self._new_judge = new_judge

    async def run(self, tasks: list[Task]) -> None:
        gate = asyncio.Semaphore(self.settings.concurrency)

        async def guarded(task: Task) -> None:
            async with gate:
                await self._run_task(task)
                logger.info("finished %s", task.id)

        results = await asyncio.gather(*[guarded(t) for t in tasks], return_exceptions=True)
        errors = [r for r in results if isinstance(r, BaseException)]
        for error in errors:
            logger.error("task stopped: %s", error)
        if errors:
            # A budget stop outranks others: it is the one needing a decision.
            raise next((e for e in errors if isinstance(e, BudgetExceeded)), errors[0])

    async def _run_task(self, task: Task) -> None:
        cfg, text = self.config, task.text
        base = await self._arm(task, "single", lambda c: arms.single(c, cfg, task.id, text))
        ours = await self._arm(task, "harness", lambda c: arms.harness(c, cfg, text, base))
        await _all(
            self._arm(task, "panel", lambda c: arms.panel(c, cfg, text, base, ours)),
            self._arm(task, "best_of_n", lambda c: arms.best_of_n(
                c, cfg, text, base, ours.cost, self.settings.max_samples)),
            self._arm(task, "web_single", lambda c: arms.web_single(c, cfg, task.id, text)),
        )
        if task.kind == "open":
            await _all(*[
                self._judge(task, opponent, judge, first)
                for opponent in OPPONENTS for judge in self.settings.judges
                for first in (True, False)
            ])

    async def _arm(self, task: Task, arm: str, run) -> ArmAnswer:
        """Run one arm unless saved. A degraded run gets one fresh attempt."""
        saved = self.store.answers.get((task.id, arm))
        if saved:
            return saved
        answer = await run(self._new_worker())
        if answer.fallback:
            logger.warning("%s/%s degraded (%s); retrying", task.id, arm, answer.fallback)
            answer = await run(self._new_worker())
        return self.store.add_answer(answer)

    async def _judge(self, task: Task, opponent: str, judge: str, first: bool) -> None:
        if (task.id, opponent, judge, first) in self.store.verdicts:
            return
        outcome = await judge_once(
            self._new_judge(), judge, task.text,
            self.store.answers[(task.id, "harness")].answer,
            self.store.answers[(task.id, opponent)].answer, first,
        )
        self.store.add_verdict(Verdict(
            prompt_id=task.id, opponent=opponent, judge=judge,
            harness_first=first, outcome=outcome,
        ))


async def _all(*coros) -> None:
    """Let siblings finish and save before raising, so paid work is kept."""
    for result in await asyncio.gather(*coros, return_exceptions=True):
        if isinstance(result, BaseException):
            raise result


def grade(task: Task, answer: str) -> bool:
    if task.kind == "factual":
        return fact_correct(task, answer)
    code = extract_code(answer, task.function)
    return code is not None and passes(code, task.checks)


def build_report(store: Store, tasks: list[Task], spent: float) -> dict:
    answers = store.answers
    complete = [t for t in tasks if all((t.id, a) in answers for a in ARMS)]
    verdicts = list(store.verdicts.values())
    lengths = {key: len(a.answer.split()) for key, a in answers.items()}
    open_ids = {t.id for t in complete if t.kind == "open"}
    june = {t.id for t in tasks if t.from_june}

    def pairs(exclude_for: Callable[[str], set[str]]) -> dict:
        return {
            o: summarize_pair(
                [v for v in verdicts if v.prompt_id in open_ids], o, lengths,
                frozenset(exclude_for(o)),
            )
            for o in OPPONENTS
        }

    def degraded(opponent: str) -> set[str]:
        return {
            t.id for t in complete
            if answers[(t.id, "harness")].fallback or answers[(t.id, opponent)].fallback
        }

    report = {
        "prompts_complete": f"{len(complete)}/{len(tasks)}",
        "spent_usd": round(spent, 4),
        "judged": pairs(lambda _: set()),
        "judged_clean_runs_only": pairs(degraded),
        "judged_new_prompts_only": pairs(lambda _: june),
        "judged_june_prompts_only": pairs(lambda _: {t.id for t in tasks} - june),
        "graded": {},
        "arms": {},
        "open_length_vs_harness": _length_ratios(answers, open_ids),
    }
    for kind in ("coding", "factual"):
        graded = [t for t in complete if t.kind == kind]
        report["graded"][kind] = {
            arm: f"{sum(grade(t, answers[(t.id, arm)].answer) for t in graded)}/{len(graded)}"
            for arm in ARMS
        }
    for arm in ARMS:
        runs = [answers[(t.id, arm)] for t in complete]
        if runs:
            report["arms"][arm] = {
                "mean_cost_usd": round(sum(r.cost for r in runs) / len(runs), 5),
                "mean_chars": round(sum(len(r.answer) for r in runs) / len(runs)),
                "degraded": sum(r.fallback is not None for r in runs),
                "truncated_calls": sum(r.truncated_calls for r in runs),
                "failed_calls": sum(r.failed_calls for r in runs),
            }
    return report


def _length_ratios(answers: dict, open_ids: set[str]) -> dict[str, float]:
    """Each arm's total word count on open prompts, relative to the harness."""
    totals = {a: sum(len(answers[(p, a)].answer.split()) for p in open_ids) for a in ARMS}
    if not totals["harness"]:
        return {}
    return {a: round(n / totals["harness"], 2) for a, n in totals.items()}


def load_settings(path: Path = SETTINGS_PATH) -> Settings:
    return Settings(**yaml.safe_load(path.read_text()))


def worker_config(base: Config, settings: Settings) -> Config:
    model = settings.worker.model
    tiers = Tiers(
        baseline=model, orchestrator=model, synthesis=model, diagnostic=model, redundancy=model
    )
    return base.model_copy(update={
        "tiers": tiers, "specs": settings.specs, "provider_pin": settings.worker.provider,
    })


def _manifest(settings: Settings, tasks: list[Task]) -> dict:
    keep = {"worker", "specs", "judges", "judge_max_tokens", "max_samples"}
    return {"prompts": fingerprint(tasks), **settings.model_dump(include=keep)}


def _describe(stage: str, settings: Settings, tasks: list[Task]) -> None:
    n_open = sum(t.kind == "open" for t in tasks)
    judge_calls = n_open * len(OPPONENTS) * len(settings.judges) * 2
    print(f"{stage}: {len(tasks)} prompts x {len(ARMS)} arms, up to {judge_calls} judge calls")
    print(f"worker: {settings.worker.model} via {settings.worker.provider}")
    print(f"judges: {', '.join(settings.judges)}")
    print(f"hard cap: ${settings.caps[stage]:.2f}")


async def _main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("stage", choices=STAGES)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--spend", action="store_true", help="make paid API calls")
    mode.add_argument("--report", action="store_true", help="report on saved data")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    settings, tasks = load_settings(), STAGES[args.stage]
    _describe(args.stage, settings, tasks)
    if not (args.spend or args.report):
        print("Nothing was sent. Add --spend to run it.")
        return 0

    store = Store(RESULTS_DIR / args.stage, _manifest(settings, tasks))
    budget = Budget(settings.caps[args.stage], store.directory / "ledger.jsonl")
    status = 0
    if args.spend:
        config = worker_config(load_config(), settings)
        judge_config = config.model_copy(update={"provider_pin": None})
        worker_llm, judge_llm = LLMClient(config), LLMClient(judge_config)
        pricing = Pricing(settings.prices, settings.web_fee)
        experiment = Experiment(
            settings, config, store,
            lambda: MeteredClient(worker_llm, budget, pricing, settings.worker.max_tokens),
            lambda: MeteredClient(judge_llm, budget, pricing, settings.judge_max_tokens),
        )
        try:
            await experiment.run(tasks)
        except (BudgetExceeded, CompletionError) as exc:
            print(f"Stopped early: {exc}. Saved work is kept; rerun to resume.")
            status = 1
    report = build_report(store, tasks, budget.spent)
    (store.directory / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return status


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
