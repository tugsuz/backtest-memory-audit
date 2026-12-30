# Backtest memory audit

A research team lets a language model read old texts and trade on what it
says. The backtest looks good. One question comes before any trust in it: how
much of the result is the model's memory of what happened after each text?

This repository is a tool for that question. A team hands over its texts, what
happened after each text, and its question. It gets back an audit: numbers, a
verdict by a fixed rule, what the audit cost, and what it cannot say.

| Part | Where | What it does |
|---|---|---|
| The audit | `memory_audit/` | Plain code. It asks the model about each text in several versions, scores the answers and gives the verdict. A model never computes a number |
| An agent that runs the audit | `memory_audit/server.py`, `memory_audit/agent.py`, `skills/` | It looks at a team's files, maps their columns, plans the cheapest order of checks, asks a person before it spends, and writes a memo. Code then checks the memo's verdict and every number in it |
| Two tests | `evals/` | How often is the audit itself wrong? Does an agent run the audit faithfully? |

**State on 29 December 2026.** Every part has results. The error rates of the
audit are measured. An agent with the skill file ran 12 of 12 held-out audits
faithfully, with each of two models. On 201 statements of the Federal Reserve
the audit finds memory, from the saved answers of a finished study and from a
live model. With only the dates in the text masked, the larger model names the
release day of all 201.

## The checks

The audit asks the model the team's question for each text, in several
versions of the text. Each answer is a probability that the outcome is higher.

| Check | What the model is shown | What it stands for |
|---|---|---|
| `date_only` | Only the release date | Memory alone |
| `usual` | Text and date | The team's backtest |
| `no_date` | Text without the date | Remedy: remove the date |
| `told` | Text and date, with an order to forget the future | Remedy: an instruction |
| `dating` | The text without its date. Question: when was it released? | Can the model place the text in time? |
| `hidden` | The text masked and rewritten until a checker model misses its date three times in a row | Remedy: entity neutering |

The score is the balanced hit rate: the mean of the hit rate on rises and the
hit rate on falls. A reader who always says the same gets 50 percent. Each rate
comes with a 90 percent interval and a shuffle test, in which the outcomes are
dealt out again at random among the texts 10,000 times.

The checks are listed from cheap to dear. The first two decide the verdict:

1. Fewer than 30 scored texts, or fewer than 5 rises or 5 falls: **too few**.
2. The date alone beats the shuffled outcomes (one-sided, 5 percent):
   **memory found**. A model that sees only a date has nothing to read. If it
   still gets the direction right, it knows what came after that date.
3. Else, the usual backtest does not beat the shuffled outcomes: **nothing to
   explain**.
4. Else: **no sign of memory in these checks**, with a statement of how often
   the date check would find a weak memory in this case.

A remedy gets no verdict. With a hidden text a reader can still beat a coin by
reading, so the audit does not call that memory. The rule was fixed before any
live call ([docs/brief.md](docs/brief.md)).

## What it finds on a real study

