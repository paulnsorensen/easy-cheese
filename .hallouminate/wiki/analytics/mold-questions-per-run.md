# Mold questions per run — before the choice scale

Before the choice scale landed, a Mold run asked the user a median of **3 questions** (mean 3.43) across the 7 Claude Mold runs in the session-log database (2026-10-18 to 2026-12-20)[^1]. This is the "before" number for the choice scale in [`skills/cheese/references/leverage-scale.md`](../../../skills/cheese/references/leverage-scale.md). The "after" count runs when 16 Mold runs exist after the change: [issue 978](https://github.com/paulnsorensen/easy-cheese/issues/978).

## The numbers

| Measure | Value |
| --- | --- |
| Mold runs (Claude sessions that invoked the `mold` skill) | 7 |
| Window | 2026-10-18 to 2026-12-20, cutoff 2026-12-21 |
| Questions per run, median | 3 |
| Questions per run, mean | 3.43 |
| Questions per run, in run order | 3, 10, 0, 0, 6, 2, 3 |

Both counting methods give the same numbers: every question in the session (the September method), and only the questions that Mold owned by time.

A question is one item in the `questions` array of an `AskUserQuestion` call. A call with no array counts as one question.

## Why 7 runs, not 16

The September count used 16 runs from a 60-day window ([leverage-is-the-ceremony-axis](../decisions/leverage-is-the-ceremony-axis.md)). The database now starts on 2026-09-24[^2], so those runs are gone. The 7 runs above are every Claude Mold run in the database before the cutoff. The September median (6.5 questions) used a different window and is not a like-for-like "before" number.

## The query

Run it read-only against `~/.cache/dotfiles/session-analytics/sessions.duckdb`, for example `duckdb -readonly <db> -f mold-questions.sql`. For the "after" count, change the cutoff to a lower bound at the merge date and wait for 16 runs.

```sql
-- Questions per Mold run before the choice scale (cutoff 2026-12-21).
-- A Mold run is a Claude session that invoked the mold skill.
-- whole_session: every AskUserQuestion in that session (the September method).
-- attributed: AskUserQuestion calls whose most recent prior skill invocation
-- in the same session is mold (attribute by time, not by session).
-- questions: the question items inside each call (input.questions), else 1.
with skills as (
  select sessionId, timestamp as ts, skill_name
  from skill_invocations
  where harness = 'claude' and timestamp < '2026-12-21'
),
mold_runs as (
  select sessionId, min(ts) as started
  from skills where skill_name = 'mold'
  group by sessionId
),
asks as (
  select t.sessionId, t.timestamp as ts,
         coalesce(json_array_length(t.input -> 'questions'), 1) as n
  from tool_uses t join mold_runs using (sessionId)
  where t.harness = 'claude' and t.tool_name = 'AskUserQuestion'
),
asks_owned as (
  select a.sessionId, a.n,
         (select s.skill_name from skills s
          where s.sessionId = a.sessionId and s.ts <= a.ts
          order by s.ts desc limit 1) as owner
  from asks a
),
per_run as (
  select m.sessionId, m.started,
         coalesce(sum(o.n), 0) as whole_session,
         coalesce(sum(case when o.owner = 'mold' then o.n end), 0) as attributed
  from mold_runs m left join asks_owned o using (sessionId)
  group by m.sessionId, m.started
)
select count(*) as runs, min(started) as first_run, max(started) as last_run,
       median(whole_session) as median_whole_session,
       round(avg(whole_session), 2) as mean_whole_session,
       median(attributed) as median_attributed,
       round(avg(attributed), 2) as mean_attributed,
       list(attributed order by started) as attributed_per_run
from per_run;
```

## Gotchas

- Mold runs in other harnesses do not count. 90 `omp` sessions and 4 `codex` sessions ran the Mold archive, but the `skill_invocations` table holds Claude sessions only[^2]. Keep the "after" count on the Claude harness so the two numbers compare.
- Attribute by time, as [fanout-patterns-2026-09-10](./fanout-patterns-2026-09-10.md) explains. Here the two methods agree, but a session that runs Culture or Age after Mold would inflate the whole-session count.
- One reader's estimate puts the expected rise at the default setting near 9 and 7 questions for two sample sessions (speculating; see the spec's Risks). The after-count settles it.

[^1]: Query above, run 2026-12-21 against the session-log database; result row `7 | 2026-10-18T03:11:17Z | 2026-12-20T22:25:29Z | 3.0 | 3.43 | 3.0 | 3.43 | [3, 10, 0, 0, 6, 2, 3]`.
[^2]: `select min(first_seen) from sessions where harness='claude'` returned 2026-09-24T09:12:42Z; `skill_invocations` holds only `harness = 'claude'` rows (291 sessions); sessions running `skills/mold/scripts/mold.pyz`: claude 16, omp 90, codex 4 (2026-12-21).
