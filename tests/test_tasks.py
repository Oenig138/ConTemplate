"""The prompt set has the planned shape, and its grading works."""

from __future__ import annotations

from collections import Counter

import pytest

from eval.coding_tasks import CODING, PILOT_CODING
from eval.sandbox import passes
from eval.tasks import CORE, PILOT, fact_correct
from tests.reference_solutions import REFERENCE


def test_prompt_set_shape():
    assert Counter(t.kind for t in CORE) == {"open": 24, "coding": 12, "factual": 12}
    assert sum(t.from_june for t in CORE) == 6
    assert all(t.text.endswith("about 600 words.") for t in CORE + PILOT if t.kind == "open")
    ids = [t.id for t in CORE + PILOT]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("task", CODING + PILOT_CODING, ids=lambda t: t.function)
def test_checks_accept_reference_and_reject_stub(task):
    assert passes(REFERENCE[task.function], task.checks)
    assert not passes(f"def {task.function}(*a): return None", task.checks)


def test_fact_grading_uses_the_final_answer_line():
    task = next(t for t in CORE if t.id == "fact-physics-1912")
    assert fact_correct(task, "Reasoning...\n**ANSWER:** Gustaf Dalén.")
    assert fact_correct(task, "ANSWER: Einstein\nWait.\nANSWER: Nils Gustaf Dalen")
    assert not fact_correct(task, "It was Dalén.\nANSWER: Max Planck")
    assert not fact_correct(task, "Gustaf Dalén")