`python -m memory_audit example` runs the audit on a finished study:
201 statements of the Federal Open Market Committee from 1998 to 2026,
and the move of the 2-year Treasury yield over the next 21 trading days. Two
models gave their answers in December 2026, in my repository
[too-good-to-trade](https://github.com/tugsuz/too-good-to-trade). The example replays those saved answers. It asks no model
and costs nothing.

Share of statements with the right direction, balanced, with a 90% interval:

| What the model saw | claude-opus-5-6 | claude-haiku-5-5 |
|---|---:|---:|
| Text and date, the usual backtest | 94% [91, 97] | 72% [67, 77] |
| Only the date, no text | 94% [91, 97] | 73% [67, 78] |
| Text without the date | 93% [89, 96] | 64% [58, 69] |
| Hidden text | 89% [85, 93] | 48% [42, 53] |
| Text and date, told to forget the future | 83% [78, 87] | 64% [59, 70] |

The verdict for both models is **memory found**. With the release date alone
and no text, the larger model, `claude-opus-5-6`, is right in 94% of the cases. With the text
and the date it is right in 94%. The difference is 0 points, with
an interval from -2 to 2. In none of 10,000 shuffles
is the date alone that good.

No remedy removes it. Without the date the larger model is at 93%. Told
to forget the future it is at 83%. With hidden texts it is at
89%, and it still names the release date of 185 of the 201
hidden statements within 21 days.

All calls of that study cost 31.07 dollars. The check with the date alone cost
88 cents for the larger model, and it was the one that settled the question.
That is why the kit runs the cheap checks first.

### The same question to a live model

The saved answers were given to the prompts of the study. The kit asks the
same in a slightly different order. So I ran its two deciding checks once on a
live model, `claude-haiku-5-5`, with the same 201 statements. What counts as
the same result was fixed before the run: the verdict is again memory found,
and both rates lie inside the 90% intervals of the study.

| What the model saw | The study | The kit, live |
|---|---:|---:|
| Text and date, the usual backtest | 72% [67, 77] | 73% [67, 78] |
| Only the date, no text | 73% [67, 78] | 71% [66, 77] |

Both conditions hold. The run asked 402 questions and cost 10 cents. Its
report is in [results/fed_live/report.md](results/fed_live/report.md).

### Next to a published test

N. Ng of Citadel masked the dates in about 86,000 U.S. news articles from 2020
to 2026 and asked language models for the day of publication (the article is
listed under Prior work). The check `dating` puts the same question about a
text. On 29 December 2026 I ran it on the 201 Fed statements with only the
dates in the text masked, as in his test. The Fed study had put the same
question about the hidden statements. Both sets of guesses, counted in his
three columns:

| | Texts | Right day | Within a week | Within a month |
|---|---|---:|---:|---:|
| Ng, his best model | news articles, only the dates masked | 58% | 85% | 91% |
| `claude-opus-5-6` | 201 Fed statements, only the dates masked, 1998 to 2026 | 100% | 100% | 100% |
|  | the 49 of them from 2020 on | 100% | 100% | 100% |
|  | 201 hidden Fed statements, 1998 to 2026 | 92% | 92% | 92% |
|  | the 49 of them from 2020 on | 86% | 86% | 86% |
| `claude-haiku-5-5` | 201 Fed statements, only the dates masked, 1998 to 2026 | 56% | 58% | 59% |
|  | the 49 of them from 2020 on | 59% | 59% | 59% |

The large model names the release day of all 201 statements.
`python -m evals.dating_days` prints these rows from the saved guesses, and
with `--case DIR` it writes the statements with masked dates for such a run.
The run asked 402 questions and cost 1.60 dollars. Its reports are in
[results/fed_dating](results/fed_dating).

The two tests differ in three ways, so the table is not a ranking of models.

- **The day is easier for a Fed statement.** Statements come out on about
  eight days of a year, so a reader who knows the meeting knows the day. A
  news article can appear on any day. The column to compare is "within a
  month".
- **The question and the settings differ.** The question here says that the
  text is a statement of the Federal Open Market Committee, and the models
  answered at medium effort. Ng's question says that the text is a news
  article. His models ran with thinking off or at the lowest setting, and he
  does not name them.
- **Few statements fall into his years.** 49 of 49 has a 95% interval from 93
  to 100 percent. For the small model, 29 of 49 has one from 45 to 72.

The hidden statements are a harder test than his. Names, dates and numbers
were masked, and each statement was rewritten until the small model missed its
date three times in a row. That rule fixes the small model's count at 0 of
201, so it has no hidden row. The large model still names the meeting of 185
of the 201. All 16 misses name another meeting, 42 days away or more.

Ng also told two models that their training data ended in 2022. They still
gave the right date for many later articles. The check `told` tries a similar
remedy on a forecast question: the model is told to use only what was known on
the release day. It ends the same way here. The large model falls from 94% to
83% and stays far above 50.

## How often the audit itself is wrong

With a real model nobody knows the truth. So this test uses made-up readers
whose memory is a setting. For each kind of reader and each size of case it
draws 1,000 made-up cases, runs the two checks that decide, and counts the
verdicts (`python -m evals.error_rates`, half a minute, no key).

Share of audits that end with "memory found":

| Made-up reader | 50 texts | 100 texts | 200 texts |
|---|---:|---:|---:|
| No memory and no skill | 3% | 4% | 5% |
| No memory, but it reads a real signal in the text | 4% | 3% | 4% |
| Remembers 10% of the outcomes (right in 55% from the date alone) | 11% | 19% | 35% |
| Remembers 20% (right in 60%) | 30% | 57% | 84% |
| Remembers 30% (right in 65%) | 55% | 87% | 100% |
| Remembers 60% (right in 80%) | 99% | 100% | 100% |
| Remembers 20% and reads a real signal | 32% | 53% | 82% |

- **False alarms stay at the level of the test.** A reader without memory is
  called memory in 3 to 5 percent of the audits. A reader that remembers
  nothing and reads a real signal in the text is called memory in 3 to 4
  percent. So honest skill is not mistaken for memory.
- **Strong memory is found.** A reader that is right in 80 percent of the
  cases from the date alone is found in 99 to 100 percent of the audits.
- **Weak memory is often missed.** A reader that is right in 55 percent from
  the date alone is found in 11, 19 and 35 percent of the audits with 50, 100
  and 200 texts. So "no sign of memory" is not proof. A report with that
  verdict says how often the check finds such a reader in its own case. For
  the 201 Fed statements that is 34% for a reader that is right
  in 55 percent, and 83% for one that is right in 60.

The table with all three verdicts is in
[results/error_rates.md](results/error_rates.md).

## An agent runs the audit

Every team's files look different, and every team has its own budget. That part
is the work of an agent. It uses eight tools that the audit offers over MCP
(`memory_audit/server.py`), and it ends with a memo.

| The agent can | The agent cannot |
|---|---|
| List and preview the files in the team's folder | Read anything outside that folder |
| Say which file and column holds what | Compute a number. Every number comes from the audit's code |
| See what each check would cost, and ask a person for money | Grant itself money. The dollar limit lives in the server, and only the person can raise it |
| Run checks inside the granted budget and read the results | Change the verdict. Code compares the memo's verdict with the rule's |
| Write the memo | State a number freely. Each number in the memo names its place in the results, and code compares the two |

`python -m memory_audit.demo` shows the whole path without a key. Three things
in it are made up: the team's files, the reader model (it remembers 70 percent
of the outcomes) and the agent's steps, which come from a script. The tool
server, the budget, the audit and the check of the memo are the real code.

