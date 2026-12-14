# Main annotation sample — proposed design v1

Date: 14 December 2026
Status: planning target only. No comments selected, fetched or labelled by this
document. No evaluation split or class coverage is claimed achieved.

## Scope and frame

Target 500 new main-sample comments, distinct from all calibration comments and
videos. Focus on news and entertainment content from Sri Lankan YouTube channels.
Propose four channels, two per content domain, spanning at least two media
organizations if feasible. Channel names, collection window, quotas and available
video frame must be fixed before sampling. Do not claim Derana-only data cover
other organizations. Determine content domain from video/programme context;
exclude sports-only streams from this initial two-domain frame.

Use a bounded, documented public-data collection window/API method; retain video
IDs, timestamps, source fingerprints, parent availability and pseudonymized author
IDs. List deleted, unavailable, disabled-comment and incomplete threads explicitly.
Existing API-capped data are not all comments on YouTube; report the actual frame.

## Numerical target and video-group split

If the frame supports 25 videos per channel and 5 eligible comments per video:

| Partition | Videos per channel | Comments per channel | Total videos | Total comments |
| --- | ---: | ---: | ---: | ---: |
| Training | 16 | 80 | 64 | 320 |
| Development | 4 | 20 | 16 | 80 |
| Final evaluation | 5 | 25 | 20 | 100 |
| Total | 25 | 125 | 100 | 500 |

These are proposed quotas, not a claim that 500 or 100 test comments are
statistically sufficient for eight-class conclusions. Rare-class support must
be reported, and missing classes cannot support performance claims.

Partition videos BEFORE annotating/model fitting with a recorded seed and
time/channel strata. Keep each video's comments and parent threads on one side.
Check exact normalized-text overlap as well: repeated-text connected video
groups remain together or are excluded by a predeclared rule. Document any
resulting quota changes rather than force an overlap to meet the table.

Choose comments randomly within eligible videos, not by intent keywords for
the representative sample. Do not force five comments where fewer exist;
predeclare replacement-video handling within strata. Weight results or clearly
state the equal-video/channel sampling frame; it does not estimate global
YouTube audience prevalence. Final test class counts are not manually balanced.

Reserve BOTH IDs and videos from all historical calibration, reviewed training,
inspected references, prompts, new calibration batches and related duplicate-text
groups. Maintain one exclusion register. Prefer genuinely new videos for final
evaluation. Do not silently recycle the repeatedly inspected 200 references.

## Annotation and quality

Use c2.intent-guide.20261214.v2.0 with blank choices and no model/retrieval labels.
Randomize display order across domains without exposing training/test roles.
Preserve title/parent context; do not infer language from script alone.

Prefer a second human independently labelling the same complete sample if
feasible. At minimum, propose a preselected random 100-comment overlap, hidden
from each other's answers, before adjudication. Report the actual overlap,
primary/actionability/spam agreement and class counts. An overlap of 100 does
not guarantee precise rare-class reliability. Optional rare-case overlap is
reported separately from the random overlap.

If only one annotator is available, preselect a shuffled label-hidden repeat
subset under unchanged rules after a recorded time interval. Report it as
intra-annotator consistency, not inter-annotator agreement. Assistant discussion
and reported teammate opinions do not replace independent stored responses.

Store original responses, adjudications and policy versions separately. Review
unclear cases; do not remove them simply to improve reported scores. Keep the
study's separate uncertainty handling and report abstention/coverage if used.

## Model comparison after quality checks

Fit vocabulary/embeddings/class weights and select settings on training and
development only. Predeclare majority and TF-IDF baselines and a bounded E5/
transformer comparison as resources allow. Give identical declared inputs to
comparable models, or label text-only/context-aware conditions explicitly.
Report primary per-class support, precision/recall/F1, confusion matrix and
macro-F1 definition; evaluate actionability and spam separately.

Inspect training class support first. If requests/spam are sparse, retrieve a
SEPARATE human-labelled training-only enrichment set; document its selection
and do not replace representative evaluation rows with convenient positives.
Do not reuse external English spam benchmark performance as Sinhala validation.

Keep final evaluation labels protected from model selection. Predeclare how
uncertainty intervals account for video clustering; 100 comments from 20 videos
are not 100 independent video contexts. Limited precision must remain visible.

## Decisions still needed before execution

Select the four channels and collection window, check eligible video/comment
availability, document duplicate/thread handling, confirm second-reviewer
availability and approve final quotas based on resources. Then freeze the frame
and split manifest. This plan does not authorize publishing, messaging other
annotators, training, or merging/pushing changes.
