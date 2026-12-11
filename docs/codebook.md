# Codebook — G40_007 learning cycle

Version 1.0 · 2026-12-11. Changes after this version go in [amendments.md](amendments.md).

## 1. Status codes

| Code | Meaning |
|---|---|
| `D` | Happened, and a public record gives a date (day, month or year precision). |
| `u` | A public record shows it happened, but no record dates it. |
| `-` | No public record shows it happened. |

**An interval exists only when both of its events are `D`.** An undated end gives a NULL interval plus a reason; it is never imputed.

## 2. Events and dating rules

The source-precedence rule picks `candidate_rank = 1`. Other candidates stay in the log as uncertainty.

| # | Event type | What counts as the date | Source precedence |
|---|---|---|---|
| 1 | `develop_validate` | The date the tool's model was trained and validated, as stated in a public record about *this* tool. Papers about component algorithms (NLP, HOUSES index) do not count. | dated development/validation paper > statement in results paper or supplement > none (`u`) |
| 2 | `review` | Date of the governance decision (IRB, FDA) that allowed the evaluation; `outcome` = approved / sent_back / denied. | date stated in paper > registry > none |
| 3 | `deploy_start` | First day the tool was used on patients in the evaluation (trial period start). | paper-stated period start (day) > registry *actual* start date (month) > registry *estimated* start |
| 4 | `evaluation_end` | Last day of the evaluation period. | paper-stated period end (day) > registry actual primary completion > registry actual study completion |
| 5 | `disseminate` | First public availability of the primary results. | journal e-publication date > bibliographic-database first publication date > registry results-posting date. A print/collection *year* is not used: it can predate first availability, so it does not date dissemination. |
| 6 | `reassess` | Earliest dated public record of a post-evaluation decision to revise, continue or retire the tool. `outcome` = revise / continue / retire (several may apply, `;`-separated), from keyword rules on the record's title and abstract (`REASSESS_RULES` in `src/extract.py`). Only records naming the tool count. | earliest dated record among: follow-on trial registration, redesign or implementation paper, governance paper |
| aux | `register` | Trial registration date. | registry `studyFirstSubmitDate` > `studyFirstPostDate` |

Date precision: a month-precision date `2016-08` becomes `date_lo = 2016-08-01`, `date_hi = 2016-08-31`, `date_point = 2016-08-16` (midpoint). A day-precision date has `lo = hi = point`.

## 3. Indicators (locked; slide 7 definitions)

| Indicator | Definition | Query |
|---|---|---|
| T1 | `deploy_start − develop_validate` (days) | `queries/indicators.sql` `-- name: T1` |
| **T2** | **`evaluation_end − deploy_start` (days). Evaluation start to evaluation end, per slide 7 and the instructor's note (`T2_eval_start_to_eval_end_d`).** | `-- name: T2` |
| T3 | `disseminate − evaluation_end` (days) | `-- name: T3` |
| T4 | Registration lag: **trial start minus registration date, both from the registry record** (slide 7). Positive means registered before the trial started (prospective registration). | `-- name: T4` |
| C1 | Did the cycle close with a post-evaluation step? `yes` if a `reassess` event has status D or u, otherwise `unknown`. Reported together with the event's kind. | `-- name: C1` |
| R1 | Evaluation design tier: RCT / stepped-wedge / pre-post / none, taken from the evaluation object's `design_tier`. | `-- name: R1` |
| S1 | Tool still in use or revised after the evaluation? `yes` if a `reassess` event with outcome revise or continue is dated after `evaluation_end`; `no` if retire; otherwise `unknown`. | `-- name: S1` |

### Uncertainty reported for each interval

1. **Point estimate**: from the rank-1 candidates at both ends (`date_point`).
2. **Precision interval** `[lo, hi]`: from the rank-1 candidates, with `end.date_lo − start.date_hi` to `end.date_hi − start.date_lo`. Zero width when both ends have day precision.
3. **Source-disagreement envelope**: the same calculation over *every* dated candidate. This shows how much the answer depends on the precedence rule.
4. **Coder disagreement**: from the reference tab, the two reviewers' values (reported in `outputs/comparison.csv`).

The analysis uses no probabilistic model. With one cycle there is no sampling distribution, so the bounds above are the honest statement of uncertainty.

## 4. The auxiliary `register` event

Registration is not one of the six core event types, but T4 needs its date. It is logged as an auxiliary event type on the evaluation object and goes on the extension queue for the Phase 5 sufficiency check.

## 5. Comparison classes (step 4 of the project brief)

Each difference between the computed cycle and the reference gets one class:

| Class | Rule |
|---|---|
| `agree` | Same status, and dates or intervals within 30 days (categoricals equal). |
| `definition` | The difference disappears when the other side's definition is applied (e.g. old T2, T4 sign or anchor). Not an error in either side's arithmetic. |
| `computational_error` | Both sides have the event observable in public records, but one side's value cannot be reproduced from those records under any stated definition. |
| `observability` | The event is not dated (u or -) in public records, so at least one side's value cannot be supported. |
| `more_evidence` | The pipeline found a public record that the reference did not use. |
