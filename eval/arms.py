"""The competing arms. Each takes a prompt and returns an ArmAnswer.

All but `web_single` start from the same stored baseline, and none may use
the six charters except `harness`.
"""

from __future__ import annotations

import asyncio
import json
import math
import re

from pydantic import BaseModel, Field

from contemplate.charters import CONFIDENCE_FOOTER, build_baseline_messages
from contemplate.client import CompletionError
from contemplate.config import RETRIEVAL_TOOLS, Config
from contemplate.diagnostics import _parse_confidence
from contemplate.models import BaselineResult
from contemplate.pipeline import run_harness

from .spend import MeteredClient

ARMS = ("single", "harness", "panel", "best_of_n", "web_single")

GENERIC_CRITIC = (
    "You are a **critical review** applied to a user prompt and a baseline "
    "answer produced by another model. **Do not answer the prompt.** Critique "
    "the answer: identify its most important errors, weaknesses and omissions, "
    "and say how it could be improved.\n\n"
    "Output: the problems you found, most important first, each with a brief "
    "explanation and a suggested correction. If the answer is already strong, "
    "say so rather than inventing problems."
)
WEB_NOTE = (
    "\n\nYou have retrieval tools; use them where external evidence would help, "
    "and cite your sources."
)
# SYNTHESIS_CHARTER with every reference to a specific angle removed.
GENERIC_SYNTHESIS = (
    "You are the **synthesis** stage. You will be given a user prompt, a "
    "baseline answer, and several critiques of it (some marked low-trust). "
    "Produce the final answer to the prompt.\n\n"
    "Do **not** average the critiques and do **not** pick one. Take the "
    "baseline and **revise it under the constraints the critiques impose**: "
    "repair the weaknesses they expose, correct the errors they caught, and "
    "add what they show is missing. Weight critiques by trust level; treat "
    "low-trust critiques with appropriate skepticism.\n\n"
    "The critiques **inform** your answer — they do not all have to **appear** "
    "in it. Produce a single decisive answer that has silently absorbed them, "
    "not a tour of them. Do not hedge into an everything-answer that names "
    "every caveat and commits to nothing."
)
_JSON = re.compile(r"\{.*\}", re.DOTALL)


class ArmAnswer(BaseModel):
    prompt_id: str
    arm: str
    answer: str
    cost: float
    fallback: str | None = None  # why this is not a clean run of the arm
    truncated_calls: int = 0
    failed_calls: int = 0
    detail: dict = Field(default_factory=dict)


def _answer(
    client: MeteredClient, prompt_id: str, arm: str, text: str, *,
    base_cost: float = 0.0, fallback: str | None = None, detail: dict | None = None,
) -> ArmAnswer:
    return ArmAnswer(
        prompt_id=prompt_id, arm=arm, answer=text, cost=client.cost + base_cost,
        fallback=fallback, truncated_calls=client.truncated_calls,
        failed_calls=client.failed_calls, detail=detail or {},
    )


async def single(client: MeteredClient, config: Config, prompt_id: str, prompt: str) -> ArmAnswer:
    result = await client.complete(
        config.tiers.baseline, build_baseline_messages(prompt),
        temperature=config.defaults.baseline_temperature,
    )
    return _answer(client, prompt_id, "single", result.text)


async def web_single(
    client: MeteredClient, config: Config, prompt_id: str, prompt: str
) -> ArmAnswer:
    result = await client.complete(
        config.tiers.baseline, build_baseline_messages(prompt),
        temperature=config.defaults.baseline_temperature, web=True,
    )
    return _answer(client, prompt_id, "web_single", result.text)


async def harness(
    client: MeteredClient, config: Config, prompt: str, base: ArmAnswer
) -> ArmAnswer:
    record = await run_harness(
        client, config, prompt, dial="high", persist_record=False,
        baseline=BaselineResult(answer=base.answer),
    )
    return _answer(
        client, base.prompt_id, "harness", record.answer,
        base_cost=base.cost, fallback=record.fallback, detail=record.model_dump(),
    )