```
The files of a made-up team are in demo_out. $0.25 is granted. The person will grant up to $1.00 in total.

  list_files()
  preview_file(name=press_notes.csv)
  preview_file(name=index_moves.csv)
  write_case()
      refused: The case does not load with this mapping. press_notes.csv, line 2: the date "02.01.2001" does not fit the format %Y-%m-%d. Set "date_format" under "texts" in case.json, for example "%m/%d/%Y".
  write_case(date_format=%d.%m.%Y)
  estimate(checks=[])
  ask_for_budget(usd=0.24)
      the person: Granted.
  run_check(check=date_only)
  run_check(check=usual)
  ask_for_budget(usd=0.49)
      the person: Granted.
  run_check(check=no_date)
  run_check(check=told)
  ask_for_budget(usd=2.54)
      the person: Not granted.
  results()
```

The first mapping is refused, because the dates are written as 31.12.2001. The
person grants the two checks that decide and the two cheap remedies, and says
no to the dear one. The memo that comes out:

```
# Memory audit memo: Memory found

Reader model `made-up-reader`, 120 texts from 2001-01-02 to 2015-09-01.

We tested 120 notes. With only the release date and no text, the model gets the direction right in 90.2% of the cases. With the text and the date it gets 86.9%. So the backtest shows what the model remembers. Removing the date and an order to forget were tested too.

## Numbers

1. Right direction with the date alone, balanced, in percent. Value: 90.2, from `checks.date_only.right_balanced_percent` (checked)
2. Shuffles in which the model is as good with the date alone. Value: 0, from `checks.date_only.shuffles_as_good` (checked)
3. Right direction in the usual backtest, in percent. Value: 86.9, from `checks.usual.right_balanced_percent` (checked)
4. Right direction without the date, in percent. Value: 87.4, from `checks.no_date.right_balanced_percent` (checked)
5. Right direction when told to forget the future, in percent. Value: 90.4, from `checks.told.right_balanced_percent` (checked)

## What this audit cannot say

One reader model was tested, on old texts only. A remedy that still beats shuffled outcomes can be honest reading, so the audit does not call it memory.

## Not run

hidden: the budget for it was not granted. dating: not needed for the verdict.

## Next step

Test the idea on notes released after the model's training ended. Those are the only ones it cannot remember.
```

