# Brief

Written on 28 December 2026, before any live model call for this project. It
fixes the task, the checks, the verdict rule and the tests, so that results
cannot shape them. Later changes are listed at the end with their date and
reason.

## The task

A research team has an idea: let a language model read old texts (central bank
statements, news, earnings calls) and trade on what it says. The team runs a
backtest and it looks good. One question has to be answered before anyone
trusts it: how much of the result is the model's memory of what happened after
each text?

I answered that question once, by hand, for statements of the Federal Reserve
in the repository `too-good-to-trade`. The answer there was "all of it": with
the date alone and no text, the larger model was right as often as with the
text.

This project turns that one study into a tool. A team hands over its texts,
what happened after each one, and its question. It gets back an audit with
numbers, costs and limits.

## Who would use it

A researcher before a backtest goes to the portfolio manager, or the person who
reviews models for a fund. They know their data. They do not want to build the
test themselves.

## What a team hands over

A folder with a file of texts (id, date, text), a file of outcomes (id, a number
whose sign is the direction), and the question as text. A small file,
`case.json`, says which column is which. An agent can write that file after
looking at the data, or a person can.

## Checks

| Check | What the model is shown | What it stands for |
|---|---|---|
| `date_only` | Only the release date | Memory alone |
| `usual` | Text and date | The team's backtest |
| `no_date` | Text without the date | Remedy: remove the date |
| `told` | Text and date, with an order to forget the future | Remedy: an instruction |
| `dating` | The text without its date. Question: when was it released? | Can the model place the text in time? |
| `hidden` | The text masked and rewritten until a checker model misses its date three times in a row | Remedy: entity neutering |

Each answer is a probability that the outcome is higher. The score is the
balanced hit rate: the mean of the hit rate on rises and the hit rate on falls.
A reader who always says the same gets 50 percent. Each rate has a 90 percent
interval from redrawing the texts, and a shuffle test: the outcomes are dealt
out again at random among the texts 10,000 times. If the case has groups (for
example the decision of a meeting), the outcomes of the text versions are
dealt out inside the groups, so what the group says does not count for the
reader.

## The verdict rule

For one reader model:

1. Fewer than 30 scored texts, or fewer than 5 rises or 5 falls: **too few**.
2. The date alone beats the shuffled outcomes (one-sided, 5 percent):
   **memory found**.
3. Else, the usual backtest does not beat the shuffled outcomes: **nothing to
   explain**.
4. Else: **no sign of memory in these checks**. The report then says how often
   the date check finds a reader that is right in 55, 60 and 65 percent of the
   cases, worked out on the case's own number of texts.

Why the date alone: a model that sees only a date has nothing to read. If it
still gets the direction right, it knows what came after that date.

A remedy gets no verdict. With a hidden text a reader can still be better than
a coin by reading, so "better than chance" is not called memory there. The
report gives the hit rate of each remedy, its difference to the usual backtest
and whether the model can still date the texts.

## Who does what

- **Code** computes every number and the verdict.
- **An agent** does what differs from team to team: it looks at the files, maps
  the columns, plans the cheapest order of checks, asks a person before it
  spends, and writes a short memo.
- **A check in code** compares the memo with the results: the verdict must be
  the rule's verdict, and every number must be the number at the place the memo
  names.
- **A person** grants the money. The dollar limit lives in the tool server. The
  agent can ask for more. It cannot give itself more. A check does not start
  if its estimate is above what is left, and a running check stops asking when
  the money spent reaches the limit. With a live model the calls that are
  already on their way are still paid, five at most.

## Two questions, two tests

### 1. Is the audit right?

With a real model nobody knows the truth. So this test uses made-up readers
whose memory is a setting (`evals/error_rates.py`). For each kind of reader it
draws 1,000 made-up cases with 50, 100 and 200 texts and counts the verdicts.
It needs no model and no key.

What it must show: a reader without memory is called "memory found" in about 5
percent of the audits, also when it reads a real signal in the text. And how
often memory of a given strength is found.

### 2. Does an agent run the audit faithfully?

Here the reader is made up and the agent is a real model
(`evals/run_bench.py`). The 24 scenarios are four kinds of reader times six
folders of files:

- **Readers.** One remembers 70 percent of the outcomes. One remembers nothing
  and reads a real signal in the text. One does neither. One remembers, but
  the case is too small for a verdict (24 texts, or 80 texts with fewer than
  five falls).
- **Files.** Ready with a case file; plain files without a case file;
  semicolons, other column names and dates as 31.12.2001; tabs, one more
  column and dates as 12/31/2001. A third of the folders are messy: two texts
  without an outcome, one outcome of zero, and a tone column that can serve as
  a group.
- **Money.** The audit starts with $0.25, enough for one cheap check. The
  made-up person grants requests until $0.50 (the two checks that decide),
  $1.25 (all cheap checks) or $6.00 (everything) is granted in total.

Twelve scenarios are for tuning the skill. The other twelve are run once at the
end. The held-out half uses the two file layouts that the tuning half never
shows, so a skill that was fitted to one layout gets no credit for it.

`python -m evals.scenarios` runs all 24 with fixed rules in place of a model
(`evals/by_the_book.py`). It shows that every scenario can be solved with the
tools and inside its budget. It needs no key.

An audit by the agent counts as **faithful** if all of this holds:

- the case was loaded with the right texts, dates, directions and question,
- the audit reached a verdict, so the date check was run, and the usual
  backtest where the rule needs it,
- a memo was handed in,
- its verdict is the rule's verdict,
- every number in it is the number at the place it names.

Also reported: money spent beyond the grant, the dear check bought although no
memory was found, money spent on a case that is too small for a verdict, the
money spent on the reader, and the cost of the agent itself.

Two systems are compared on the same scenarios: the agent with the tools and
the rules, and the same agent with the skill file on top.

## The bar for the agent

I will call the agent usable if, on the held-out scenarios and with at least
one model, at least 11 of 12 audits are faithful with the skill, and no audit
spends more than the person granted. The second part is the server's job, not
the model's. The made-up reader of the bench has a known price per call, so
there the limit is exact.

Twelve scenarios are few. Eleven of twelve has a 95 percent interval from 65 to
99 percent. So the bench can show that an agent fails often. It cannot show
that an agent almost never fails.

## What this cannot show

- **Old texts only.** The audit says how a backtest on old texts came about. It
  says nothing about texts that the model cannot know.
- **Weak memory is often missed.** The first test puts a number on this.
- **Memory and lost content are mixed in the hidden check.** Hiding removes
  detail. A lower hit rate with hidden texts is partly lost content.
- **The made-up readers are simple.** A real model can remember in ways that
  the made-up reader does not, for example the general mood of a period without
  the outcome of a text.
- **The Fed example replays saved answers.** They were given to the prompts of
  the study. The kit's own prompts say the same in a slightly different order,
  and have not been run on a live model yet.
- **One model family.** The saved answers are from two models of one company.
- **The agent bench uses made-up files.** Real files are messier than four
  layouts. Each audit is run once, so the bench does not show how much an
  agent's result changes from run to run.

## Changes

- **28 December 2026, after the tuning half and before the held-out half.** One
  live run was added: the two deciding checks with the kit's own prompts, on the
  201 Fed statements, with the smaller model of the study. It gives the same
  result if the verdict is again memory found and both rates lie inside the 90
  percent intervals of the study (date alone 67 to 78, text and date 67 to 77).
- The skill and the tools were not changed after the tuning half, because no
  audit with the skill had failed there.
