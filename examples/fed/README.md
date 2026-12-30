# Example: Fed statements and the 2-year Treasury yield

This folder is a finished study in the layout of a case. `python -m memory_audit example`
runs the audit on it from saved answers. No model is asked, so it needs no key
and costs nothing.

## Where it comes from

The forecast test of the repository `too-good-to-trade`. There, two models read
201 statements of the Federal Open Market Committee from 1998 to 2026. After
each one they gave the probability that the 2-year Treasury yield would be
higher 21 trading days later. The rules of that test were fixed before any
answer was compared with the market.

`build_from_study.py` made the files here from the files of that test.

| File | What it is |
|---|---|
| `case.json` | Names the files and columns of the case |
| `texts.csv` | The 201 statements with their release dates and web addresses |
| `outcomes.csv` | The move of the 2-year yield over the next 21 trading days, in basis points, and the decision of the meeting (raise, cut or hold) |
| `question.txt` | The question |
| `keep.txt` | What a hidden statement must still say |
| `recorded/answers.csv` | Every saved answer: 201 statements, 5 versions, 2 models |
| `recorded/hidden.jsonl` | The hidden version of each statement, with the number of rounds it took |
| `recorded/date_guesses.csv` | The date that each model guessed for each hidden statement |
| `recorded/date_guesses_plain.csv` | The date that each model guessed for each statement with only the dates in its text masked. A later run with the kit, on 29 December 2026 |

## What to know before reading the numbers

- The answers were given in December 2026 to the prompts of the study. The prompts of this kit say the same in a slightly different order. So the example replays answers. It does not show that the kit's own prompts give them.
- The hit rates are the ones of the study, digit for digit. An interval can differ by a point at one end, because the texts are redrawn with other random numbers.
- The study did not ask the models to date a statement in its plain form. So the check `dating` is not part of this example. A later run with the kit asked it, with the dates in the text masked: the large model names the release day of all 201 statements, and still that of 185 of the 201 hidden ones. `python -m evals.dating_days` counts both.
- The checker of the hidden texts was the small model. For the small model the date guess here is the first of its last three guesses, all of which missed. That is the rule that ends the loop, so "0 of 201" says nothing new about it.
- The study also showed each statement as a card with twelve fixed fields. A card is special to Fed statements, so the kit has no such version.

## Sources

The statements are from the website of the Federal Reserve Board. The yields
are the daily zero-coupon yields of the Board staff, after Gürkaynak, Sack and
Wright. The answers are from Claude Opus 5.6 and Claude Haiku 5.5. Claude
Sonnet 5.6 wrote the hidden texts.