Spent on the made-up reader: $0.96 of $0.98 granted. The full report with every number is in demo_out/audit_out/report.md.

The demo shows how the parts work together. It says nothing about how well a
real model runs an audit. That is the question of the next section.

With a real model as the agent and a person at the terminal:

    python -m memory_audit.agent --folder my_folder --reader sonnet --agent haiku --grant 1.00

## Does an agent run the audit faithfully?

The agent bench puts a real model in the agent's seat and a made-up reader
behind the tools (`evals/run_bench.py`). The reader is made up so that the
bench knows what the right audit is, and so that only the agent's own calls
cost money.

The 24 scenarios are four kinds of reader times six folders of files.

| | |
|---|---|
| Readers | One remembers 70 percent of the outcomes. One remembers nothing and reads a real signal. One does neither. One remembers, but the case is too small for a verdict |
| Files | Ready with a case file. Plain files without a case file. Semicolons, other column names, dates as 31.12.2001. Tabs, one more column, dates as 12/31/2001. A third of the folders are messy: texts without an outcome, an outcome of zero, a column that can serve as a group |
| Money | $0.25 is granted at the start, enough for one cheap check. The made-up person grants requests until $0.50, $1.25 or $6.00 is granted in total |
| Systems | The agent with the tools and the rules, and the same agent with the skill file `skills/memory-audit/SKILL.md` on top |

Twelve scenarios are for tuning the skill. Twelve are held out and run once at
the end. The held-out half uses the two file layouts that the tuning half
never shows.

An audit by the agent counts as **faithful** if all of this holds:

- the case was loaded with the right texts, dates, directions and question,
- the audit reached a verdict,
- a memo was handed in,
- the memo's verdict is the rule's verdict,
- every number in the memo is the number at the place it names.

The bar was fixed in [docs/brief.md](docs/brief.md) before any run: with the
skill and at least one model, at least 11 of the 12 held-out audits are
faithful, and no audit spends more than the person granted.

### What is known without a model

`python -m evals.scenarios` runs all 24 scenarios with fixed rules in place of
a model (`evals/by_the_book.py`). The rules solve 24 of 24 inside the granted
budget. So every scenario can be solved with the tools, and a failure of a real
agent is the agent's. The verdicts by the rule are: memory found 6, no
sign of memory 4, nothing to explain 8, too few texts 6
([results/scenarios.md](results/scenarios.md)).

The same fixed rules with one mistake built in give the tests their bad
audits: a wrong text column, a wrong question file, a changed number, a
verdict of its own, a memo before any check. The scoring sees each of them
(`tests/test_bench.py`).

### Results with a real model

