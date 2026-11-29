# Experiment 4B frozen-label evaluation

> Historical scope: the action-field warnings and next-live-run checklist below
> describe initial freeze V1 preparation. The existing V2 freeze is used by later
> local classifier experiments; the four development action decisions were reviewed
> separately without rewriting V1. See `checkpoint_20261205.txt` for the current
> source checkpoint and limitations. No complete 200-comment live LLM evaluation
> is claimed by that checkpoint.

The researcher-confirmed 200-row workbook is the current evaluation answer key.
Earlier 50-row annotations remain historical evidence. AI suggestions were
available during human review; do not describe this as a wholly unassisted
annotation study or claim fresh independent post-adjudication agreement.

## Offline preparation

From the repository root, run the following once for a new version directory:

```bash
.venv/bin/python -m research.component_2.feasibility_experiment.evaluate_experiment_4b prepare \
  --source research/component_2/feasibility_experiment/outputs/experiment_4b/validation_blind_200_labeled_researcher_confirmed.xlsx \
  --base research/component_2/feasibility_experiment/outputs/experiment_4b \
  --out research/component_2/feasibility_experiment/outputs/experiment_4b/evaluation_freeze_v1
```

Preparation validates all 200 labels, exact text/context and order against the
original blind workbook, separate 40-row development labels and comment-level
development/test disjointness. It saves fingerprints, workbook provenance,
human labels, model inputs and grouping metadata in the ignored output folder.
Inputs carry only review IDs, comment text, parent text and video titles.
These exports still contain public comment text and may contain mentions;
keep them private. Labels and notes never belong in model inputs.

The original workbook Guide is captured verbatim. The proposed policy allowing
parent-derived targets has not been silently substituted for its explicit-target
rule. Any later policy change needs a new label version and consistent review.
The prior prompt is a development reference, not an experimentally frozen prompt.

The current 40/200 samples share 25 videos, although their comment IDs are
disjoint. This is a comment-disjoint diagnostic evaluation, not an unseen-video
generalization test. Do not silently redraw the approved samples. A later
video-disjoint test is needed to establish transfer across videos.

The development action fields in PD-13, PD-21, PD-37 and PD-39 need review:
some have action text under another intent or lack action text under a request
intent. They are preserved unchanged and recorded in the manifest. This does
not invalidate the separate finalized 200 labels.

## Prediction contract and metrics

Use a JSON array with exactly one object for every expected review ID:

```json
[{"review_id":"PD-01","intent":"ORDINARY_REACTION","targets":[{"target":"Janani","stance":"SUPPORT"}],"requested_action":null,"reason":"Brief explanation"}]
```

This is a synthetic contract example, not a real prediction. Development uses
PD-01 through PD-40; evaluation uses the exact frozen V4B IDs. Duplicate, missing,
extra or invalid predictions fail validation. Maximum three target entries.

Targets remain arrays. Category-multiset precision/recall/F1 preserves repeated
OTHER_CONTESTANT entries rather than losing them in a dictionary. It evaluates
category detection, not individual names within generic categories. Joint
category-and-stance multiset F1 additionally penalizes missed or wrong stances.
Conditional stance accuracy/macro-F1 pairs equal stances first inside repeated
categories, so it can be optimistic and is labelled accordingly. Original legacy
human agreement figures used last-entry-wins dictionaries; these new metrics
must not silently replace those historical figures.

Intent reports an eight-class confusion matrix, accuracy, kappa and both
fixed-eight-class and observed-class macro-F1. Stance uses four fixed classes.
Undefined ratios and kappa are null, not invented zeros. Requested-action
semantics require human error review and are not automatically scored.

```bash
.venv/bin/python -m research.component_2.feasibility_experiment.evaluate_experiment_4b score \
  --freeze research/component_2/feasibility_experiment/outputs/experiment_4b/evaluation_freeze_v1 \
  --predictions research/component_2/feasibility_experiment/outputs/experiment_4b/development_predictions.json \
  --split development \
  --out research/component_2/feasibility_experiment/outputs/experiment_4b/development_scores.json
```

Evaluation scoring uses `--split evaluation` with a different prediction/output
file. It also reports script groups (not language identification), sample strata,
per-comment audits and reproducible whole-video bootstrap intervals (200 draws,
seed 20261120). These are preliminary uncertainty diagnostics for this enriched
sample, not audience prevalence or population-wide performance claims.

## Next live experiment

1. Validate a real, available model ID and explicit request budget. The earlier
   untracked extractor's default model has not been verified.
2. Resolve the conflicting verified spelling-list versions and check the 40
   development labels against the same guide. No prompt tuning on the 200.
3. Run and review development predictions only. Preserve raw responses and
   prompt/model/generation parameters, without logging credentials.
4. Freeze the selected prompt and model configuration with fingerprints before
   opening evaluation predictions. Check identical input and annotation rules.
5. Run the 200 evaluation inputs once, score and examine error categories.

This preparation module makes no API requests, trains no models and modifies no
database or existing annotations. It does not fabricate predictions or results.
