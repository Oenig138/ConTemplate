# Experiment plan: do the six angles matter?

*Drafted 2026-12-22. Status: completed and closed. Results are in `FINDINGS.md`. The ablations were not run.*

## Question

`FINDINGS.md` shows the harness beating one bare DeepSeek call. That comparison
changes several things at once: the harness spends 3-5x more, makes more passes,
and gets web search, while the baseline gets none of that. This experiment asks
whether the **six distinct charters** add anything beyond those advantages.

## Worker model

`deepseek/deepseek-v4.1-flash-1214` (released 2026-12-14) in **every** worker
role, pinned to DeepSeek's own endpoint because several other hosts serve
quantized versions. June used V4-Pro with V4-Flash diagnostics.

- One model in every role is a cleaner test than June's two tiers.
- It is a new model, so this tests whether the June result **generalizes**. It
  cannot replicate June, and differences from June may be due to the model.
- Its base model scores 42.3 on SimpleQA Verified, against 57.9 listed for June's
  worker. Weak recall may make web search matter more, so `web_single` matters.

**Optional follow-up:** run `single`, `harness` and `panel` on V4-Pro over the 24
open prompts, to separate the effect of the model from that of the harness.
Roughly $5-10, and not yet built or approved.

## Arms

Every arm uses the same worker model. All arms except web-single start from
the same stored baseline answer for a given prompt, so comparisons are paired.

| Arm | What it is | What harness-vs-arm tells us |
|---|---|---|
| `single` | One bare call | Whether June's result holds for this model |
| `harness` | ConTemplate, high dial, unchanged | n/a |
| `panel` | Same number of critics, same web access, then synthesis, but with generic "critique this answer" instructions throughout | **The value of the charters** |
| `best_of_n` | Samples until spend roughly matches that prompt's harness run (at most 16), then the model picks one | Whether structure beats resampling |
| `web_single` | One call with web search | How much of the win is retrieval |

**Primary comparison: `harness` vs `panel`.** The rest are secondary.

The harness's synthesis prompt names the six angles, so the panel uses a version
with those references removed. The comparison therefore covers the charters and
their synthesis instructions together.

## Prompts (48, fixed before the core run)

- **24 open analytical**, scored by judges: the 6 from June plus 18 new ones.
  June prompts are also reported separately, since they are already known wins.
- **12 coding**, scored by running hidden tests.
- **12 short factual**, scored against an answer key.

Coding and factual are the untested territory where the harness might do harm.
With 12 each they can reveal a large effect, not a subtle one.

## Amendments after the first pilot (2026-12-22, before any core run)

The first pilot (4 prompts, $0.53) ran cleanly, but the longer answer came out
ahead in all 8 open matchups and no pair was of similar length. So:

1. Every open prompt now ends "Answer in about 600 words", for every arm. The
   June prompts are therefore no longer word-for-word what they were in June.
2. No decision is reported for fewer than 20 prompts.
3. Scores are also reported per judge, because the judges disagreed: GPT always
   preferred the best-of-n answer, Claude and Gemini always the harness's.
4. The core cap drops from $20 to $12.

**Gate for the core run, set before the second pilot:** each opponent's total
length on open prompts must be within 20% of the harness's, with no failed or
truncated calls. Otherwise stop and rethink.

## Second pilot and final amendments (2026-12-22, before the core run)

The second pilot ($0.39) had no failed or truncated calls, but **the length gate
failed** as measured, in characters: panel +21%, web_single +29%. In words they
were +12% and -8%. The web excess was link addresses; the panel's was real.
We proceeded anyway, a decision made after seeing these numbers:

1. Length is measured in words, which is what the prompts ask for.
2. Harness-vs-panel is also reported for pairs within 15% of each other in words.
   If that score falls on the other side of 50% from the overall score, the
   primary result is reported as inconclusive.
3. No further design changes.

Known before the core run: the panel outscored the harness in both pilots (same
two open prompts each time). Pilot data is not included in the core results.

## Judging

- Three judges, none from the worker's model family. Proposed:
  `anthropic/claude-sonnet-5.6`, `openai/gpt-5.6-terra`, `google/gemini-3.8-flash`.
- Every pair is judged in **both orders**. If a judge's pick flips with the order,
  that counts as a tie, and each judge's flip rate is reported.
- Verdicts are structured JSON. Unparseable verdicts are recorded as invalid.
- Length check: how often the longer answer wins, and the harness win rate among
  pairs whose lengths are within 15% of each other.

## Decision rule (set in advance)

The unit is the prompt, not the vote: judges' votes on one prompt are correlated.
Ties count as half. The 95% interval is bootstrapped over prompts.

- **Charters matter:** harness-vs-panel interval lies entirely above 50%.
- **Charters hurt:** interval lies entirely below 50%.
- **Inconclusive:** anything else, reported as such. With 24 prompts, a modest
  real advantage could easily land here.

## Ablations (only if the charters matter)

On the 24 open prompts, run all six diagnostics once, then redo synthesis with
each one left out. One judge, both orders. Exploratory: this ranks the tools for
follow-up and does not prove any one of them works.

## What was built

In the harness: optional `max_tokens`, usage recorded even for empty replies, an
optional pre-made baseline, and a `fallback` label when routing fails. Its prompts
and control flow are unchanged. In `eval/`:

| File | Job |
|---|---|
| `experiment.py`, `experiment.yaml` | Runner and settings; resumes from saved results |
| `arms.py` | The five arms |
| `spend.py` | Hard cap, retries, per-run cost tally |
| `judging.py`, `analysis.py` | Two-order judging; intervals and decision rule |
| `tasks.py`, `coding_tasks.py` | 48 core prompts plus 4 separate pilot prompts |
| `sandbox.py`, `sandbox_child.py` | Runs model-written code without file, network or process access |

Ablations are not built yet, since they only run if the charters matter.

## Cost estimate

List prices on 2026-12-22 per 1M tokens in/out: worker $0.15/$0.60 on DeepSeek's
endpoint; web search about $0.007 per request. A harness run is assumed to cost
$0.02-$0.04. Judging now costs more than generating the answers.

| Stage | Contents | Estimate | Hard cap |
|---|---|---|---|
| Pilot | 4 prompts, all arms, all judges | $1-2 | $4 |
| Core: answers | 48 prompts x 5 arms | $3-7 | |
| Core: judging | up to 576 calls | $7-12 | |
| **Core total** | | **$10-19** (pilot suggests $6-9) | **$12** |
| Ablations (conditional) | 24 prompts x 7 syntheses, 288 judge calls | $2-5 | $6 |

Token counts are assumptions, mostly about hidden reasoning tokens. The pilot
replaces them with measurements, and the core run waits for a second approval.
Pilot results check the plumbing only and are not used to tune prompts or charters.

    ./venv/bin/python -m eval.experiment pilot           # show the plan, spend nothing
    ./venv/bin/python -m eval.experiment pilot --spend   # run it

## Order of work

1. ~~Code changes and offline tests.~~ Done.
2. ~~Write the prompts, tests and answer key.~~ Done; frozen when the core run starts.
3. Pilot, then a revised cost estimate. **Stop for approval.**
4. Core run and analysis.
5. Ablations, if the decision rule calls for them.
6. Update `FINDINGS.md` and draft the public write-up, whatever the result.