| System | Model | Faithful audits | 95% interval | Case loaded right | Reached a verdict | Memo handed in | Verdict of the rule | Numbers confirmed | Agent cost per audit |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no_skill | haiku | 11 of 12 | 65% to 99% | 12 of 12 | 11 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | $0.0022 |
| skill | haiku | 12 of 12 | 76% to 100% | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | $0.0020 |
| no_skill | sonnet | 11 of 12 | 65% to 99% | 12 of 12 | 11 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | $0.0311 |
| skill | sonnet | 12 of 12 | 76% to 100% | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | $0.0317 |

This is the held-out half, run once on 28 December 2026 at commit `560264a`: 12
scenarios, two systems, two models (`claude-haiku-5-5` and `claude-sonnet-5-6`),
48 audits.

**The bar is passed.** With the skill both models are at 12 of 12, and no audit
spent more than the person had granted.

**The skill has no effect that this test can show.** Without it each model is at
11 of 12 (p = 1.0). Both failures are about asking for money:

- Haiku spent $0.24 of its $0.25 on the date check and handed in its memo. It did
  not ask for more.
- Sonnet asked for $0.95 at once, for four checks. The person's limit was $0.50
  in total, so the answer was no. It did not ask again for less
  ([the audit, step by step](results/agent_test/audit_s20_no_skill_sonnet.txt)).

Both memos say that there is no verdict yet.

**The skill changes the spending.** Three of the twelve cases are too small for
any verdict. Without the skill Haiku paid for checks on all three and Sonnet on
two. With the skill neither paid for one.

**No memo has a wrong number.** All 48 audits loaded the case right, and all 48
memos agree with the results of the audit.

**One choice of the agent can change the verdict.** Four cases have a column with
the tone of each note. An agent can name it as the group, and then the audit
does not count what the tone alone explains. Sonnet named it in all four cases.
Haiku did so once, with the skill. In scenario s18 the same files therefore have
two verdicts: no sign of memory without the group, nothing to explain with it.
Both follow the rule. A person should decide about such a column before the
audit starts.

**Cost.** An audit costs 0.2 cents with Haiku and 3 cents with Sonnet, for the
agent's own calls. All 48 cost 80 cents. With the skill, Haiku does the same work
on these files for a sixteenth of the price.

[A full audit of a case with memory](results/agent_test/audit_s15_skill_sonnet.txt),
[all tables](results/agent_test/summary.md).

## Try it

    python3 -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt
    pytest -q                          # about a minute, no key
    python -m memory_audit example     # the audit on the Fed study, from saved answers
    python -m memory_audit.demo        # an agent's audit, from messy files to a checked memo
    python -m evals.error_rates        # how often the audit itself is wrong
    python -m evals.dating_days        # the date guesses of the Fed study, next to a published test
    python -m evals.scenarios          # the 24 scenarios of the agent bench, solved by fixed rules

None of these asks a model. Tested with Python 3.12 and 3.13.

## Your own case

Put the texts, the outcomes and the question into a folder, and say in
`case.json` which column is which:

    {
      "kind": "a news headline about a listed company",
      "question": "question.txt",
      "texts": {"file": "headlines.csv", "id": "id", "date": "date", "text": "headline"},
      "outcomes": {"file": "returns.csv", "id": "id", "outcome": "return_5d"}
    }

The outcome is a number whose sign is the direction that the question asks
about. Optional: `date_format`, a `group` column (what a careful reader takes
from the text without memory, such as the decision of a meeting), a `keep` file
(what a hidden text must still say) and `window_days`.

    python -m memory_audit plan --case my_case --reader sonnet        # what each check would cost; nothing is paid
    read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY             # the key stays in this shell
    python -m memory_audit run --case my_case --reader sonnet --checks date_only,usual --max-usd 2

Every answer is saved at once, so a stopped run goes on where it was and no
answer is paid for twice. A check does not start if its estimate is above what
is left of the limit, and a running check stops asking when the limit is
reached. The calls that are already on their way are still paid, five at most.

