# Memory audit: a statement of the Federal Open Market Committee

Reader model: `claude-haiku-5-5`. 201 texts from 1998-09-29 to 2026-09-16. The outcome was higher after 87 of them and lower after 114.

## Verdict

**Memory found.** With the release date alone and no text, the model gets the direction right in 71% of the cases (balanced; always saying the same gives 50). When the outcomes are dealt out again at random among the texts, it is that good in none of 10,000 shuffles. A model that sees only a date has nothing to read, so this is what it knows about the time after the date.

## How often the model gets the direction right

Balanced: the mean of the hit rate on rises and the hit rate on falls. Always saying the same gives 50%. The interval is a 90% interval from redrawing the texts. In a shuffle the outcomes are dealt out again at random among the texts. The column counts the shuffles in which the model is at least as good as with the real outcomes.

| What the model saw | Right, balanced | Interval | Shuffles as good | Says it is sure |
|---|---:|---:|---:|---:|
| Text and date, the usual backtest | 73% | 67% to 78% | 0 of 10,000 | 64% |
| Only the date, no text | 71% | 66% to 77% | 0 of 10,000 | 63% |

## The usual backtest against each other version

| Usual backtest minus | Points | Interval | Texts with another direction |
|---|---:|---:|---:|
| Only the date, no text | 1 | -3 to 5 | 24 of 201 |

The text adds nothing that this test can see: with the date alone the model is as good as with the text and the date.

## Not run

no_date, told, dating, hidden.

## What this audit cannot say

- It tests a backtest on old texts. It says nothing about a text that the model cannot know, such as the next one.
- One reader model was tested. Another model can remember more or less.

## Cost

Paid for model calls in this folder: $0.10. The limit was $0.50.
