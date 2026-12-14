# Entertainment annotation | 14 December 2026

Active round entertainment_2000_v1. Launch annotation_portal/start_entertainment_2000.command on port 8507. The older mixed round on 8506 is separate. Keep IDs, public text, salted account hashes, snapshots and labels private. The ignored feasibility_experiment/outputs/entertainment_2000_v1 directory contains manifest.json, batch.json, split_PRIVATE.json, overlap_PRIVATE.json and prepare.py. The preflight directory is superseded. For reproduction use copies of raw snapshots in an empty output directory with the original historical exclusions and frozen guide. Do not run preparation over saved annotations.

## Sample

2,000 public top-level comments from 227 videos across 18 programmes. Each work set has 50 comments per organization. Start with 100, flag ambiguous boundaries, and audit rare classes before scaling. No intent or spam predictions were used for selection. Follow guide v2.0, record target and direction in requested action when applicable. 200 IDs preselected for separate blind annotation. Agreement is pending.

| Organization | Programme | Count |
|---|---|---:|
| Derana | Dream Star | 400 |
| Derana | Iskole, Sangeethe, Man Adarei, Husmak Lagin, Hathweni Manali | 84 each |
| Derana | Champion Stars Unlimited | 120 |
| Derana | Dishum Dishum | 45 |
| Derana | Derana T Party | 15 |
| ITN | Chat & Music | 320 |
| ITN | The Hangout | 200 |
| ITN | The Golden Wallet | 130 |
| ITN | Funny World | 50 |
| ITN | Haadu, Meesha, Sihineka Thaniwela, Irthu, Sanwaraya | 60 each |

The YouTube Data API uploads search used 6 pages for ITN Sri Lanka, 14 for Chat & Music, 4 each for ITN Youth and Plus, 20 for TV Derana, 10 for Dream Star and 5 for Little Star, stopping earlier as available. Candidate uploads dated January 1 through December 13 2026 UTC, duration at least 10 minutes, at least 5 reported comments. Sampled videos date from January 2. Drama candidates required 16 reported comments. Used programme titles and excluded historical videos including the original mixed batch. Little Star episodes overlapped historical data. Retrieved up to 300 most recent top-level comments per candidate, seven selected videos hit the cap with pages remaining. No replies. Removed repeated IDs and normalized texts and limited each account to one comment per video. One additional training comment was replaced within its video after a punctuation-insensitive cross-split match. No cross-split repeated NFKC alphanumeric keys of length at least eight. Episode identifiers use programme and episode number or date where available. Related clips and paraphrases may still exist.

Train 1,400, development 300, test 300. Each organization contributes 700/150/150. Lock the test set for final evaluation, hide the splits during labelling and exclude all these videos and texts from future unlabelled self-training pools. The same accounts can appear across videos. The sample supports evaluation on unseen videos within these organizations. Genre quotas, channel availability, recent-first collection and deduplication limit population frequency claims. Use raw snapshots separately to study repetition. Latin script does not establish Singlish. Hiru, Sirasa and Siyatha are excluded from this round. Choose fresh videos for later external testing.