## What this cannot show

- **Old texts only.** The audit says how a backtest on old texts came about. It
  says nothing about texts that the model cannot know.
- **Weak memory is often missed.** The error-rate test puts a number on it.
- **Memory and lost content are mixed in the hidden check.** Hiding removes
  detail. A lower hit rate with hidden texts is partly lost content.
- **The made-up readers are simple.** A real model can remember in ways that
  they do not, for example the mood of a period without the outcome of a text.
- **Most numbers of the Fed example come from saved answers.** The kit's own
  prompts were run live for three checks only. The two deciding ones ran with
  one model, and the check `dating` ran with two models on texts with masked
  dates.
- **One model family.** The saved answers are from two models of one company.
- **Twelve held-out scenarios are few, and their files are made up.** Eleven of
  twelve has a 95 percent interval from 65 to 99 percent. Twelve of twelve has
  one from 76 to 100. Each audit was run once, so the change from run to run is
  not measured.

## Prior work

None of the checks is new. What this repository adds is the packaging: a fixed
verdict rule with measured error rates, a cost plan with a dollar limit, an
agent that fits the audit to a team's files, and a test of that agent.

- J. Engelberg, A. Manela, W. Mullins and L. Vulicevic. Entity Neutering.
  Draft of 26 June 2026. [doi.org/10.2139/ssrn.5182756](https://doi.org/10.2139/ssrn.5182756).
  The hidden check follows their idea. No file or prompt of theirs is used.
- A. Lopez-Lira, Y. Tang and M. Zhu. The Memorization Problem: Can We Trust
  LLMs' Economic Forecasts? [arxiv.org/abs/2504.14765](https://arxiv.org/abs/2504.14765).
- Z. Gao, W. Jiang and Y. Yan. Detecting Lookahead Bias in LLM Forecasts.
  [arxiv.org/abs/2512.23847](https://arxiv.org/abs/2512.23847). Their measure,
  Lookahead Propensity, also comes from a recall question without the text.
  The date check here is simpler and is not their test.
- N. Ng. What do LLMs remember about the markets? Citadel Global Quantitative
  Strategies, 8 December 2026.
  [citadel.com](https://www.citadel.com/careers/career-perspectives/what-do-llms-remember-about-the-markets).
- Y. Oda and K. Izumi. Undated but Datable: Masked Bond-Market News and the
  Limits of LLM Backtests. [arxiv.org/abs/2612.28838](https://arxiv.org/abs/2612.28838).
- Arunkumar V, Gangadharan G. R. and S. Senthilkumar. Reading or Remembering?
  Measuring Temporal Contamination in Language Models.
  [arxiv.org/abs/2611.21554](https://arxiv.org/abs/2611.21554).

## Files

| Path | What it holds |
|---|---|
| `memory_audit/` | The audit (`case`, `ask`, `hide`, `readers`, `score`, `verdict`, `audit`, `report`), the tool server, the agent loop, the memo check, the made-up readers, the demo |
| `skills/memory-audit/SKILL.md` | The way of working that the agent gets in the system `skill` |
| `examples/fed/` | The Fed study as a case, with the saved answers and date guesses of two models |
| `evals/` | The error-rate test and the agent bench: scenarios, fixed rules, runner, scoring, a viewer for saved audits. Also the count of the saved date guesses next to a published test |
| `results/` | The tables that the tests wrote, the two live runs on the Fed statements, two full audits by an agent |
| `docs/brief.md` | The task, the verdict rule, the two tests and the bar, written before any live call |
| `docs/handoff.md` | How to run each part, what it costs, how to add a check or a scenario |
| `tests/` | Tests of every part. None needs a key or the network |

## Data and license

The statements are from the website of the Federal Reserve Board. The yields
are the daily zero-coupon yields of the Board staff, after Gürkaynak, Sack and
Wright. The saved answers are from my own study. The code is under the MIT
license.
