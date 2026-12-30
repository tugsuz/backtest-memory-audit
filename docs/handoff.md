# Handoff notes

For whoever runs, changes or takes over this repository. The reasons behind the
design are in [brief.md](brief.md). This file is about how to work with it.

## What runs without a key

| Command | Time | What it does |
|---|---|---|
| `pytest -q` | about a minute | Tests of every part, with made-up readers and scripted agents |
| `python -m memory_audit example` | 10 seconds | The audit on the Fed study, from saved answers. Writes a report per model into `examples/fed/results/` |
| `python -m memory_audit.demo` | 3 seconds | An agent's audit on made-up files, with a script as the agent. Writes into `demo_out/` |
| `python -m evals.error_rates` | half a minute | The error rates of the verdict rule. Writes `results/error_rates.*` |
| `python -m evals.scenarios --write results` | 15 seconds | All 24 scenarios of the agent bench, run by fixed rules. Writes `results/scenarios.*` |
| `python -m evals.dating_days` | a second | The saved date guesses of the Fed study in the three columns of a published test. With `--case DIR` it writes the Fed case with only the dates in its texts masked |

Setup: Python 3.12 or 3.13, `pip install -r requirements.txt`. The versions
are pinned.

## What costs money

Two different things cost money. Keep them apart.

**1. The reader's calls in a real audit.** `python -m memory_audit run` and
`python -m memory_audit.agent` ask the reader model about every text.
`python -m memory_audit plan` prints the price of each check first and pays
nothing. For the Fed study the calls were: date alone 88 cents for 201
statements with the larger model, and 31.07 dollars for everything with two
models, of which the hidden check was the largest part. The check `dating` on
the 201 statements cost 1.52 dollars with the larger model and 8 cents with
the smaller one.

**2. The agent's own calls in the agent bench.** The reader there is made up
and free. Only the model that runs the audit is paid.

| Command | Audits | Paid on 28 December 2026 | Limit in the command |
|---|---:|---:|---:|
| `python -m evals.run_bench --out OUT --phase pilot` | 12 | $0.25 | $2 |
| `python -m evals.run_bench --out OUT --phase tune --models haiku` | 24 | $0.05 | $6 |
| `python -m evals.run_bench --out OUT --phase test --final` | 48 | $0.80 | $6 |

Nearly all of it is `sonnet`: an audit costs 3 cents with `sonnet` and 0.2 cents
with `haiku`.

The limit counts the agent's calls of one command. When it is reached, no
further call is sent, the calls on their way are still paid, and the audits
that were cut are run again from their start at the next command. One audit
stops by itself when its agent has cost $0.75.

## The key

The key lives in the shell and nowhere else:

    read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY

Nothing in this repository reads a key from a file, and nothing writes one. The
live client saves answers in `cache.jsonl` without the key
(`tests/test_live.py` checks that). Do not paste a key into a chat, an issue or
a commit.

## Running the agent bench

    OUT="$HOME/memory-audit-runs"                # outside the repository
    python -m evals.run_bench --out "$OUT" --phase pilot
    python -m evals.show "$OUT/pilot/records"            # one line per audit
    python -m evals.show "$OUT/pilot/records" --wrong    # the audits that are not faithful, step by step

1. **Pilot.** Three tuning scenarios, both systems, both models. It shows
   whether the loop works with a real model, and what an audit costs.
2. **Tune.** The twelve tuning scenarios. Read the audits that are not
   faithful with `python -m evals.show`: every tool call and its answer is
   saved. Change `skills/memory-audit/SKILL.md`, not the scoring. Give every
   round of tuning its own folder (`--out "$OUT/round2"`), so that old and new
   runs do not mix. `--only s03,s05` runs single scenarios.
3. **Test.** `--phase test --final`, once, from a clean commit. The runner
   refuses if files differ from the last commit, so that the results belong to
   one commit.
4. **Tables.**
   `python -m evals.score_bench --records "$OUT/test/records" --write results/agent_test`
   writes `summary.md` and `summary.json`.

Each audit is one file in `OUT/<phase>/records/`. A file that exists is not run
again, so a stopped command goes on with the same command. The made-up files of
the audits are written to a temporary folder and removed at the end.

What a record holds: the scenario, the system and the model, every step
(model answers, tool calls, tool answers), the memo, the check of the memo,
which parts of the case were loaded right, the checks that were run, every
budget request and its answer, the money of the reader and of the agent, the
commit of the code.

## Where an audit saves its work

In `audit_out/` inside the case folder, or in the folder given with `--out`:

| File | What it is |
|---|---|
| `cache.jsonl` | Every answer of a live model, written at once. This is what makes a stopped run cheap to go on |
| `state.json` | The answers by check, the date guesses, the hidden texts |
| `answers.csv` | The answers as a table: id, date, version, answer |
| `results.json` | Every number and the verdict |
| `report.md` | The report as text |

A folder holds the audit of one reader model. For another model use another
folder; the audit says so if the folder does not fit.

## How to change things

**A new check.** Add its name to `CHECKS` in `memory_audit/audit.py` in the
order of its price, a line to `WHAT`, its prompt version to
`memory_audit/ask.py`, and a row to `memory_audit/report.py`. The verdict rule
uses only `date_only` and `usual`, so a new check is a remedy and gets no
verdict. Add a behaviour for it to the made-up reader in
`memory_audit/simulate.py`, or the tests cannot run it.

**The verdict rule.** It is in `memory_audit/verdict.py` and was fixed before
any live call. If it has to change: write the change with its date and reason
at the end of `docs/brief.md`, then run `python -m evals.error_rates` again and
put the new table into the README. A rule without measured error rates is not
worth more than an opinion.

**A new scenario.** `evals/scenarios.py` builds the list from `KINDS`,
`HALVES` and `LIMITS`. A new kind of reader is one line in `KINDS`. A new file
layout is a branch in `write_case` in `memory_audit/simulate.py` and its
mapping in `evals/by_the_book.py`. Then `python -m evals.scenarios` must still
solve every scenario, and `tests/test_bench.py` must still pass. Do not move a
scenario from the tuning half to the held-out half or back once a real run
exists.

**Another model as the agent.** `memory_audit/chat.py` holds the one function
that talks to the API and the prices. The prices were read on 27 December 2026.
Check them before a run.

**The numbers in the README.** `tests/test_readme.py` compares the tables and
the numbers of the README with what the code gives. If a result changes, the
test fails until the README says the new number.

## Known rough edges

- The kit's own prompts were run live for three checks only: `date_only` and
  `usual` with one model (`results/fed_live/`), and `dating` with two models
  on texts with masked dates (`results/fed_dating/`). The other numbers of the
  Fed example replay answers that were given to the prompts of the earlier
  study.
- The price of the hidden check is a guess before the run: two rounds per
  text. The Fed study needed two on average and nineteen at most.
- With a live reader the dollar limit can be passed by the calls that are
  already on their way, five at most. The made-up reader of the bench has a
  known price per call and stops exactly.
- The bench uses 2,000 shuffles per test in place of 10,000, to keep an audit
  short. The verdict of an audit in the bench is the verdict with 2,000.
- In the bench each audit is run once. It does not show how much an agent's
  result changes from run to run.
- The agent sees at most twelve lines of a file, each cut at 300 characters. A
  file whose first lines do not show its layout will be mapped wrong.
- The server keeps one audit per folder and one reader per audit. Two agents
  on one folder at the same time are not supported.
