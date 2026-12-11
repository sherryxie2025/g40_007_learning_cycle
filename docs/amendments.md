# Amendments log

Each change to a definition, rule or threshold gets a date and a reason.

| Date | Item | Change | Reason |
|---|---|---|---|
| 2026-12-11 | T2 | Locked as `evaluation_end − deploy_start` (`T2_eval_start_to_eval_end_d`). | Slide 7 and the instructor's note. The corpus column has the new name but still holds old values: for G40_007 it reads 158 = IRB approval (2016-07-08) → start (2016-12-13). The verification tab row is still named `T2_approval_to_start_d`. Across the corpus, only the 12 rows with a dated approval have a T2 value, while 88 rows have both start and end dated. The whole column needs recomputing from event dates. |
| 2026-12-11 | T4 | Computed as slide 7 states: registry start date minus registry registration date (first submitted); positive = prospective. | The first pass and both reviewers used *registration minus paper-stated start* (−146 with first-submitted, −120 with first-posted). Under the slide definition the G40_007 value is +27 d [12, 42]. **Open question for the instructor:** which anchor (registry vs paper start) and which sign the class locks. |
| 2026-12-11 | develop_validate dating | Component-algorithm papers (NLP asthma ascertainment, HOUSES index, Asthma Predictive Index) do not date event 1. | Event 1 is about the deployed tool. The first pass's T1 = 1261 d implies a develop date of 2013-07-01. No public record found dates A-GPS development (`outputs/search_log.csv`), so the value cannot be supported. |
| 2026-12-11 | reassess dating | Event 6 = the *earliest* dated public record of a revise/continue/retire decision. | The reference anchored on the 2026 JNMA governance paper (issue 2026-08). The follow-on trial registration (2023-09-25) is an earlier public trace of the same decision to revise. No interval depends on this date, but C1 timing does. |
| 2026-12-11 | disseminate | Print/collection year dropped as a candidate. | It predates first availability (PLOS ONE is online-only), so it cannot date dissemination. |
