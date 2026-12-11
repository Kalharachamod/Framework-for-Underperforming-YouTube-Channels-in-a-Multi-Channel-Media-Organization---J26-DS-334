Component 2 local calibration — 11 December 2026

Run from the repository root:
.venv/bin/python -m streamlit run research/component_2/annotation_portal/calibration_app.py --server.address 127.0.0.1 --server.port 8502

Use the same annotator ID to resume. Save & Next stores a completed decision;
Previous / Skip stores a draft. Unsaved form edits are not stored on closing.
Flag boundary cases for later discussion. No model output or historical label
is shown. This is guideline calibration, not an independent test or accuracy
measurement. The draft guide is not a migration of historical labels.

The 24 local development comments comprise 12 news and 12 entertainment,
with four entertainment comments each from Dream Star, FM Derana and TV
Derana. Selection uses seed 20261211 and at most two comments per video.
This first batch uses existing Derana data, not other Sri Lankan broadcasters.
Random selection does not guarantee every intent or script will occur.

Selected videos exclude non-development roles, the legacy 504 batch, news
review queue and videos mapped from frozen training/reference texts and
Dream Star reference/prompt context. See the ignored batch manifest for
exact sources, exclusions, fingerprints and exposure limitations.
Do not later include these calibration videos in a new final evaluation set.

Batch and responses stay in ignored local outputs/calibration_20261211_v1/.
Source snapshots and historical annotation databases are not modified.
The SQLite event log preserves every saved revision. The download button
exports the current annotator's latest labels, not the original comments.
This app is local-only; it does not use Supabase, fetch comments or train.
Do not deploy this local identity/storage setup as a public multi-user app.

Environment overrides for testing: C2_CALIBRATION_BATCH, C2_CALIBRATION_DB.
For a later policy or annotation round, create a versioned batch/workflow;
do not reuse this round to claim independent or blinded repeat agreement.
