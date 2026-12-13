# Codebook — learning cycles of 29 US clinical AI deployments

Version 2.0, 2026-12-12 (locked with tag `pipeline-v1.0-locked`). The manual coders, the adjudicator and the pipeline all
apply these rules. Changes are logged in `docs/amendments.md`.

**Indicator set.** The indicators are the instructor's slide 7 set (T1–T4, C1, R1, S1), adopted unchanged. In the lecture
recording the instructor said the indicators are supplied, so Deliverable 1 is credited. This codebook adds the dating
rules that PDF p.9 asks for: "Write a dating rule for each of the six events: what counts as the date, and which source
wins when two disagree."

## 1. Status codes (slide 7)

| Code | Meaning |
|---|---|
| `D` | Dated: a public record states the date. Keep the precision the source gives (YYYY-MM-DD, YYYY-MM or YYYY). |
| `u` | The event happened (a public record shows it), but no public record dates it. |
| `-` (hyphen) | No public evidence that it happened. This is not proof that it did not happen. Record where you looked. |

Intervals exist only when both ends are `D`. Partial dates are used at their midpoint, with bounds that cover the whole
month or year.

## 2. Events: what counts as the date, and which source wins

| # | Event | What counts as the date | Source precedence (first available wins; others kept as candidates) |
|---|---|---|---|
| 1 | Develop / validate | A stated time at which the deployed model was built or validated. The year of the training data, or the publication date of an earlier development paper, is **not** a development date. | (1) date stated in the paper or registry text; (2) otherwise `u` when an AI tool was deployed |
| 2 | Review (with outcome: approved / sent back / denied) | The date of the governance, IRB/ethics or FDA decision that allowed this evaluation or deployment | (1) dated IRB/ethics/governance decision for this study; (2) FDA 510(k)/De Novo decision for this tool dated before evaluation start; (3) `u` if approval or exemption is mentioned without a date. Approval of a different study does not count. |
| 3 | Deploy / evaluation start | First enrolment or go-live of the evaluated study period, including a control or baseline period that is part of the evaluation | (1) study period stated in the paper; (2) registry start date (ACTUAL); (3) `u` |
| 4 | Evaluation end | Last enrolment or follow-up of the evaluated study period | (1) paper; (2) registry primary completion (ACTUAL); (3) `u` |
| 5 | Disseminate | First online publication of the primary results paper | (1) PubMed electronic ArticleDate; (2) Crossref published-online; (3) PubMed Entrez date; (4) journal issue date. Earlier conference abstracts are recorded in notes, not used as the anchor. |
| 6 | Reassess (kind: revise / continue / retire; plus scope) | The earliest dated public record **after** evaluation end of a decision to revise, continue or retire this tool | Start date of a follow-on study of the same tool, FDA decision on a new version, or a dated statement of continued use or withdrawal. A record showing continued use or later evaluation without a date gives `u`. Secondary analyses of the same trial data are not reassessment. |

Auxiliary event `register` (needed for T4): ClinicalTrials.gov **First Submitted**; First Posted is kept as a variant.

## 3. Indicators (slide 7, unchanged)

| Indicator | Definition | Query (`queries/indicators.sql`) |
|---|---|---|
| T1 | Develop/validate → deploy or evaluation start | event 3 − event 1 |
| T2 | Evaluation start → evaluation end | event 4 − event 3 |
| T3 | Evaluation end → dissemination | event 5 − event 4 |
| T4 | Registration lag: registry trial start − registration date (positive = registered before start) | registry start − First Submitted, both from the registry record |
| C1 | Did the cycle close with a post-evaluation step? | `yes` if event 6 is D or u (with its kind), else `unknown` |
| R1 | Evaluation design tier | RCT / cluster RCT / stepped-wedge / pre-post or other non-randomised / none |
| S1 | Tool still in use or revised after evaluation? | `yes` if event 6 is D or u with kind revise or continue; `no` if retire; else `unknown` |

## 4. Rules from the project (PDF p.18)

- Public records only: no author contact and no institutional material.
- No LLM in the manual pass.
- Never edit the original corpus.
- Record ambiguity rather than guess.
- Extensions: an event that fits none of the six types goes to the extension queue with a one-line description. Do not force it into a type.
