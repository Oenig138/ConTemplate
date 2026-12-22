"""The fixed prompt set. Changing it after the core run starts voids the results."""

from __future__ import annotations

import hashlib
import re
from typing import Literal

from pydantic import BaseModel

from .coding_tasks import CODING, PILOT_CODING, CodingTask


class Task(BaseModel):
    id: str
    kind: Literal["open", "coding", "factual"]
    text: str
    from_june: bool = False
    accept: list[str] = []  # factual: normalized strings, any of which is correct
    function: str = ""      # coding: the function the checks call
    checks: str = ""


# Judges favoured the longer answer in every pilot matchup, so all arms get the
# same target length.
_OPEN_SUFFIX = "\n\nAnswer in about 600 words."
_FACT_SUFFIX = "\n\nEnd your reply with one final line in the form: ANSWER: <answer>"
_CODE_SUFFIX = (
    "\n\nUse only the Python 3 standard library. Put the complete final "
    "implementation in a single ```python code block."
)
_FINAL = re.compile(r"ANSWER\**\s*:\s*(.+)", re.IGNORECASE)


def _open(id_: str, text: str, from_june: bool = False) -> Task:
    return Task(id=id_, kind="open", text=text + _OPEN_SUFFIX, from_june=from_june)


def _fact(id_: str, text: str, *accept: str) -> Task:
    return Task(id=id_, kind="factual", text=text + _FACT_SUFFIX, accept=list(accept))


def _code(task: CodingTask) -> Task:
    return Task(
        id=f"code-{task.function}", kind="coding", text=task.text + _CODE_SUFFIX,
        function=task.function, checks=task.checks,
    )


def fact_correct(task: Task, answer: str) -> bool:
    """Whether the last ANSWER line contains an accepted answer as whole words."""
    lines = _FINAL.findall(answer)
    if not lines:
        return False
    given = " ".join(re.findall(r"\w+", lines[-1].lower()))
    return any(re.search(rf"\b{re.escape(a)}\b", given) for a in task.accept)


def fingerprint(tasks: list[Task]) -> str:
    """Hash stored with results, to prove the prompts did not change mid-run."""
    joined = "\n".join(t.model_dump_json() for t in tasks)
    return hashlib.sha256(joined.encode()).hexdigest()[:16]


OPEN: list[Task] = [
    _open(
        "june-rome",
        "The collapse of the Western Roman Empire is often presented as the result of "
        "internal decadence, barbarian invasions, economic decline, military overstretch, "
        "climate pressures, or some combination thereof. Evaluate the major explanations "
        "proposed by historians over the last century and determine which explanatory "
        "framework best accounts for the evidence. In your answer, distinguish between "
        "proximate causes, structural causes, and historiographical fashions. Explain not "
        "only what happened, but why different generations of historians have preferred "
        "different explanations.",
        from_june=True,
    ),
    _open(
        "june-swedish-nuclear",
        "Sweden is considering a major expansion of nuclear power as part of its long- "
        "term energy strategy. Assume the goal is to achieve a low-carbon, economically "
        "competitive, and politically stable electricity system through 2050. Evaluate "
        "whether large-scale nuclear investment should be the central pillar of Swedish "
        "energy policy. Consider economics, grid stability, technological uncertainty, "
        "industrial competitiveness, climate goals, democratic legitimacy, and "
        "opportunity costs. Conclude with a concrete recommendation.",
        from_june=True,
    ),
    _open(
        "june-realism",
        "To what extent should scientific theories be understood as descriptions of "
        "reality rather than predictive instruments? Compare scientific realism, "
        "instrumentalism, structural realism, and Bayesian approaches to theory choice. "
        "Using examples from quantum mechanics, evolutionary biology, and cosmology, "
        "argue for the most defensible position. Address the strongest objections to your "
        "conclusion.",
        from_june=True,
    ),
    _open(
        "june-housing",
        "During the past forty years, many advanced economies have experienced rising "
        "housing costs, increasing wealth inequality, and declining rates of family "
        "formation among younger generations. To what extent can these trends be "
        "explained by monetary policy, land-use regulation, demographic change, "
        "globalization, financialization, and technological change? Evaluate the "
        "strongest competing explanations and identify which causal mechanisms are most "
        "important. Conclude by recommending the policy interventions most likely to "
        "improve affordability without creating larger distortions elsewhere.",
        from_june=True,
    ),
    _open(
        "june-obesity",
        "The rapid rise in obesity across developed countries is often attributed to "
        "ultra-processed foods, sedentary lifestyles, socioeconomic factors, changes in "
        "the food environment, psychological stress, endocrine disruption, and genetic "
        "predisposition. Evaluate the evidence for each explanation and determine which "
        "combination of factors best accounts for current obesity trends. In your answer "
        "distinguish between proximate mechanisms and underlying causes, and explain "
        "which policy interventions are most likely to have meaningful population-level "
        "effects.",
        from_june=True,
    ),
    _open(
        "june-ukraine",
        "Was the outcome of the war in Ukraine primarily determined by military "
        "capability, industrial capacity, political will, alliance support, economic "
        "resilience, leadership quality, technological adaptation, or demographic "
        "factors? Construct the strongest case for each major explanatory framework and "
        "determine which offers the most convincing account of the conflict's trajectory. "
        "Explain why analysts from different traditions often reach different conclusions "
        "from the same events.",
        from_june=True,
    ),
    _open(
        "ubi",
        "Should a wealthy welfare state replace most of its means-tested benefits with a "
        "universal basic income? Weigh labour supply, administrative cost, poverty "
        "targeting and political durability, and give a recommendation.",
    ),
    _open(
        "industrial-revolution",
        "Why did sustained industrialization begin in Britain rather than in China, India "
        "or the Netherlands? Compare the leading explanations and say which carries the "
        "most weight.",
    ),
    _open(
        "remote-work",
        "A 600-person software company is deciding between fully remote, hybrid and "
        "office-first work. What should it choose, what evidence should drive the "
        "decision, and what would change your mind?",
    ),
    _open(
        "school-phones",
        "Should schools ban smartphones for pupils under 16 for the whole school day? "
        "Assess the quality of the evidence and recommend a policy.",
    ),
    _open(
        "falling-crime",
        "Violent crime fell sharply in many rich countries from the early 1990s. Which "
        "explanations hold up best, and which popular ones do not?",
    ),
    _open(
        "moral-status-ai",
        "Under what conditions, if any, would an artificial system deserve moral "
        "consideration? Defend a position and address its strongest objection.",
    ),
    _open(
        "monolith",
        "A team of eight maintains a five-year-old monolith that has become slow to "
        "change. Management wants microservices. What would you advise, and in what order "
        "would you do the work?",
    ),
    _open(
        "nato-sweden",
        "How has joining NATO changed Sweden's security position and its freedom of "
        "action? Evaluate the main gains and costs.",
    ),
    _open(
        "replication-crisis",
        "What are the main causes of the replication crisis in psychology, and which "
        "reforms are most likely to fix it? Distinguish reforms that treat symptoms from "
        "those that treat causes.",
    ),
    _open(
        "degrowth",
        "Can rich countries meet their climate commitments while their economies keep "
        "growing? Evaluate green growth and degrowth, and take a position.",
    ),
    _open(
        "free-speech-platforms",
        "Should large social media platforms be legally required to carry all lawful "
        "speech? Consider users, platforms, advertisers and democratic debate, and reach "
        "a conclusion.",
    ),
    _open(
        "weimar",
        "Was the collapse of the Weimar Republic avoidable after 1930? Identify the "
        "decisions that mattered most and defend your judgement.",
    ),
    _open(
        "elder-care",
        "A municipality with an ageing population and a flat budget must reorganize elder "
        "care. Propose a strategy for the next ten years and explain the trade-offs.",
    ),
    _open(
        "interpretation",
        "How much authority should an author's stated intentions have over the "
        "interpretation of a novel? Defend a position using specific literary examples.",
    ),
    _open(
        "startup-pricing",
        "A two-year-old company sells project software at a flat 10 euros per user per "
        "month. Growth is good but revenue per customer is flat. How should it rethink "
        "pricing?",
    ),
    _open(
        "antibiotics",
        "Why has antibiotic development stalled, and what combination of policies would "
        "best restart it without worsening resistance?",
    ),
    _open(
        "gdp",
        "Is GDP still a useful guide for public policy? Evaluate its main criticisms and "
        "alternatives, and say what governments should use in practice.",
    ),
    _open(
        "lonely-city",
        "Surveys suggest many people in large cities feel lonely. What is most likely "
        "driving this, how sure can we be, and what should a city government do first?",
    ),
]

