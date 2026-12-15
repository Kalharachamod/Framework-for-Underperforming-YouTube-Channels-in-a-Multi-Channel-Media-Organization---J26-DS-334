# Component 2 pilot sources

Run from the repository root in an isolated research checkout. The folders under pilots contain source only. Data lives under feasibility_experiment/outputs in the matching subdirectories and is ignored by Git. Use a separate copy of the private snapshots because scripts may refuse existing files or replace outputs.

- The two annotation prepare scripts need the original metadata, thread snapshots and exclusion manifests. Prepare the main batch before entertainment. Targeted calibration also reads outputs/targeted_ids_PRIVATE.json, a mapping from criterion to comment ID.
- For the five-domain pilot run sample, encode, teacher and measure in order. The teacher relies on the historical training inputs and configuration. Measure reads the separate eval_labels.json and edits_PRIVATE.json using the original sample IDs.
- For ABSA run prepare, encode, label and train in order. Keep sample order fixed for embeddings. Supply audit_codes_PRIVATE.json keyed by audit sample ID with lists of target and polarity pairs. The review app reads the separately shuffled review100.json with only id, programme, title and text. It stores human decisions in a local SQLite database.
- Encoding uses the locally cached multilingual E5 small snapshot. Training uses NumPy, SciPy and scikit-learn with optional XGBoost. Encoding needs PyTorch and Transformers. Review uses Streamlit.

The exploratory labels are AI or rule generated. Neither pilot establishes human-validated accuracy. See the dated reports under research/component_2/all_notes for sample definitions and limitations.
