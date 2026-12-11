# G40_007 learning cycle — A-GPS childhood-asthma AI decision support

SYSEN 5620 final project. This repository rebuilds one complete learning cycle from public records alone, computes the learning-performance indicators with explicit uncertainty, and compares the result with the expert-adjudicated timeline.

**Case.** G40_007: Asthma-Guidance and Prediction System (A-GPS), Mayo Clinic. Pragmatic RCT NCT02865967; results in Seol et al., *PLoS One* 2021, doi:10.1371/journal.pone.0255261.

**Why this case.**
- All six cycle events leave public traces.
- The course deck names it as the starting row and as a worked example.
- Two reviewers have already coded it (the reference tab).

The postpartum-depression CDS case was considered and not chosen: its trial is still running, and most of its events are internal and not publicly observable.

## Run

```bash
python3 run.py
```

```bash
python3 -m unittest discover -s tests -v
```

The repository needs only Python ≥ 3.9 and its standard library (`sqlite3` with JSON1). `python3 run.py --fetch` re-downloads every source first. `data/raw/MANIFEST.csv` holds SHA-256 hashes, so any changed source is flagged on the next run.

## Layout

| Path | What it is |
|---|---|
| `config/sources.json` | Every public record used: id, URL, file, role |
| `data/raw/` | Snapshot of those records (registry JSON, JATS full text, S1 supplement, bibliographic JSON) + `MANIFEST.csv` |
| `data/reference/G40_007_verification_tab.csv` | Expert reference: the two reviewers' verification tab (exported from `G40_007.xlsx`) |
| `data/first_pass/G40_007_first_pass.csv` | The first-pass corpus row (from `AI_deployment_corpus_test.xlsx`, read-only) |
| `schema/a3_schema.sql` | A3 schema: `object`, `event`, `event_object` |
| `src/extract.py` | Rule-based extractors, one per source; each event keeps its verbatim evidence |
| `src/build_log.py` | Source-precedence ranking; loads the event log |
| `queries/indicators.sql` | Query library: one query per indicator (T1–T4, C1, R1, S1) plus observability |
| `src/compare.py` | Pipeline vs reference vs first pass, with a difference class per item |
| `outputs/` | `summary.md`, `comparison.csv`, `indicators_*.csv`, `observability.csv`, `event_log/*.csv` |
| `docs/codebook.md` | Event dating rules, source precedence, indicator definitions, comparison classes |
| `docs/amendments.md` | Dated changes to definitions (T2, T4, …) |
| `docs/report_draft.md` | Written-report draft following the four steps of the brief |
| `tools/export_inputs.py` | One-off export of the course spreadsheets to CSV (needs `openpyxl`) |

## Results (from `outputs/summary.md`)

| Indicator | Value | Uncertainty | vs reference |
|---|---|---|---|
| T1 develop → deploy | not computable | develop/validate is `u`: S1 file says the model was trained and validated, with no date | agree (reviewers: not found); first pass's 1261 d is unsupported |
| **T2 eval start → eval end** | **364 d** | precision [364, 364]; source envelope [353, 517] (registry month dates) | agree (derived from reviewers' dates); first pass 158 = old approval→start definition |
| T3 eval end → publish | 1329 d | precision [1329, 1329]; envelope [1310, 1340] | agree |
| T4 registration lag | +27 d | precision [12, 42]; envelope [−14, 42] | definition: reviewers' −146 / −120 use the paper start date and the opposite sign |
| C1 loop closed | yes (revise) | earliest dated record: follow-on trial NCT06062433 registered 2023-09-25 | agree |
| R1 design | RCT | registry: randomized, parallel | first pass agrees |
| S1 sustained | yes | five post-evaluation records naming A-GPS (2023–2026) | more evidence than reference ("unknown") |

## Caveats

- **"A3 schema"**: no formal definition was found in the course files. The schema follows the deck's description (slides 3 and 13): an object-centric event log in three tables. Check it against the A3 handout.
- **Who did what**: the expert reference is the human-coded verification tab. This repository is the *computational* reconstruction (the pipeline side). Per the project rules, the manual coding must not be produced by an LLM.
- **T4 anchor and sign**: the slide says "trial start minus registration date, from the registry record". The reviewers used the paper's start date and registration-minus-start. Confirm with the instructor which one is locked ([amendments.md](docs/amendments.md)).
