# Experiment 4C: local entertainment intent evaluation

Purpose: evaluate eight primary intents without Gemini. This is separate from
Experiment 3D binary actionable-demand prediction and Experiment 4B target/stance
extraction. No human label is inferred from a model prediction.

## Sources and scope

- Existing batch-1 504 labels and their original comment text.
- Researcher-confirmed 200-comment Dream Star reference in evaluation_freeze_v2.
- All 200 evaluation videos and the forty prompt-development videos excluded
  from training, along with exact normalized duplicate text.
- Ada Derana and Ada Derana Sports excluded from training to reserve a later
  news/sports transfer study. Remaining sources are entertainment/talk channels.
- Existing corpus role guard enforced; original locks are not changed.

The broad eight-category schema is compatible, but annotation-rule refinements
were not independently rechecked across the older batch. Training labels are
AI-suggested and researcher-reviewed; evaluation labels also had AI assistance
available during review. Report this provenance and possible policy drift.

## Models and selection fixed before evaluation

1. Training-majority class.
2. Word (1-2) plus character (3-5) TF-IDF, balanced logistic regression.
3. Pinned multilingual-e5-small embeddings, balanced logistic regression.

Embedding revision: 614241f622f53c4eeff9890bdc4f31cfecc418b3. CPU and local
cache only; no model downloads, external APIs or fine-tuning of the encoder.
Input is comment text with NFC and whitespace normalization, no title/parent
features or human notes. Exact source text remains unchanged.

Compare C=0.5 and C=1.0 using training-only StratifiedGroupKFold over seeds
11, 22 and 33. Use at most three folds, reduced to two where rare-label group
support permits only two. Connect videos that share normalized exact comment
text into one CV group so duplicates cannot straddle folds. Check video and
text isolation explicitly. Log missing classes rather than hiding them.

Select C per model using mean fixed-eight-category macro-F1 (tie: lower C).
Select the preferred family by the same training-only criterion, and write a
selection lock before predicting evaluation labels. Report every model's test
performance without selecting a new winner from those outcomes.

## Evaluation

Report accuracy, fixed-eight and gold-supported macro-F1, per-class precision,
recall, F1/support, confusion matrices, Cohen kappa and script-group results.
Script groups are not language labels. No evaluation spam examples means no
evidence of spam generalization; one UNCLEAR example is also insufficient.

Use 500 paired whole-video bootstrap draws (seed 20261126) for macro-F1
intervals and differences against the majority baseline. These intervals
describe this sampled set, not all commenters or cross-programme transfer.

The evaluation has no video overlap with this filtered training data. It does
share 25 videos with prior prompt development and was human-reviewed with AI
assistance. Do not describe it as a historically untouched independent test.
It is enriched by target strata and has rare intent classes.

Do not infer verified binary actionability from eight-class intent labels.
Target identities, stance, requested-action faithfulness, content-gap correctness
and growth/usefulness remain separate evaluation tasks.

## Run

From the repository root:

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python -B -m research.component_2.feasibility_experiment.experiment_4c_local_intents \
  --out research/component_2/feasibility_experiment/outputs/experiment_4c_local_intents/v1
```

Outputs include dataset audit, eligibility and CV manifests, selection lock,
local model artifacts, predictions, metrics, uncertainty estimates and report.
They remain in Git-ignored outputs. Existing annotations and experiments are
not overwritten. Do not tune again on evaluation outcomes and claim a fresh
held-out result. News transfer requires a separately labelled test sample.
