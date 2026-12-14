# Can programme teams separate praise and criticism by target?

14 December 2026 · Exploratory pilot · No human reference labels

The model chosen on development data matched every target and sentiment pair on 33 of 100 AI-coded comments. That includes 19 of 30 reality comments, 9 of 30 music/chat comments and 5 of 40 drama comments. These are small diagnostic samples. Review the same 100 blind before committing to full manual annotation.

## Sample

2,000 top-level comments from 402 videos. Each of Husmak Lagin, Hathweni Manali, Man Adarei, Iskole, Sangeethe, Meesha, Haadu and Sihineka Thaniwela contributes 100. Each of Dream Star, Derana Little Star, Derana 60 Plus, Ma Nowana Mama, Sparsha and Chat & Music ITN contributes 200.

prepare.py uses stored thread snapshots and the expanded development pool. It excludes known reserved videos from the referenced batches, repeated IDs, normalized duplicate text, comments without letters and repeat authors within a video when the identifier exists. Seed 20261214. Programme and upload day grouped together, video disjointness checked. Each programme contributes 80% training, 15% development and 5% audit. Several clips from one episode may have different upload days. Repeated authors across videos and coordinated or similar comments can remain. Sampling and filtering affect prevalence. This sample cannot estimate all viewer opinions.

## Labels and evaluation

The assistant designed Sinhala, Singlish and English keyword rules with genre context for 1,600 training and 300 development comments. The assistant separately read and coded 100 audit comments with programme context before training. Both sources involve AI and share assumptions. The rules may assign sentiment to the wrong target. Unspecified targets occurred on 775 training rows. Only 5 training rows included a host, 8 judges and 6 voting. No actor or voting reference labels appeared in the audit.

Each comment has a set of target type and polarity pairs. P programme or production, S story or pairing, C character, A acting, R contestant, J judging, V voting, H host, G guest or singer, M music or song, U unspecified. Polarities are + praise/support, - criticism, 0 neutral, ~ mixed and ? ambiguous. No named-person resolution. Contrasting views about two contestants can collapse into one mixed label.

## Model comparison

Training-only TF-IDF vocabularies. Frozen multilingual E5 small, mean pooling with attention mask, 128-token limit. Fusion combines word and character TF-IDF, E5 and genre, which also informed the rules. For each model, development pair micro-F1 sets the threshold with at least one prediction per comment. Select the winner on development micro-F1. Audit macro-F1 averages only reference-present classes. Exact match requires all pairs to agree. Polarity alone ignores which target received each opinion. MLP reached its iteration limit.

| Method | Dev pair micro-F1 | Audit pair micro-F1 | Audit pair macro-F1 | Exact match |
|---|---:|---:|---:|---:|
| majority | 0.233 | 0.159 | 0.012 | 17% |
| word NB | 0.284 | 0.241 | 0.108 | 23% |
| word LR | 0.403 | 0.280 | 0.110 | 28% |
| char LR | 0.476 | 0.318 | 0.127 | 30% |
| char SVM | 0.485 | 0.343 | 0.184 | 27% |
| word+char SVM | 0.466 | 0.328 | 0.172 | 19% |
| E5 LR | 0.519 | 0.327 | 0.152 | 32% |
| E5 SVM | 0.493 | 0.342 | 0.152 | 27% |
| fusion LR | 0.577 | 0.380 | 0.154 | 34% |
| fusion SVM | 0.588 | 0.402 | 0.199 | 33% |
| E5 trees | 0.426 | 0.276 | 0.091 | 14% |
| E5 MLP | 0.521 | 0.359 | 0.178 | 28% |
| E5 XGBoost | 0.457 | 0.322 | 0.139 | 22% |
| vote | 0.559 | 0.344 | 0.137 | 30% |

## Before publication

Use review.py with review100.json to check human interpretations without model outputs. Preserve human labels separately. Compare against predictions and investigate disagreements, including character versus actor and generic praise. Freeze the revised guide, obtain independent second coding on a subset and reserve fresh unseen episode groups for human evaluation. Disclose AI involvement. Do not treat this audit as a final test or include AI outputs in the human reference.

Private files in feasibility_experiment/outputs/absa_2k_v1 contain the original sample, blind export, label.py, encode.py, train.py, scores.json and audit predictions. Retain the sample order for embeddings and direct coding. Run training from the project virtual environment. Never publish raw comments or reviewer files with this report.
