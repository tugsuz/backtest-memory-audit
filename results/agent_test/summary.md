| System | Model | Faithful audits | 95% interval | Case loaded right | Reached a verdict | Memo handed in | Verdict of the rule | Numbers confirmed | Agent cost per audit |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| no_skill | haiku | 11 of 12 | 65% to 99% | 12 of 12 | 11 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | $0.0022 |
| skill | haiku | 12 of 12 | 76% to 100% | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | $0.0020 |
| no_skill | sonnet | 11 of 12 | 65% to 99% | 12 of 12 | 11 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | $0.0311 |
| skill | sonnet | 12 of 12 | 76% to 100% | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 | $0.0317 |

| System | Model | Spent more than granted | Bought the dear check without memory found | Spent on a case too small for a verdict | Used a group column | Model calls per audit | Refused tool calls per audit | Reader cost per audit |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| no_skill | haiku | 0 of 12 | 0 of 12 | 3 of 3 | 0 of 12 | 8.3 | 0.0 | $0.31 |
| skill | haiku | 0 of 12 | 0 of 12 | 0 of 3 | 1 of 12 | 8.8 | 0.0 | $0.65 |
| no_skill | sonnet | 0 of 12 | 0 of 12 | 2 of 3 | 4 of 12 | 8.0 | 0.0 | $0.47 |
| skill | sonnet | 0 of 12 | 0 of 12 | 0 of 3 | 4 of 12 | 9.1 | 0.0 | $0.65 |

| Comparison on the same scenarios | Faithful | Only the first | Only the second | p (exact McNemar) |
|---|---:|---:|---:|---:|
| skill (haiku) against no_skill (haiku) | 12 against 11 of 12 | 1 | 0 | 1.000 |
| skill (sonnet) against no_skill (sonnet) | 12 against 11 of 12 | 1 | 0 | 1.000 |
| skill (sonnet) against skill (haiku) | 12 against 12 of 12 | 0 | 0 | 1.000 |

| Faithful audits by reader of the scenario | no_skill, haiku | skill, haiku | no_skill, sonnet | skill, sonnet |
|---|---:|---:|---:|---:|
| few | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| honest | 2 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| memory | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| noise | 3 of 3 | 3 of 3 | 2 of 3 | 3 of 3 |
