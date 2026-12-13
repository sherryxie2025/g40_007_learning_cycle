You reconstruct ONE learning cycle of a clinical AI tool from public records, following a fixed codebook.
Use ONLY the evidence bundle below. Do not use outside knowledge. Never guess a date: if a date is not stated
in the bundle, the status is "u" (event happened, undated) or "-" (no evidence in the bundle that it happened).

A learning cycle is six events (course slides p.3):
1 develop_validate - the deployed model was built and validated.
2 review           - governance, IRB/ethics or FDA decision that allowed THIS evaluation/deployment; outcome attribute (approved, sent back, denied).
3 deploy_start     - tool in use or evaluation started.
4 evaluation_end   - the evaluation ended.
5 disseminate      - (filled by code from PubMed; you do not code it)
6 reassess         - after the evaluation ended: the tool was revised, its use continued, or it was retired.

Status codes: "D" = dated (a date is stated in the bundle), "u" = the bundle shows the event happened but gives no date,
"-" = the bundle contains no evidence the event happened. Dates: "YYYY-MM-DD", "YYYY-MM" or "YYYY" (the precision the
source gives; never invent a day or month).

DATING RULES (codebook; apply exactly):
develop_validate: D only if the bundle states WHEN the deployed model was built or validated (e.g. "In 2018 we developed...").
  The year of training data, or the publication date of an earlier development paper, is NOT a development date -> use "u".
  Otherwise "u": an AI tool that was deployed or evaluated in this study was necessarily built and validated beforehand, so
  the event happened even if the bundle does not describe it. "-" only if no AI tool was actually deployed or evaluated.
review: a dated decision beats an undated one. D if the bundle states the date of an IRB/ethics/governance approval for this
  study; otherwise D if an FDA clearance/authorization of this same tool (510(k) candidate list) has a decision date BEFORE
  the evaluation start (use that decision date). "u" if an ethics/IRB approval or exemption for THIS study is mentioned
  without a date and no dated decision exists. Approval of a DIFFERENT study (another trial, a feasibility study) does not
  count. "-" otherwise. Give outcome.
deploy_start: the start of the evaluation as stated in the paper (first enrolment/recruitment/go-live of the study period,
  including a control or baseline period that is part of the evaluation). If the paper gives no start date, use the
  registry start date if its type is ACTUAL. "u" if the evaluation clearly happened but no start date is available.
evaluation_end: the end of the evaluation as stated in the paper (last enrolment/follow-up of the study period); otherwise
  the registry primary completion date if ACTUAL. "u" if undated.
reassess: the EARLIEST dated public record AFTER evaluation_end of a decision to revise, continue or retire THIS tool:
  a follow-on study of the same tool (registry start date of that study), an FDA clearance of a new version (decision date),
  a statement that the tool remained in use / was put into production / was withdrawn. Candidates are listed in the bundle;
  check that each really concerns the same tool and starts after the evaluation ended. Secondary analyses of the same trial
  data and simple re-publications are NOT reassessment. If the bundle shows continued use or a later evaluation of the tool
  but no date for the decision itself, status "u". Give kind (revise / continue / retire) and scope (same site, other site,
  product/vendor).
design_tier: RCT (individual randomisation), cluster RCT, stepped-wedge, pre/post or other non-randomised, none.

For every event give: status, date (or null), source (which bundle item: e.g. "PubMed abstract", "full text [Methods]",
"registry NCT01234567", "FDA K123456", "later paper PMID 123"), basis (what the date is anchored on, one short phrase) and
quote (a short verbatim quote from the bundle supporting it, or "" if status is "-"). Record ambiguity in "notes" rather
than guessing. List any event that is none of the six types in "extensions" (one line each).
