COMPONENT 2 COLAB SOURCE WORKFLOWS

These are source files only. Private training bundles, comment text, annotation
exports, prediction exports and checkpoints stay in feasibility_experiment/outputs/.
The tracked outputs/.gitignore excludes those artifacts. Never force-add ZIPs.

FILES
- colab_experiment.py: original bounded comparison (two folds, up to three epochs).
- Component2_XLMR_Experiment.ipynb: original setup/upload/run/download notebook.
  It contains no dataset or saved outputs and expects a separately prepared private ZIP.
- component2_learning_diagnostic_v3.py: successful 29-comment training-only
  memorization diagnostic. Earlier V1/V2 remain private historical artifacts.
- component2_corrective_experiment.py: one bounded corrective comparison, using
  separate head/encoder learning rates and at most six epochs per fold.

EXECUTION
Use a Python 3 Colab GPU runtime. The original suggested dependency setup was:
  transformers==4.57.3
  sentence-transformers==5.1.2
  sentencepiece==0.2.1
  scikit-learn>=1.5,<2
Retain Colab's installed CUDA PyTorch instead of installing a replacement build.
Actual package versions for each completed run are in its private environment.json.
The notebook belongs to the original experiment; it does not run the corrective
experiment automatically. Use the separate corrective script for that experiment.

Upload only the explicitly prepared private component2_colab_bundle.zip. It has
configuration.json, training.json, references.json, colab_experiment.py and
checksums.json. The bundled original runner must match its checksum; copying a
modified source file into an existing frozen bundle invalidates that bundle.

The scripts expect /content/component2_bundle. In Colab run:
  python -u /content/component2_learning_diagnostic_v3.py
or:
  python -u /content/component2_corrective_experiment.py
Upload the selected script separately. Do not rerun the original experiment merely
to restore a runtime. Model assets can be restored at their pinned revisions.
The diagnostic uses local cached model files. The corrective runner can restore
missing required public model assets with a filtered download. No paid cloud
resources, database credentials or external LLM APIs are required by these scripts.

ARTIFACTS AND SAFETY
Original and corrective comparisons use different /content output/archive names.
The diagnostic refuses to overwrite an existing output folder. Preserve failed
attempts before rerunning. A disconnected/replaced runtime may lose local files;
download result ZIPs immediately. Keep notebooks and datasets private.
The original runner and corrective runner include optimizer resume checkpoints.
The corrective wrapper stops on an existing output folder; inspect/download that
folder before deciding whether and how to resume. No automatic overwrite is allowed.

INTERPRETATION
351 source labels were researcher-reviewed with AI assistance, not independently
annotated human gold. The primary runs preserve those labels and do not replace
them with the separate AI-adjudicated working copy. Intent prediction is not an
automatic YES/NO actionability mapping. Eight-class accuracy, binary-demand F1,
target/stance scores and JSD evaluate different quantities.
The same two video/text-disjoint development folds are reused. The 29-comment
learning diagnostic influenced the corrective setup and overlaps the opposite
fold's development side. Development selection is therefore exploratory.
The 200 Dream Star reference has already been inspected; it is not a fresh final
test. Legacy 73-news/59-sports references have older, non-harmonized label policy.
The 29-comment 100% training result demonstrates memorization, not generalization.
Raw text, reviewed labels and per-comment outputs are not included in these sources.
