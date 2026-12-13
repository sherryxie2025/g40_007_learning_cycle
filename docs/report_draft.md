# Measuring one learning cycle from public data: A-GPS for childhood asthma (G40_007)

*Draft for the written report. Numbers come from `outputs/`; rerun `python3 run.py` before final edits. Items marked **[team]** still need the group's input.*

## 1. The problem and the intended learning

Children with asthma in primary care are managed from scattered EHR data: notes, encounters, medications, social risk. Reviewing a chart for asthma management took clinicians a median of 11.3 minutes in the trial's control arm.

The Mayo Clinic team built the Asthma-Guidance and Prediction System (A-GPS), an AI-assisted CDS tool, to address this. A-GPS combines NLP-extracted EHR summaries, guideline-based quality-of-care flags, and a Naive Bayes model predicting asthma exacerbation within one year (AUC 0.74 development / 0.78 validation).

The intended learning was whether A-GPS reduces exacerbations and clinician workload in routine primary care. This was tested in a one-year pragmatic RCT (NCT02865967; 184 children randomized).

The cycle then turned again:
- Results showed no significant effect on exacerbations, but a large reduction in EHR review time.
- The tool was redesigned with users (JMIR Form Res 2024).
- It was integrated with home spirometry and re-evaluated in a second RCT (NCT06062433).
- It is described in 2026 as a sustained, SMART-on-FHIR-deployed platform.

**[team]** Add one paragraph on why this case matters for a learning health system (slide 2 definition).

## 2. Data: traces assembled and their representation

Ten public records were collected (`config/sources.json`, hashes in `data/raw/MANIFEST.csv`):
- two ClinicalTrials.gov records;
- the JATS full text and the S1 design supplement of the results paper;
- Europe PMC metadata for the results paper and three later papers;
- a Crossref record;
- a bibliographic search for a pre-trial development paper.

They are represented in the learning-cycle schema (`schema/learning_cycle_schema.sql`) as an object-centric event log:

- **object** (11 rows): tool versions ART_V1 and ART_V2 (v2 derived from v1); two evaluations; the IRB approval; four publications; the site; the organization.
- **event** (17 candidate rows): the six core events plus an auxiliary `register` event. Each row has a status code, date bounds and precision, source, date basis, and the verbatim evidence snippet. When sources disagree, each candidate is kept and ranked by the precedence rule in the codebook.
- **event_object**: links each event to the objects it touches, with a role qualifier.

## 3. Methods

1. **Extraction** (`src/extract.py`): deterministic rules, one extractor per source. These are registry JSON fields and regular expressions over paper text. No LLM is used and no date is typed by hand.
2. **Ranking** (`src/build_log.py`): the source-precedence rule (codebook §2) picks the rank-1 candidate. For example, the paper-stated trial period outranks registry month-precision dates.
3. **Indicators** (`queries/indicators.sql`): one SQL query per indicator with no cycle-specific logic. A synthetic second cycle in the tests checks this. T2 uses the locked slide-7 definition (evaluation start → evaluation end).
4. **Uncertainty**, reported per interval:
   - *precision bounds*: the date precision of the chosen sources (day vs month);
   - *source-disagreement envelope*: the range over every dated candidate;
   - *coder disagreement*: from the two reviewers.

   With one cycle there is no sampling distribution, so bounds are reported, not confidence intervals.
5. **Comparison** (`src/compare.py`): each item is compared with the reference (reviewer consensus) and with the first-pass corpus row, and every difference is classified (codebook §5).

## 4. Results

| Step | Event | Status | Date (rank-1 source) |
|---|---|---|---|
| 1 | develop / validate | u | trained and validated (S1 file), no date in any public record |
| 2 | review (IRB, approved) | D | 2016-07-08 (paper) |
| 3 | deploy / evaluation start | D | 2016-12-13 (paper); registry says 2016-08 |
| 4 | evaluation end | D | 2017-12-12 (paper); registry says 2017-12 |
| 5 | disseminate | D | 2021-08-02 (e-publication) |
| 6 | reassess (revise) | D | 2023-09-25 (follow-on trial registered); later records 2024, 2025, 2026 |

