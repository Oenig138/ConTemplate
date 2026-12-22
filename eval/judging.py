"""Blind pairwise judging, always in both orders."""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel

from contemplate.client import CompletionError

from .spend import MeteredClient

Outcome = Literal["harness", "opponent", "tie", "invalid"]
_JSON = re.compile(r"\{.*?\}", re.DOTALL)


class Verdict(BaseModel):
    prompt_id: str
    opponent: str
    judge: str
    harness_first: bool
    outcome: Outcome


async def judge_once(
    client: MeteredClient, judge: str, prompt: str, harness: str, opponent: str,
    harness_first: bool,
) -> Outcome:
    if harness.strip() == opponent.strip():
        return "tie"
    a, b = (harness, opponent) if harness_first else (opponent, harness)
    message = (
        "Two answers to the same prompt. Decide which better serves the person "
        "who asked, on accuracy, reasoning and usefulness. Ignore the order they "
        "appear in, and do not reward length for its own sake.\n\n"
        f"PROMPT:\n{prompt}\n\nANSWER A:\n{a}\n\nANSWER B:\n{b}\n\n"
        'Output strict JSON only: {"winner": "A"}, {"winner": "B"} or {"winner": "tie"}.'
    )
    try:
        result = await client.complete(
            judge, [{"role": "user", "content": message}], temperature=0.0, json_mode=True
        )
    except CompletionError:
        return "invalid"
    return interpret(result.text, harness_first)


def interpret(text: str, harness_first: bool) -> Outcome:
    """Anything but a well-formed verdict is invalid, never a guess."""
    match = _JSON.search(text)
    try:
        winner = str(json.loads(match.group(0))["winner"]).strip().upper()
    except (AttributeError, KeyError, TypeError, ValueError):
        return "invalid"
    if winner == "TIE":
        return "tie"
    if winner not in ("A", "B"):
        return "invalid"
    return "harness" if (winner == "A") == harness_first else "opponent"