async def panel(
    client: MeteredClient, config: Config, prompt: str, base: ArmAnswer, harness_run: ArmAnswer
) -> ArmAnswer:
    """The harness's shape with generic critics: same count, same web access."""
    tools = [d["tool_id"] for d in harness_run.detail.get("diagnostics", [])]
    if not tools:  # harness took its fast path, so the matched panel is empty too
        return _answer(client, base.prompt_id, "panel", base.answer, base_cost=base.cost)

    context = f"USER PROMPT:\n{prompt}\n\nBASELINE ANSWER:\n{base.answer}"

    async def critic(web: bool) -> str | None:
        system = GENERIC_CRITIC + (WEB_NOTE if web else "") + CONFIDENCE_FOOTER
        try:
            result = await client.complete(
                config.tiers.diagnostic,
                [{"role": "system", "content": system}, {"role": "user", "content": context}],
                temperature=config.defaults.temperature, web=web,
            )
        except CompletionError:
            return None  # counted in failed_calls; the harness also drops these
        text, confidence = _parse_confidence(result.text)
        tag = " [LOW-TRUST]" if confidence == "low" else ""
        return f"CRITIQUE{tag}:\n{text}" if text else None

    critiques = [
        c for c in await asyncio.gather(*[critic(t in RETRIEVAL_TOOLS) for t in tools]) if c
    ]
    try:
        result = await client.complete(
            config.tiers.synthesis,
            [
                {"role": "system", "content": GENERIC_SYNTHESIS},
                {"role": "user", "content": "\n\n".join([context, *critiques])},
            ],
            temperature=config.defaults.synthesis_temperature,
        )
        text, fallback = result.text, None
    except CompletionError:
        text, fallback = base.answer, "synthesis_failed"
    return _answer(
        client, base.prompt_id, "panel", text, base_cost=base.cost,
        fallback=fallback, detail={"critiques": critiques},
    )


async def best_of_n(
    client: MeteredClient, config: Config, prompt: str, base: ArmAnswer,
    target_cost: float, max_samples: int,
) -> ArmAnswer:
    """Resample until spend reaches the harness's, then let the model pick."""
    samples = [base.answer]
    if target_cost > base.cost:
        # Picking re-reads every sample, so it costs roughly one more call.
        extra = math.ceil((target_cost - base.cost) / max(base.cost, 1e-9)) - 1
        extra = min(max(extra, 1), max_samples - 1)
        results = await asyncio.gather(
            *[
                client.complete(
                    config.tiers.baseline, build_baseline_messages(prompt),
                    temperature=config.defaults.temperature,
                )
                for _ in range(extra)
            ],
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, CompletionError):
                continue
            if isinstance(result, BaseException):
                raise result
            samples.append(result.text)

    choice, fallback = 0, None
    if len(samples) > 1:
        picked = await _pick(client, config, prompt, samples)
        choice, fallback = (picked, None) if picked is not None else (0, "picker_failed")
    return _answer(
        client, base.prompt_id, "best_of_n", samples[choice], base_cost=base.cost,
        fallback=fallback, detail={"n": len(samples), "choice": choice},
    )


async def _pick(
    client: MeteredClient, config: Config, prompt: str, samples: list[str]
) -> int | None:
    listing = "\n\n".join(f"CANDIDATE {i}:\n{s}" for i, s in enumerate(samples, 1))
    message = (
        "Below are a user prompt and several candidate answers. Pick the best "
        'answer. Output strict JSON only: {"choice": <candidate number>}.\n\n'
        f"USER PROMPT:\n{prompt}\n\n{listing}"
    )
    try:
        result = await client.complete(
            config.tiers.synthesis, [{"role": "user", "content": message}],
            temperature=0.0, json_mode=True,
        )
        choice = int(json.loads(_JSON.search(result.text).group(0))["choice"])
    except (CompletionError, AttributeError, KeyError, TypeError, ValueError):
        return None
    return choice - 1 if 1 <= choice <= len(samples) else None
