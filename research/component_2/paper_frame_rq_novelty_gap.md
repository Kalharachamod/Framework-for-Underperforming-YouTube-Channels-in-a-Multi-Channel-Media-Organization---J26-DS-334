# Component 2 — individual paper frame (revised 16 Dec 2026)

The annotation rules are the team's existing guide (guide v2.0 plus the portal scheme). This file does not override them.

## Working title
Audience Demand and Aspect-Based Sentiment Analysis of Sinhala and Code-Mixed YouTube Comments for Sri Lankan Media Organizations

## Link to the group research
- Group topic: A Public-Data-Driven Growth Intelligence Framework for Underperforming YouTube Channels in a Multi-Channel Media Organization.
- C2 supplies the audience-intelligence part: preferences, criticism and content demand.
- Individual paper: dataset, annotation method, inter-annotator agreement, model comparison, cross-genre evaluation, error analysis.
- Group system: uses the validated model for episode-wise feedback, programme-wise praise and criticism, frequently requested content, planning insights and the dashboard.
- Change from the proposal: the demand–supply (JSD) objective is now secondary and depends on feasibility. Explain this to the supervisor.

## Data scope
- Three genres: teledrama, reality, music/chat. News is not in this dataset. State this as a limitation and as future work.
- About 2,000 human-labelled comments from about 14–18 programmes, split by video (train / dev / locked test).
- A second annotator labels 400 comments. Report agreement before adjudication.

## Research gap
Existing Sinhala and code-mixed sentiment analysis research provides limited evidence on jointly identifying programme-specific audience opinions and content demand across different entertainment genres.

Evidence from the literature notes (papers 1–31):
- The closest work, Senevirathna et al. (ICAC 2025), covers banking only, with five generic aspects and no demand label.
- Severyn et al. (ACL 2014) and YASO are English only and have no demand label.
- Request or demand detection in other domains shows that requests are rare and hard to detect (Möller; Makrynioti).

## Novelty
A human-annotated dataset and comparative benchmark that jointly capture programme-specific sentiment and audience content demand across Sinhala, Singlish and English YouTube comments, with a cross-genre generalisation test. Re-check this claim with a fresh literature search before submission ("to the best of our knowledge").

## Research questions
- Main RQ: How reliably can NLP models identify programme-specific audience sentiments and content demand from Sinhala and code-mixed YouTube comments across different entertainment genres?
- RQ1 (human reliability): How consistently can two annotators label targets, target sentiment and demand? Use kappa or alpha per field and per genre, measured on the 400 double-labelled comments.
- RQ2 (models): How do TF-IDF (word + character) with LR/SVM, frozen multilingual E5 with LR, and fine-tuned XLM-R compare? Use macro-F1 with bootstrap CIs grouped by video.
- RQ3 (cross-genre): Can one model serve different programmes of the same organization? Train on two genres and test on the third (Drama+Reality→Music, Reality+Music→Drama, Drama+Music→Reality).

## Cross-genre design notes
- Some target types exist only in one genre: contestant and judges in reality, character and story in drama. Score these labels separately.
- Report cross-genre results on (a) sentiment and demand and (b) target types shared across genres. Report genre-specific targets as "unseen in training" and do not average them into the main score.
- Compare each held-out genre with its in-genre result to show the size of the drop.

## Data caution
Earlier pilots (contextual 200/500) used assistant-generated labels. These may be used only for development or as optional extra training data. They are never test or gold data. Final test labels must be human.
