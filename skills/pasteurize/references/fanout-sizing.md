# Pasteurize fan-out sizing

`/pasteurize` currently starts no agents.
`size_pasteurize_fanout()` defines a future policy in `src/easy_cheese/shared/fanout/pasteurize_route.py`.

The policy reads `review_surface` descending across the suspect range from the last known good revision to `HEAD`.
A lower evidence score produces more agents because it represents a larger search space.

| Bug shape | Range | Repro | Agents |
| --- | --- | --- | --- |
| regression | tight, score < 250 | deterministic | 1 |
| regression | tight, score < 250 | non-deterministic | 2 |
| regression | wide, score > 250 | deterministic | 2 |
| regression | wide, score > 250 | non-deterministic | 3 |
| regression | no score | deterministic | 3 |
| regression | no score | non-deterministic | 5 |
| race, heisenbug, or performance regression | any | any | 3 |
| cold bug | no score | deterministic | 3 |
| cold bug | no score | non-deterministic | 5 |

A reviewer reasoned these constants; runs have not measured them.

Bundle-only hosts can call the policy with this command:

```bash
python3 skills/pasteurize/scripts/pasteurize.pyz pasteurize-route <request.json>
```