FACTUAL: list[Task] = [
    _fact(
        "fact-pm-1932",
        "Who was Prime Minister of Sweden immediately before Per Albin Hansson first took office in September 1932?",
        "hamrin",
    ),
    _fact(
        "fact-peace-1908",
        "Who shared the 1908 Nobel Peace Prize with Fredrik Bajer?",
        "arnoldson",
    ),
    _fact(
        "fact-physics-1912",
        "Who won the 1912 Nobel Prize in Physics?",
        "dalén", "dalen",
    ),
    _fact(
        "fact-fields-1936",
        "Two people received the first Fields Medals in 1936. One was Lars Ahlfors. Who was the other?",
        "jesse douglas",
    ),
    _fact(
        "fact-cleve",
        "Per Teodor Cleve discovered two chemical elements in 1879. One was thulium. What was the other?",
        "holmium",
    ),
    _fact(
        "fact-hencke",
        "Which asteroid did Karl Ludwig Hencke discover in 1845?",
        "astraea",
    ),
    _fact(
        "fact-rfc-451",
        "Which RFC defines the HTTP status code 451? Give the number.",
        "7725", "rfc7725",
    ),
    _fact(
        "fact-pi",
        "Which mathematician first proved that pi is transcendental, in 1882?",
        "lindemann",
    ),
    _fact(
        "fact-prime",
        "What is the largest prime number smaller than 10,000?",
        "9973", "9 973",
    ),
    _fact(
        "fact-weekday",
        "On which day of the week did 1 March 1900 fall in the Gregorian calendar?",
        "thursday",
    ),
    _fact(
        "fact-literature-1974",
        "Harry Martinson shared the 1974 Nobel Prize in Literature with whom?",
        "eyvind johnson",
    ),
    _fact(
        "fact-brunkeberg",
        "Who led the winning Swedish side at the Battle of Brunkeberg in 1471?",
        "sten sture",
    ),
]

CORE: list[Task] = [*OPEN, *[_code(t) for t in CODING], *FACTUAL]

# Separate prompts, so the pilot never touches the core set.
PILOT: list[Task] = [
    _open(
        "pilot-tourism",
        "Should popular historic cities cap the number of tourists? Weigh the interests "
        "involved and recommend a policy.",
    ),
    _open(
        "pilot-meetings",
        "A manager says their team has too many meetings but cancelling them causes "
        "confusion. What is going on, and what should they do?",
    ),
    *[_code(t) for t in PILOT_CODING],
    _fact(
        "pilot-chem-1948",
        "Which Swedish biochemist won the 1948 Nobel Prize in Chemistry?",
        "tiselius",
    ),
]
