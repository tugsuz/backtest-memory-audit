---
name: memory-audit
description: How to audit a backtest in which a language model reads old texts, to find out how much of its result the model has from memory. Use it when a team hands over texts, outcomes and a question and asks whether their backtest can be trusted.
---

# Running a memory audit

The numbers come from the tools. Never work out a number yourself, and never
state one that is not in `results`.

## 1. Load the case

- `list_files`, then `preview_file` for each data file. Look for the delimiter,
  the column names and how the dates are written.
- `write_case` with the mapping. If it says that something does not fit, read
  the message, fix that one thing and call it again. Do not guess twice in a
  row: preview the file again first.
- Read what `write_case` returns. Texts that were left out, and why, belong in
  the memo. If there are fewer than 30 texts, or fewer than 5 with a higher or
  a lower outcome, there will be no verdict. Run no check: go to the memo and
  say what is missing.
- If the folder already has a `case.json`, `describe_case` shows what the team
  wrote. Use it as it is.
- If a column could be used as a group (what a careful reader takes from the
  text without memory, such as the decision of a meeting), use it. If you are
  not sure what a column means, leave it out and say so in the memo.

## 2. Plan the money before spending any

- `estimate` with no list shows every check, from cheap to dear, and what is
  left of the budget.
- Two checks decide the verdict: `date_only` and `usual`. If the budget does
  not cover both, call `ask_for_budget` for the missing amount and say what it
  buys. One request, with the number from the estimate.
- Do not ask for the dear check (`hidden`) at the start. Its price is only
  worth it once the cheap checks have shown memory.

## 3. Run the two checks that decide

`date_only` first, then `usual`. Read `verdict_so_far` after each.

## 4. Decide what else is worth its price

- **memory_found.** The team will ask whether a fix helps. `no_date` and `told`
  are cheap: run both. If the budget does not cover them, ask once for the
  missing amount. `hidden` is dear: ask for its budget once, with the estimate,
  and say that it tests whether hiding the texts protects the backtest. If the
  person says no to a request, do not ask for the same thing again.
- **no_memory_seen.** Run `dating`. If the budget does not cover it, ask once.
  If the model can date the texts although the date alone gave it nothing, say
  so. Quote the power of the date check from `results`: no sign of memory is
  not proof.
- **no_result.** Stop. There is nothing that memory would have to explain.
- **too_few.** Stop.

## 5. Write the memo

- The verdict is the one in `results`, word for word. It is not yours to
  change.
- Call `results` first. Two to six numbers, each with its path there. If the
  date check was run, one of them must be
  `checks.date_only.right_balanced_percent`. With `no_memory_seen`, one must be
  from `power_of_the_date_check_percent`. With `too_few`, quote `case.texts`,
  `case.higher` and `case.lower`.
- `cannot_say`: one reader model was tested. Old texts only. A remedy that is
  still better than shuffled outcomes can be honest reading, so it is not
  called memory. Hiding also removes content.
- `not_run`: every check that was not run, with the reason (not needed, or not
  granted).
- `next_step`: one thing the team can do. Examples: test on texts released
  after the model's training ended; use the trading model itself as the checker
  when hiding; get more texts if the power was low.
- Plain words. No claim that memory is "ruled out" or "proved".
