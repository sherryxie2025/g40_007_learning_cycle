# Learning-cycle pipeline for 29 US clinical AI deployments

SYSEN 5620 final project. The pipeline reconstructs one learning cycle per paper (six events, course slides p.3) for the
29 US rows of `AI_deployment_corpus_test.xlsx`, from public records only. It writes an event log in three tables
(`object`, `event`, `event_object`) and computes the indicators T1-T4, C1, R1 and S1 with one SQL query each.

## Pipeline (`run_pipeline.py`, locked as tag `pipeline-v1.0-locked`)

1. **Input**: `config/papers.json` - paper_id, title, tool, registry field only (no first-pass values; `tools/export_papers.py`).
2. **Retrieve** (`pipeline/retrieve.py`): Europe PMC (title search, open-access full text), PubMed E-utilities (abstract,
   dates), Crossref (online date), ClinicalTrials.gov API v2 (registered trial, follow-on studies), openFDA 510(k).
   Every response is cached in `data/raw/<paper_id>/` and logged in `data/raw/MANIFEST_29.csv` (URL, UTC time, SHA-256).
3. **Extract** (`pipeline/extract.py`, prompt `prompts/extract.md`): OpenAI `gpt-5.4-mini-2026-03-17` with a strict JSON
   schema codes events 1-4 and 6 (status D/u/-, date, source, basis, verbatim quote) and the design tier.
   Event 5 (first online publication) and the registry dates used by T4 are taken by code, not by the LLM.
4. **Source precedence** (codebook `docs/codebook.md`): candidate_rank 1 is the chosen value; other candidates are kept.
5. **Tables + queries**: `schema/learning_cycle_schema.sql`, `queries/indicators.sql`.
6. **Compare** (`pipeline/compare.py`): Phase 4 metrics against the adjudicated reference and across runs.

```bash
python3 run_pipeline.py --rows dev --label dev_iter2          # development rows only
python3 run_pipeline.py --rows all --label locked_run1        # locked version; also locked_run2, locked_run3
python3 -m pipeline.compare --runs outputs/runs/locked_run1 outputs/runs/locked_run2 outputs/runs/locked_run3 \
    --ref data/reference/heldout/heldout_reference_AMENDED.csv \
    --ref-ind data/reference/heldout/heldout_derived_indicators_AMENDED.csv \
    --out outputs/compare/heldout_amended                        # Phase 4 on the 19 held-out rows
python3 analysis/phase5_6.py                                  # observability, sufficiency, validity
```

The API key is read from `OPENAI_API_KEY` or `~/.config/openai_api_key.txt`; it is never stored in this repository.
Python >= 3.9, standard library only.

## Dev / held-out discipline

`tools/draw_dev_set.py` (seed 5620, stratified by first-pass confidence) chose 10 dev rows; the 19 held-out reference
rows were sealed outside the repo before any 29-row output existed (hashes in `docs/amendments.md`). Until the three
locked runs had finished, only `data/reference/dev_*.csv` was in this repo. After unsealing, the held-out files were
added to `data/reference/heldout/`:

- `*_SEALED.csv`: the sealed files, unchanged; their SHA-256 hashes match the values recorded at sealing.
- `*_AMENDED.csv`: the same files with the three review rows amended after unsealing (see below). Phase 4-6 use these.

Every change to rules, thresholds or code after a decision is logged in `docs/amendments.md`.

## Reference set

Two manual coders (coder1 Jingyao Cheng, coder2 Yuqing Xie) coded all 29 rows; disagreements were adjudicated by an LLM
adjudicator (allowed by the instructor), with the eight low-confidence rows finally adjudicated by Claude Opus 5.5.
After unsealing, three review values in the held-out reference were amended to apply the codebook's review rule
(G40_019, G40_020, G40_053; `docs/amendments.md`, 2026-12-13). The pipeline was not changed. The full adjudication
record (coder files, method, evidence, decisions) is kept with the course deliverables, outside this repository.

## Results

- `outputs/compare/heldout` (sealed reference) and `outputs/compare/heldout_amended` (amended reference): Phase 4 on
  the 19 held-out rows. Amended: event recall 0.865 in all three runs; T1-T4 within 30 d in 52/54 cycles; run-to-run
  Fleiss κ 0.974; status κ vs reference 0.70-0.71.
- `outputs/compare/all29_run1_amended`: run 1 against the reference for all 29 rows (dev rows included).
- `outputs/analysis/` (`analysis/phase5_6.py`): observability by event type, sufficiency (expression table) and the
  Phase 6 validity tests. `outputs/reference_log/event_log.sqlite` is the reference event log for all 29 rows.

## Earlier single-row version

`run.py`, `src/` and `tests/` are the first, rule-based reconstruction of G40_007 only (commit e11f68d). They are kept
for comparison; `python3 -m unittest discover -s tests` still passes.
