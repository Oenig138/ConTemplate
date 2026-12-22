"""Spending control: a hard budget, and a client that cannot exceed it."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from contemplate.client import CompletionError
from contemplate.models import CompletionResult, Usage

logger = logging.getLogger("contemplate.eval.spend")

ATTEMPTS = 3


class BudgetExceeded(RuntimeError):
    """The next call could breach the cap.

    Deliberately not a CompletionError: the harness catches those and degrades,
    which would record a budget stop as a weak answer.
    """


class Budget:
    """Tracks spend against a cap, persisting it so resumed runs share the cap."""

    def __init__(self, cap: float, ledger: Path) -> None:
        self.cap = cap
        self._ledger = ledger
        self._reserved = 0.0
        self.spent = 0.0
        if ledger.exists():
            self.spent = sum(
                json.loads(line)["cost"] for line in ledger.read_text().splitlines()
            )

    def reserve(self, worst_case: float) -> None:
        if self.spent + self._reserved + worst_case > self.cap:
            raise BudgetExceeded(
                f"cap ${self.cap:.2f} reached (spent ${self.spent:.2f}, "
                f"in flight ${self._reserved:.2f})"
            )
        self._reserved += worst_case

    def settle(self, worst_case: float, cost: float, model: str, estimated: bool) -> None:
        self._reserved -= worst_case
        self.spent += cost
        self._ledger.parent.mkdir(parents=True, exist_ok=True)
        with self._ledger.open("a") as fh:
            fh.write(json.dumps({"model": model, "cost": cost, "estimated": estimated}) + "\n")


class Pricing:
    """Worst-case cost of a call from list prices."""

    def __init__(self, prices: dict[str, list[float]], web_fee: float) -> None:
        self._prices = prices
        self._web_fee = web_fee

    def worst_case(self, model: str, messages: list[dict], max_tokens: int, web: bool) -> float:
        price_in, price_out = self._prices[model]  # unknown model: fail loudly
        # Two characters per token over-counts English; web results add input.
        tokens_in = sum(len(m["content"]) for m in messages) / 2 + (20_000 if web else 0)
        fee = self._web_fee if web else 0.0
        return (tokens_in * price_in + max_tokens * price_out) / 1e6 + fee


class MeteredClient:
    """One run's client: retries, a token limit, and its own usage tally.

    Create one per run. That is what keeps concurrent runs' costs apart.
    """

    def __init__(
        self, inner, budget: Budget, pricing: Pricing, max_tokens: int, backoff_s: float = 2.0
    ) -> None:
        self._inner = inner
        self._budget = budget
        self._pricing = pricing
        self._max_tokens = max_tokens
        self._backoff_s = backoff_s
        self.usage_log: list[Usage] = []
        self.failed_calls = 0
        self.truncated_calls = 0

    def reset_usage(self) -> None:
        self.usage_log = []

    @property
    def cost(self) -> float:
        return sum(u.cost_usd or 0.0 for u in self.usage_log)

    async def complete(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        json_mode: bool = False,
        web: bool = False,
    ) -> CompletionResult:
        for attempt in range(1, ATTEMPTS + 1):
            worst = self._pricing.worst_case(model, messages, self._max_tokens, web)
            self._budget.reserve(worst)
            usage: Usage | None = None
            try:
                result = await self._inner.complete(
                    model,
                    messages,
                    temperature=temperature,
                    json_mode=json_mode,
                    web=web,
                    max_tokens=self._max_tokens,
                )
                usage = result.usage
            except CompletionError as exc:
                usage = exc.usage
                if attempt == ATTEMPTS:
                    self.failed_calls += 1
                    raise
                logger.warning("attempt %d failed for %s: %s", attempt, model, exc)
            else:
                if result.finish_reason == "length":
                    self.truncated_calls += 1
                return result
            finally:
                self._settle(model, worst, usage)
            await asyncio.sleep(self._backoff_s * attempt)
        raise AssertionError("unreachable")

    def _settle(self, model: str, worst: float, usage: Usage | None) -> None:
        """Charge the reported cost, or the worst case when none was reported."""
        estimated = usage is None or usage.cost_usd is None
        cost = worst if estimated else usage.cost_usd
        self._budget.settle(worst, cost, model, estimated)
        self.usage_log.append((usage or Usage()).model_copy(update={"cost_usd": cost}))