| Indicator | Value | Precision bounds | Source envelope |
|---|---|---|---|
| T1 | not computable (event 1 = u) | — | — |
| T2 | 364 d | [364, 364] | [353, 517] |
| T3 | 1329 d | [1329, 1329] | [1310, 1340] |
| T4 | +27 d | [12, 42] | [−14, 42] |
| C1 | yes (revise) | | |
| R1 | RCT | | |
| S1 | yes | | |

Observability: 5 of 6 core events are dated in public records. Event 1 is observable only as `u`.

## 5. Analysis: computational error vs incomplete observability

| Item | Pipeline vs reference | First pass vs reference | Reading |
|---|---|---|---|
| T1 | agree (both null) | **observability**: first pass reports 1261 d | The first pass filled an unobservable event with a date (implied 2013-07-01) that no public record supports. That is an observability gap hidden as a number. |
| T2 | agree (364) | **definition**: first pass 158 | The corpus column was renamed to the new definition but kept old approval→start values. It is a definitional error, systematic across the corpus (only rows with a dated approval have T2). |
| T3 | agree | agree | — |
| T4 | **definition** | **definition** | Reviewer values −146 and −120 are reproduced exactly by *registration minus paper start* (first-submitted and first-posted respectively). The slide definition (*registry start minus registration*) gives +27. The difference is the anchor and the sign, not arithmetic. |
| Event 6 date | **definition** | agree | The reference anchors on the 2026 JNMA paper; the pipeline picks the earliest public trace (2023 registration). Both are valid evidence. The dating rule decides. |
| S1 | **more evidence** | agree (unknown) | The pipeline links the revised tool across a second registry record and three papers. The reviewers coded "unknown". |

No item was classified as a pure computational (arithmetic) error. Every disagreement traces to either a definition (T2, T4, event-6 anchor) or an unobservable event (T1).

The registry's month-precision dates are the largest source of uncertainty. T2 would read 457–517 days from the registry alone, against 364 from the paper. The registry start (2016-08) likely reflects enrolment start, not first exposure to the tool.

**[team]** Add the two coders' time log (50 min for G40_007 per the tab) and inter-coder agreement.

## 6. Recommended instrumentation

What would make this cycle measurable in routine operation, without reading papers:

1. **Model registry with dated lifecycle events**: train, validate and freeze dates per model version, with a stable tool identifier (e.g. A-GPS v1, v2). This makes T1 computable and links v1 → v2 for C1/S1.
2. **Governance decision log**: IRB / AI-committee decision date and outcome (approved, sent back, denied), keyed to the registry ID. Today only the paper states the IRB date.
3. **Deployment change log**: EHR/CDS go-live and retirement timestamps, from build tickets or the SMART-on-FHIR app registry, separate from trial start. This resolves the registry-vs-paper start conflict.
4. **Day-precision registry fields with defined meaning**: actual start = first patient exposed to the tool; actual completion = last follow-up. Results posting is currently missing (`hasResults = false`).
5. **Dated reassessment record**: a decision record (continue / revise / retire) at a fixed interval after evaluation end, linked to the tool version. Event 6 then does not depend on which later paper a coder finds.
6. **Shared definitions in the data dictionary**: T2 and T4 definitions (anchor, sign) stored with the data, so a column cannot change meaning while keeping its name.

## 7. Limitations

- One cycle: findings on definitions are general, but rates (observability share, agreement) need the 29-row set.
- Public records only (project rule). Internal governance and deployment events are invisible by design, which bounds every claim (slide 17).
- The learning-cycle schema follows the deck's three-table description. **[team]** Confirm it against the learning-cycle handout.
- Keyword rules classify reassessment kind (revise/continue). They are transparent but coarse; the evidence snippet is stored for review.
