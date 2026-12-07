/** Curated public-safe evidence, reviewed on 6 December 2026. Never import research CSVs here. */
export const COMPONENT_TITLE = "Quantified Audience Demand Mining and Content-Gap Divergence";
export const EVIDENCE_DATE = "6 December 2026";
export const REPO_URL = "https://github.com/Kalharachamod/Framework-for-Underperforming-YouTube-Channels-in-a-Multi-Channel-Media-Organization---J26-DS-334";
export const evidenceUrl = `${REPO_URL}/blob/component-2/docs/research/component2_evidence_register.md`;

export const pilot = { comments: 2000, channels: 5, perChannel: 400, catalogueVideos: 327, coveredVideos: 255 };
export const calibration = { total: 40, candidates: 20, controls: 20, yes: 6, no: 32, unclear: 2, evaluated: 38, tp: 5, fp: 13, fn: 1, tn: 19, categoryMatches: 15 };
export const corpus = { comments: 84002, channels: 8, videos: 10104, months: 19, trainingPool: 70184, expandedHeldOut: 11399 };
export const annotationBatch = { rows: 504, yes: 79, randomYes: 12, randomRows: 200 };
export const bestClassifier = { name: "e5 embeddings + logistic regression", f1: 0.54, recall: 0.79, ruleF1: 0.35 };
export const supplyTopics = { videos: 10104, topics: 151, bertopic: 0.687, lda: 0.407 };
export const partitions = [
  { role: "Calibration only", comments: 396, videos: 37, className: "calibration", description: "All comments from the videos used in the 40-comment calibration; kept out of training and evaluation." },
  { role: "Development", comments: 1293, videos: 175, className: "development", description: "Training and video-grouped validation." },
  { role: "Held-out evaluation", comments: 311, videos: 43, className: "held-out", description: "Frozen evaluation frame; final independent testing is not complete. Prior exposure of 86 overlapping exploratory comments remains unresolved." },
];
export const reviewQueue = { rule: 41, supplementary: 6, controls: 47, total: 94 };
export const partitionFingerprint = "fbc2bdaca6ff73987e257a3408d23ea405e062168a4a535218f5ac4117a46f9f";

export type StageStatus = "Completed" | "Diagnostic" | "Redesigned" | "In progress" | "Planned";
export interface ResearchStage {
  id: string; title: string; status: StageStatus; date: string; source: string;
  intent: string; rationale: string; data: string; implementation: string; evidence: string; problem: string; next: string;
}
export const stages: ResearchStage[] = [
  {
    id: "preparation", title: "Data collection and preparation", status: "Completed",
    date: "14 Oct 2026 · implementation checkpoint", source: "d08d1c3; pilot extraction SQL; dataset_quality_summary.csv (local)",
    intent: "Prepare an auditable multilingual pilot from the team's shared YouTube collection pipeline.",
    rationale: "Use a traceable local snapshot and conservative cleaning so request meaning, negation, Sinhala and code-mixing survive preprocessing.",
    data: "2,000 comments, five channels and 400 comments per channel. The local catalogue has 327 videos; comments cover 255 of them. Sinhala, Singlish, English, mixed scripts and emoji are present.",
    implementation: "The shared collectors store channels, videos, comments and reply metadata. Component 2 SQL selects up to 400 non-empty comments per channel using deterministic MD5 ordering across videos. Validation checks IDs, joins, empty text and channel consistency. Unicode NFC, whitespace and URL normalization retain emoji; short, repeated and spam-like text is flagged.",
    evidence: "Quality summary: 2,000 unique comment IDs, zero duplicate comment/video IDs, zero empty comments, zero missing video context and zero channel mismatches.",
    problem: "Latin script can be English or Singlish, and a single word or emoji cannot establish demand, so meaning must be judged with context.",
    next: "Prepare annotation with source text and video context; keep the exact raw text separately from NFC processing text.",
  },
  {
    id: "annotation", title: "Initial 300-comment annotation workflow", status: "Completed",
    date: "14–15 Oct 2026 · Git checkpoints", source: "7969e08, bd9f7d0, 3e7603f; annotation_portal/README.md",
    intent: "Let annotators distinguish DEMAND, NON_DEMAND and UNCLEAR, with a separate spam decision.",
    rationale: "Human interpretation with video and parent-comment context is needed before supervised learning. A Streamlit portal supports saving, resuming and editing responses.",
    data: "300 comments, 60 per channel. Five sections of 30 comments each, plus a full 300-comment researcher view.",
    implementation: "Deterministic strata cover scripts, emoji, replies and short text. The Streamlit tool shows title/description context, missing-parent flags, private return codes and protected exports, backed by Supabase with row-level security.",
    evidence: "Deployed portal with 300 comments, 6 sections and 450 assignments; 67 live security checks passed.",
    problem: "A three-way DEMAND label could not explain why a comment was or was not demand, which led to the refined eight-category taxonomy.",
    next: "Separate the primary audience signal from actionability and record the requested action, topic and target.",
  },
  {
    id: "taxonomy", title: "Refined audience-demand taxonomy", status: "Completed",
    date: "16 Oct checkpoint; canonical contract 18 Oct 2026", source: "6afa033; decision_guide.md; annotation_schema_v1.md",
    intent: "Explain what a comment expresses independently of whether it requests a channel action.",
    rationale: "A single DEMAND label hides whether a viewer asks for a new video, expresses a preference, seeks information or merely reacts. Eight categories plus separate actionability retain that distinction.",
    data: "The decision guide and the 40 researcher-labelled calibration comments.",
    implementation: "One primary signal; optional secondary signals; YES/NO/UNCLEAR actionability; requested topic, action, format and target; raw-text evidence; separate spam decision.",
    evidence: "Schema version component2.audience-demand.v1 validates vocabulary and text hashes, with exact raw text and NFC text kept separately.",
    problem: "A schedule question can be an information need without requesting new content, and praise does not imply a content change, so actionability is decided separately.",
    next: "Diagnose the rule screener on a calibration set before any model training.",
  },
  {
    id: "calibration", title: "Experiment 1 · 40-comment calibration", status: "Diagnostic",
    date: "16 Oct 2026 · tooling checkpoint", source: "6afa033; first_calibration_report.md; metrics.json",
    intent: "Test whether a transparent multilingual rule screener captures genuine actionable requests.",
    rationale: "A small diagnostic makes false positives and missed requests visible before investing in a multilingual classifier.",
    data: "40 comments: 20 rule candidates and 20 controls, four of each per channel. Researcher decisions: 6 YES, 32 NO and 2 UNCLEAR.",
    implementation: "Run the original rules unchanged. Exclude the two UNCLEAR rows from binary evaluation; keep all 40 in the eight-category comparison.",
    evidence: "38 evaluable rows: TP 5, FP 13, FN 1, TN 19. Precision 27.78%, recall 83.33%, F1 41.67%. Eight-category agreement between rules and researcher labels: 15/40 = 37.50%.",
    problem: "Recall is high but precision is low: 13 of 18 flagged comments were not requests. Keyword rules cannot separate requests from praise and discussion.",
    next: "Freeze the calibration and analyse every error before designing the next experiment.",
  },
  {
    id: "errors", title: "Experiment 1B · Error analysis", status: "Completed",
    date: "16 Oct 2026 · tooling checkpoint", source: "6afa033; experiment_1b_error_analysis.md (local)",
    intent: "Explain the 13 false positives and one false negative in their linguistic and video context.",
    rationale: "Lexical triggers do not resolve sentence meaning, request targets or implied creative preferences.",
    data: "The frozen 40-comment calibration with per-comment baseline evidence and researcher notes.",
    implementation: "Assign one main error explanation to each of the 14 binary errors and inspect secondary factors. The rules and labels stay unchanged.",
    evidence: "Main categories: contextual Sinhala/Singlish misunderstanding 3; praise/reaction 4; keyword overreach 1; missing context 2; external request target 2; implicit storyline preference 1; broad-candidate/actionability mismatch 1.",
    problem: "Tokens such as one, new and episode occur in grammar, names, programme references and praise. Requests to outside institutions are not channel requests.",
    next: "Record target and context in the schema; prepare separate representative and demand-enriched samples.",
  },
  {
    id: "sample", title: "Experiment 2A · Initial 500-comment sample", status: "Redesigned",
    date: "16 Oct 2026 · implementation checkpoint", source: "prepare_experiment_2a.py; experiment_2a_methodology.md (local)",
    intent: "Create a 500-comment exploratory pool and a separate candidate-enriched development pool.",
    rationale: "100 comments per channel supports channel-balanced exploration; testing requires keeping related video context out of model development.",
    data: "500 comments from the 2,000-comment pilot, 100 per channel, with video and reply context.",
    implementation: "Sample comments first, then reserve every associated video and its other comments.",
    evidence: "The 500 rows touch 197 of 255 comment-covered videos, leaving only five rows for the enriched queue.",
    problem: "Comment-first sampling spreads across videos, so protecting whole video groups consumes nearly the full pilot.",
    next: "Audit video allocation, candidate attrition and calibration overlap.",
  },
  {
    id: "leakage", title: "Experiment 2A.1 · Leakage investigation", status: "Completed",
    date: "16 Oct 2026 · commit 6afa033", source: "dataset_split_and_leakage_audit.md",
    intent: "Check whether the original evaluation split leaves usable, independent development data.",
    rationale: "Comments from the same video share topic and context. Splitting them across development and test rewards memorization rather than generalization.",
    data: "The full pilot, the 500-comment sample, the video split manifest and the 40 calibration IDs.",
    implementation: "Join comment IDs to video groups, count full-video partitions, compare calibration IDs and videos, and trace candidate losses.",
    evidence: "197 evaluation videos contain 1,825 comments (91.25% of the pilot); only 155 comments across 53 videos remained for training.",
    problem: "The old grouping avoided video overlap but caused severe data attrition and overlapped the calibration set.",
    next: "Freeze a video-first partition that excludes every calibration-source video.",
  },
  {
    id: "split", title: "Experiment 2A.2 · Corrected video-grouped split", status: "Completed",
    date: "18 Oct 2026 · partition lock seed 20261018", source: "experiment_2a2_protocol.md; experiment_2a2_partition_lock.json",
    intent: "Establish a reproducible boundary before annotation and model development.",
    rationale: "Sample videos first and keep their comments together, preserving a viable development pool and a separate evaluation set.",
    data: "All 2,000 pilot comments across 255 videos; every calibration video is excluded from development and evaluation.",
    implementation: "Within each channel and chronological quartile, seeded SHA-256 ranking selects about 20% of videos. Source hashes, roles and the partition fingerprint are frozen; a training guard rejects protected, unknown, duplicate and conflicting IDs.",
    evidence: "Calibration-only: 396 comments / 37 videos. Development: 1,293 / 175. Held-out: 311 / 43. A blinded 94-comment development queue (41 rule candidates, 6 supplementary, 47 matched controls).",
    problem: "The enriched 47:47 queue is designed for training, not for estimating how common demand is, so a random sample is added later.",
    next: "Expand the corpus over time and add retrieval-based candidates.",
  },
  {
    id: "expansion", title: "Experiment 2B and 3A · Retrieval and expanded corpus", status: "Completed",
    date: "19 Oct 2026", source: "prepare_experiment_2b.py; build_expanded_corpus.py; experiment_3a_corpus_lock.json",
    intent: "Find more demand candidates and collect enough history for topic modelling and temporal validation.",
    rationale: "Demand is rare and the pilot covered only days for some channels. Entertainment channels publish in seasons, which supports season-to-season validation.",
    data: "84,002 comments from 8 Derana channels over 19 months, and metadata for 10,104 videos.",
    implementation: "Word, character and combined TF-IDF retrieval from the six calibration requests (Experiment 2B). Read-only YouTube Data API collection with salted commenter hashes; new comments on protected videos are quarantined and a fresh video-grouped held-out slice is reserved (Experiment 3A).",
    evidence: "A frozen v2 corpus lock; 70,184 training-pool comments, 11,399 expanded held-out comments, and the original 2A.2 partition unchanged.",
    problem: "Most demand on these channels concerns existing programmes (judges, songs, storylines) rather than entirely new topics.",
    next: "Annotate a mixed batch and model content supply.",
  },
  {
    id: "supply", title: "Experiment 3B · Content-supply topics", status: "Completed",
    date: "19 Oct 2026", source: "supply_topics.py; experiment_3_protocol.md",
    intent: "Describe what each channel publishes as topic distributions.",
    rationale: "Supply must be represented in the same semantic space as audience demand before divergence is computed.",
    data: "10,104 video titles and descriptions; channel boilerplate and crew credits removed automatically.",
    implementation: "BERTopic on multilingual-e5-small embeddings (pinned revision shared with Component 3), compared with LDA using the same number of topics and c_v coherence.",
    evidence: "151 topics. Mean c_v: BERTopic 0.687 vs LDA 0.407; 0.577 vs 0.371 after excluding cast-list topics.",
    problem: "One channel (TV Derana) dominates an organisation-wide model, so channel-specific topic spaces are used for the gap analysis.",
    next: "Build demand topics anchored on audience comments.",
  },
  {
    id: "classifier", title: "Experiment 3C and 3D · Annotation batch and first classifiers", status: "Completed",
    date: "19 Oct 2026", source: "prepare_experiment_3c.py; experiment_3d_classifiers.py",
    intent: "Label a mixed sample and train the first demand classifiers.",
    rationale: "A random sample measures how common demand is; retrieval samples supply enough positive examples to train on.",
    data: "504 comments: 154 queue, 200 random, 150 retrieval candidates (rules, TF-IDF, e5). Researcher-reviewed labels: 79 YES.",
    implementation: "Video-grouped stratified 5-fold cross-validation over 5 seeds: TF-IDF + logistic regression, TF-IDF + linear SVM and e5 embeddings + logistic regression, against the frozen rule baseline.",
    evidence: "Demand in the random sample: 6.0% (12/200). Similarity retrieval found demand at 36% vs 20% for rules. F1: e5 + LR 0.54, TF-IDF + LR 0.50, linear SVM 0.47, rules 0.35.",
    problem: "TF-IDF models are precise but miss requests; e5 finds most requests with more false alarms, so a two-stage filter is used.",
    next: "Separate meaningful comments from reactions, build demand topics and compute JSD per channel.",
  },
  {
    id: "gap-experiment", title: "Experiment 4A · Exploratory topics and divergence", status: "Diagnostic",
    date: "From 20 Oct 2026", source: "experiment_4a_protocol.md; experiment_4a_demand_supply.py",
    intent: "Quantify where audience demand and channel supply diverge.",
    rationale: "JSD measures overall mismatch; per-topic contributions and unique-requester counts show where the gaps are.",
    data: "Meaningful comments and detected requests from the 70,184-comment training pool; supply topics for the same channels.",
    implementation: "Channel-specific shared topic space, demand and supply distributions, JSD with per-topic contributions, and season-to-season validation on Dream Star and Derana 60 Plus.",
    evidence: "Dream Star Season 2025 attention-versus-supply JSD 0.155; request-weighted JSD about 0.140. Raw embeddings placed 890 of 967 videos in one topic.",
    problem: "Attention is not actionable demand. Topic assignment, sparse requests and season carryover limit interpretation; divergence does not prove an unmet opportunity.",
    next: "Verify request extraction and supply alignment before treating an exploratory gap as a recommendation.",
  },
  {
    id: "review-reliability",
    title: "Experiment 4B · Independent review and structured understanding",
    status: "Diagnostic",
    source: "evaluate_experiment_4b.py; experiment_4b_protocol.md",
    intent: "Measure whether intent, target and stance decisions are consistent.",
    rationale: "Human reference quality must be assessed before judging a classifier.",
    data: "200-comment Dream Star reference; a 50-comment second-reviewer subset; 40 separate development comments.",
    implementation: "Preserve independent decisions, compare agreement and adjudicate disagreements. Score repeated target categories without silently overwriting them.",
    evidence: "Before adjudication, intent agreement was 18/50 (36%), with Cohen’s kappa 0.194. Shared-target stance agreement was 50/55; that is conditional agreement, not end-to-end extraction accuracy.",
    problem: "Eight-way intent boundaries were difficult. Researcher adjudication does not retroactively improve independent agreement; the development and reference sets also share some videos.",
    next: "Retain original decisions and document policy uncertainty; do not present this inspected reference as a fresh final test.",
    date: "",
  },
  {
    id: "intent-models",
    title: "Experiment 4C · Eight-intent classification",
    status: "Diagnostic",
    source: "experiment_4c_local_intents.py",
    intent: "Test whether models distinguish eight audience signals, rather than only YES versus NO requests.",
    rationale: "Binary request F1 cannot establish reliable eight-class understanding.",
    data: "291 eligible reviewed training comments; an existing 200-comment Dream Star reference.",
    implementation: "Compare word/character TF-IDF + logistic regression with frozen multilingual E5 + logistic regression; select settings using grouped training validation.",
    evidence: "On the existing reference: TF-IDF accuracy 36.0%, fixed-eight macro-F1 0.192; E5 accuracy 16.5%, macro-F1 0.101.",
    problem: "Imbalance, limited examples and ambiguous intent boundaries remain. These results are not the earlier binary F1 of 0.54.",
    next: "Inspect domain and label quality before increasing model complexity.",
    date: "",
  },
  {
    id: "domain-audit",
    title: "Experiment 4D · Language, context and domain audit",
    status: "Completed",
    source: "experiment_4d_language_domain.py",
    intent: "Check what can be claimed about transfer from entertainment to news.",
    rationale: "A political opinion, a programme preference and a channel-directed request need different contextual interpretation.",
    data: "Local news corpus and legacy news/sports references; a separate 100-comment news review template.",
    implementation: "Audit script groups and domain coverage; prepare blank context-aware review templates without inventing parent comments.",
    evidence: "Script grouping supports diagnostics, but Latin script does not distinguish English from Singlish. The 100-comment template is preparation, not 100 completed human labels.",
    problem: "Legacy news labels follow a different policy and contain few verified requests; broad news transfer is not established.",
    next: "Use domain-specific evidence and preserve missing-context flags; avoid claiming language-level validation from script detection.",
    date: "",
  },
  {
    id: "augmentation-review",
    title: "Experiments 4E–4F · AI augmentation and reviewed-label comparison",
    status: "Diagnostic",
    source: "experiment_4e_ai_training.py; experiment_4f_reviewed_comparison.py",
    intent: "Test whether extra labels help, while separating AI-only labels from researcher-reviewed evidence.",
    rationale: "More labels do not necessarily mean more reliable training data.",
    data: "1,500 AI-only examples (500 entertainment, 1,000 news); 60 researcher-reviewed QC examples (30 per domain).",
    implementation: "Keep original labels unchanged. Compare original AI, reviewed and separately AI-adjudicated augmentation conditions.",
    evidence: "Primary-intent QC agreement: 43/60 (71.7%); entertainment 24/30 (80.0%), news 19/30 (63.3%). The review sampled six initial predicted classes; it was not an independent annotator study.",
    problem: "This purposive QC is not independent annotator reliability or population accuracy. AI-only examples are not verified positive training labels; augmentation did not establish a reliable final model.",
    next: "Preserve provenance and use the original reviewed 60, rather than AI-adjudicated labels, in the bounded Colab comparison.",
    date: "",
  },
  {
    id: "xlmr",
    title: "Experiment 4G · XLM-R training audit and corrective comparison",
    status: "Diagnostic",
    source: "colab/colab_experiment.py; colab/component2_learning_diagnostic_v3.py; colab/component2_corrective_experiment.py; checkpoint_20261205.txt",
    intent: "Determine whether weak results reflect a broken training path or insufficient generalization.",
    rationale: "A larger multilingual model must justify its complexity through measured improvement.",
    data: "351 reviewed training comments (291 + 60); a 29-comment training-only diagnostic; the existing 200-comment reference.",
    implementation: "Partially fine-tune the final two encoder layers and classification head. Audit gradients, weight changes and frozen layers; compare a faster head learning rate in one corrective run.",
    evidence: "The faster-head diagnostic memorized 29/29 training comments. Corrective reference accuracy was 18.5%, macro-F1 0.140; TF-IDF achieved 37.0% and 0.199. TF-IDF also led the development comparison.",
    problem: "Memorization is not generalization. No fatal optimizer bug was established; the corrective run did not deliver a reliable intent classifier. Diagnostic-driven changes also limit independence of development scores.",
    next: "Stop repeating this configuration; assess the existing binary detector and gap evidence before choosing the prototype scope.",
    date: "",
  },
  {
    id: "next",
    title: "Next stage · Evidence-led prototype",
    status: "In progress",
    source: "checkpoint_20261205.txt",
    intent: "Choose a defensible end-to-end demonstration using existing evidence.",
    rationale: "Prioritize reliable, interpretable decision support over an unsupported claim of fully automatic understanding.",
    data: "Existing binary-demand results, reviewed labels, topic/JSD diagnostics and supply metadata.",
    implementation: "Next activity: review binary-demand errors and supply alignment; define what needs human confirmation and what the group integration will receive.",
    evidence: "Model comparisons and training diagnostics are complete. No reliable final eight-intent classifier or new independent final test has been established.",
    problem: "Potential exposure of 86 held-out comments, weak intent agreement and uncertain supply assignment remain unresolved.",
    next: "Agree the prototype boundary, verify a focused programme case, and establish an independent evaluation before making content-opportunity claims.",
    date: "",
  },
];

export const taxonomy = [
  ["EXPLICIT_CONTENT_REQUEST", "Explicit content request", "A direct request for a topic, guest, video, full version or re-upload aimed at the channel."],
  ["CONTENT_CHANGE_PREFERENCE", "Content-change preference", "A requested change in storyline, cast, judges, format, subtitles, language or presentation; simple enjoyment is insufficient."],
  ["INFORMATION_NEED", "Information need", "A question or request for clarification. Actionability depends on whether it asks for a channel content action."],
  ["CONTENT_QUALITY_FEEDBACK", "Content-quality feedback", "Comments about production or story quality. A complaint alone need not contain a specific requested action."],
  ["TOPICAL_INTEREST_OR_DISCUSSION", "Topical discussion", "An opinion or discussion of the current subject without a future channel content request."],
  ["ORDINARY_REACTION", "Ordinary reaction", "Praise, criticism, thanks or emoji without an actionable request."],
  ["SPAM_OR_IRRELEVANT", "Spam or irrelevant", "Promotion or unrelated material. Spam is also recorded as a separate decision."],
  ["UNCLEAR", "Unclear signal", "Insufficient or ambiguous evidence; uncertainty is recorded instead of forcing a decision."],
] as const;

export type SignalCode = (typeof taxonomy)[number][0];
export interface ResearchExample {
  title: string; signal: SignalCode; channel: string; videoTitle: string; text: string; human: string; baseline: string; ruleOutcome: string; explanation: string; source: string; illustrative?: boolean;
}
export const examples: ResearchExample[] = [
  { title: "Request for the full performance", signal: "EXPLICIT_CONTENT_REQUEST", channel: "Dream Star", videoTitle: "මම නම් ආසයි... 🥰🥰 (Mashup) Janani Imathma | Dream Star Season 12 | TV Derana", text: "Oyage me song eka last Saturday programme eken cut wela. Meke full mashup eka upload karanna pls.. Ahanna", human: "YES", baseline: "Candidate · CONTENT_CHANGE_PREFERENCE", ruleOutcome: "True positive", explanation: "The viewer says the song was cut from last Saturday's programme and asks the channel to upload the full mashup. It names a specific piece of content the channel can publish.", source: "Annotation batch 1 · B1-0405" },
  { title: "Keep the singer's established look", signal: "CONTENT_CHANGE_PREFERENCE", channel: "FM Derana", videoTitle: "ර⁣ටේම ආදරය දිනාගත් සිංදු කියන තාත්තා දෙරණට | Fm Derana Chart Show", text: "අනේ ඔහුට ආවේනික curly hair එක ඔහුට ලස්සනයි. ප්‍රතිරූපය වෙනස් කරන්න එපා.", human: "YES", baseline: "Not a candidate · UNCLEAR", ruleOutcome: "False negative", explanation: "The viewer says the singer's natural curly hair suits him and asks that his image not be changed. It is a request about how the programme presents him, but none of its wording matched the rules' word lists.", source: "Annotation batch 1 · B1-0043" },
  { title: "A question about a missing full episode", signal: "INFORMATION_NEED", channel: "Derana Little Star", videoTitle: "Kiyaana Dinuli | Derana Little Star Season 13 | Episode 28 | TV Derana", text: "Meke ai full episode eka naththe", human: "YES", baseline: "Candidate · CONTENT_CHANGE_PREFERENCE", ruleOutcome: "True positive", explanation: "The viewer asks why the full episode is not available. It is phrased as a question, but it points to content the channel could upload. When many viewers ask the same question, the repeated information need points to real demand for full-episode uploads.", source: "Annotation batch 1 · B1-0494" },
  { title: "Concern about story quality", signal: "CONTENT_QUALITY_FEEDBACK", channel: "TV Derana", videoTitle: "Husmak Lagin (හුස්මක් ලඟින්) | Episode 105 | 06th October 2026", text: "Me kathavanm supri kalayak yaddi pata kurullo vage epa karaviyda danna", human: "NO", baseline: "Candidate · EXPLICIT_CONTENT_REQUEST", ruleOutcome: "False positive", explanation: "The viewer praises the drama but worries its quality may fall later. It is quality feedback without a specific requested change; the rules were triggered by the word ‘danna’.", source: "Calibration row 36" },
  { title: "A wish about Sri Lankan films", signal: "TOPICAL_INTEREST_OR_DISCUSSION", channel: "Lokaya Saha Lokayo", videoTitle: "මුතුගල සර් සිනමාවට.. ගුරුවරයෙක් වගේම සුපිරි නලුවෙක්නේ | Dinesh muthugala movie | Soorya sinhala film", text: "lankave films hollywood venna one ikmanin", human: "NO", baseline: "Candidate · EXPLICIT_CONTENT_REQUEST", ruleOutcome: "False positive", explanation: "The viewer wishes that Sri Lankan films would soon reach Hollywood level. It is an opinion about films in general and asks the channel to produce nothing. The rules read the Singlish word ‘one’ (meaning ‘should’) as a request.", source: "Annotation batch 1 · B1-0089" },
  { title: "Praise for a performance", signal: "ORDINARY_REACTION", channel: "Dream Star", videoTitle: "Ko Ma Pathu Obe Adare (කෝ මා පැතූ ඔබේ ආදරේ) Thenuka Waragoda | Dream Star Season 12 | TV Derana", text: "Excellent singing. You are indeed a star❤", human: "NO", baseline: "Not a candidate · TOPICAL_INTEREST_OR_DISCUSSION", ruleOutcome: "True negative", explanation: "The viewer praises the singer. Praise and good wishes are reactions, so no action is requested from the channel.", source: "Annotation batch 1 · B1-0016" },
  { title: "Self-promotion phrased as a request", signal: "SPAM_OR_IRRELEVANT", channel: "Lokaya Saha Lokayo", videoTitle: "සෙංකඩගල අසිරිමත් චිත්‍ර ප්‍රදර්ශනය", text: "මන් social media app එකක් හදනො… tv දෙරනට පුළුවන් වෙද… මාගෙ ඇප්ප් එකක උපකාරයක් ලබා දෙන්න😢", human: "NO · SPAM", baseline: "Not a candidate · UNCLEAR", ruleOutcome: "True negative", explanation: "The viewer says they are building a social media app and asks TV Derana to help launch it. It is phrased as a request, but it promotes the commenter's own product and is unrelated to the programme, so it is recorded as SPAM_OR_IRRELEVANT and never counted as demand.", source: "Annotation batch 1 · B1-0430 · excerpt" },
  { title: "A comment that cannot be interpreted", signal: "UNCLEAR", channel: "FM Derana", videoTitle: "මොකක්ද මේ හැමෝම කතා වෙන රැප් අර්බුදය. | Rap | FM Derana Chart Show", text: "Sharira apa pita maliya ganwa filawa apa pita", human: "UNCLEAR", baseline: "Not a candidate · UNCLEAR", ruleOutcome: "Excluded (UNCLEAR)", explanation: "The wording is garbled, so neither the topic nor any request can be recognised. The signal is recorded as UNCLEAR instead of guessing.", source: "Annotation batch 1 · B1-0424" },
];

export const comparisons = [
  { title: "Annotation taxonomy", before: "DEMAND / NON_DEMAND / UNCLEAR compresses the audience signal into one decision.", after: "Eight primary signals plus independent actionability, action, topic, format and target explain the decision.", why: "A question can remain INFORMATION_NEED without becoming actionable demand, and every error becomes explainable by category." },
  { title: "Sampling unit", before: "Sample 500 comments, then reserve all 197 videos they touch: 1,825 comments are consumed by evaluation groups.", after: "Exclude calibration videos, sample eligible videos within channel/time strata, and keep all comments from a video in one role.", why: "The corrected boundary preserves 1,293 development comments and 311 held-out comments without crossing video roles." },
  { title: "Rules and human decisions", before: "84 automatic pilot candidates could be mistaken for 84 verified requests.", after: "Rules, TF-IDF and e5 retrieval nominate candidates; researcher decisions establish actionability.", why: "The calibration's 13 false positives show why a candidate flag cannot become ground truth or a prevalence count." },
  { title: "Rules versus trained classifiers", before: "Keyword rules: F1 0.35 on the 490 binary batch-1 labels.", after: "Trained classifiers with video-grouped cross-validation: F1 0.47–0.54; e5 embeddings recover 79% of requests.", why: "Binary screening improved within this experiment; it does not establish language-specific understanding or reliable eight-intent classification." },
  { title: "Global JSD and topic direction", before: "A single symmetric divergence value summarizes overall demand–supply mismatch, without saying which side has more of a topic.", after: "Compare aligned demand share P(topic) and supply share Q(topic); report the signed P−Q contribution alongside global JSD.", why: "A positive topic difference indicates undersupply relative to audience attention, supported by explicit request counts." },
];

export const futurePipeline = [
  { name: "Multilingual comments", status: "Implemented", detail: "84,002 comments from 8 Derana channels over 19 months, with validation and conservative multilingual preprocessing." },
  { name: "Demand identification", status: "Implemented", detail: "Binary screening implemented (historical F1 0.54); eight-intent models remain unreliable. These are separate tasks." },
  { name: "Content-supply modelling", status: "Implemented", detail: "BERTopic on 10,104 videos with LDA comparison (c_v 0.687 vs 0.407)." },
  { name: "Demand-topic modelling", status: "Partial", detail: "Channel-specific topics from meaningful comments and detected requests." },
  { name: "Aligned topic distributions", status: "Partial", detail: "Demand and supply represented in the same multilingual e5 semantic space." },
  { name: "Jensen–Shannon Divergence", status: "Partial", detail: "Exploratory Dream Star attention–supply JSD 0.155; not a validated measure of unmet requests." },
  { name: "Directional gap analysis", status: "Partial", detail: "Per-topic shares and contributions are displayed; request verification and supply alignment remain necessary." },
  { name: "Validated content opportunities", status: "Planned", detail: "Season-to-season validation on Dream Star and Derana 60 Plus, plus manual review of the top gaps." },
];

export const researchQuestions = [
  ["What problem does Component 2 solve?", "Channels receive many reactions but need to know which comments express genuine content requests. Component 2 identifies that demand in Sinhala, Singlish and English comments, aligns it with what the channel publishes in a shared topic space, and quantifies the gaps."],
  ["Why use multilingual NLP?", "The comments mix Sinhala script, Singlish, English and emoji. Meaning depends on code-mixing and context, so preprocessing preserves the original language and multilingual embeddings compare meaning across scripts."],
  ["Why was the initial annotation approach insufficient?", "DEMAND/NON_DEMAND/UNCLEAR does not explain whether a viewer is reacting, asking a factual question, requesting a re-upload or expressing a storyline preference. The refined schema separates eight primary signals from actionability and structured request details."],
  ["What did the 40-comment calibration show?", "On 38 binary-evaluable rows, the unchanged rules produced 5 TP, 13 FP, 1 FN and 19 TN: 27.78% precision, 83.33% recall and 41.67% F1. Keyword rules find requests but raise many false alarms."],
  ["What is precision versus recall?", "Precision asks how many flagged cases were actionable: 5/(5+13). Recall asks how many actionable cases were found: 5/(5+1). F1 balances the two."],
  ["What is data leakage?", "Information from evaluation leaking into development. Comments from one video share context, so splitting them between training and test exaggerates performance. Grouped classifier splits keep connected videos and duplicate texts together; the 4B prompt-development/reference sets share some videos, so that comparison is not fresh independent testing."],
  ["Why did we change the dataset split?", "The original 500-comment sample touched 197 videos, reserving 1,825 comments and leaving 155 for training. Video-first splitting now separates 396 calibration-only, 1,293 development and 311 held-out comments."],
  ["How well do the classifiers work?", "With video-grouped 5-fold cross-validation over 5 seeds, e5 embeddings + logistic regression reach F1 0.54 and find 79% of requests; TF-IDF models reach 0.47–0.50 with higher precision. These are historical binary results. Later eight-intent classification remains weak: on the existing 200-comment reference, TF-IDF reached accuracy 37.0% and macro-F1 0.199, versus corrective XLM-R 18.5% and 0.140. The tasks and evaluation designs differ."],
  ["How common is genuine demand?", "In a random sample of 200 comments, 6.0% were actionable requests (95% CI 3.5–10.2%). Similarity retrieval raises the yield to 36%, which is how enough training examples were collected."],
  ["What is JSD?", "Jensen–Shannon Divergence is the average KL divergence of two distributions from their mean: JSD(P,Q) = ½ KL(P‖M) + ½ KL(Q‖M), M=(P+Q)/2. It is symmetric and, with base-2 logarithms, ranges from 0 to 1. SciPy's jensenshannon returns the square-root distance, so the divergence itself is computed directly."],
  ["What comes next?", "Review the existing binary detector and topic/supply alignment, agree an evidence-led prototype boundary, and establish independent final evaluation. Do not automatically launch more annotation or model searches."],
] as const;

/** Experiment 4A aggregates for Dream Star (shares of meaningful comments and of videos per topic). */
export interface GapTopic { name: string; keywords: string; interest: number; supply: number; comments: number; videos: number; jsdContribution: number }
export interface GapWindow { id: string; label: string; period: string; jsd: number; jsdExact: number; jsdRange: [number, number]; comments: number; videos: number; topics: GapTopic[] }
export const dreamStarGap: { channel: string; windows: GapWindow[] } = {
  channel: "Dream Star",
  windows: [
    {
      id: "season_2025", label: "Season 2025", period: "Apr 2025 – Jan 2026", jsd: 0.155, jsdExact: 0.15521, jsdRange: [0.119, 0.243], comments: 12239, videos: 896,
      topics: [
        { name: "Support for Pahanmi, Anupama and Janani", keywords: "pahanmi · anupama · janani · ane", interest: 10.3, supply: 2.2, comments: 1261, videos: 20, jsdContribution: 0.02032 },
        { name: "Contestant praise", keywords: "lassanai · oya · pahanmi · anupama", interest: 9.6, supply: 2.8, comments: 1179, videos: 25, jsdContribution: 0.01438 },
        { name: "Nipuni and her songs", keywords: "sinduwa · nipuni · lassanai · sindu", interest: 9.1, supply: 2.6, comments: 1118, videos: 23, jsdContribution: 0.01410 },
        { name: "Performance reactions", keywords: "oya · harima · very · pahanmi", interest: 8.0, supply: 2.3, comments: 979, videos: 21, jsdContribution: 0.01179 },
        { name: "Voting", keywords: "vote · votes · sing · kiyala", interest: 6.1, supply: 0.4, comments: 749, videos: 4, jsdContribution: 0.02107 },
        { name: "Finals", keywords: "final · finals · innama · nipuni", interest: 3.8, supply: 7.8, comments: 470, videos: 70, jsdContribution: 0.00498 },
        { name: "Votes, SMS and wild card", keywords: "vote · sms · judge · wild card", interest: 8.4, supply: 13.7, comments: 1024, videos: 123, jsdContribution: 0.00474 },
        { name: "Contestant line-up", keywords: "janani · nipuni · brian · dasith", interest: 5.8, supply: 12.3, comments: 711, videos: 110, jsdContribution: 0.00853 },
        { name: "Songs and lyrics", keywords: "song · voice · group · lyrics", interest: 4.6, supply: 16.0, comments: 559, videos: 143, jsdContribution: 0.02415 },
        { name: "Judges debate (English)", keywords: "judges · should · not · they", interest: 6.6, supply: 19.0, comments: 802, videos: 170, jsdContribution: 0.02275 },
      ],
    },
  ],
};

/** Intended contribution; evaluation status is reported separately in the results. */
export const researchGap: [string, string][] = [
  ["Organizational need", "Multi-channel media organizations need to understand what audiences repeatedly request and discuss across their programmes."],
  ["Context and ambiguity", "The reliability of existing approaches for distinguishing and consolidating these signals from Sinhala, Singlish and English code-mixed YouTube comments remains insufficiently established in this setting."],
  ["Research focus", "This research investigates how to identify recurring discussion themes and channel-directed content requests, and present them with programme-level counts and traceable comment evidence."],
];
export const novelty = {
  statement: "An evidence-linked multilingual audience-request analysis framework that separates audience signals, identifies channel-directed content requests, and groups recurring needs by requested action, subject and format. The framework presents recurring discussion themes and programme- and episode-level request patterns with traceable supporting comments to assist content planning in multi-channel media organizations.",
  parts: [
    ["Separate audience signals", "Distinguish actionable channel-directed requests from reactions, discussion and information needs in Sinhala, Singlish and English comments."],
    ["Consolidate recurring needs", "Group equivalent requests while retaining the requested action, subject and format, with explicit counting rules."],
    ["Trace findings to evidence", "Present programme- and episode-level patterns with supporting comments that a content reviewer can inspect."],
  ] as [string, string][],
};

/** Themes of the 85 researcher-labelled requests (79 batch 1 + 6 calibration); grouping provisional until verified. */
export interface RequestTheme { label: string; count: number; canSupply: boolean; action: string; channels: string; examples: { text: string; channel: string }[] }
export const requestThemes: RequestTheme[] = [
  { label: "Upload missing songs and performances", count: 27, canSupply: true, action: "Upload the performances that were aired but left out", channels: "Dream Star 14 · Derana 60 Plus 13", examples: [
    { text: "Oyage me song eka last Saturday programme eken cut wela. Meke full mashup eka upload karanna pls..", channel: "Dream Star" },
    { text: "Nirmala ammage sinduwa giyapaarath na me paarath na😢😢😢", channel: "Derana 60 Plus" },
    { text: "4 දෙනෙක්ගෙම සින්දු නෑ අද ඇයි ඒ 😮😮😮", channel: "Dream Star" },
  ] },
  { label: "Judges, voting and fairness", count: 19, canSupply: false, action: "Programme feedback: judge panel, voting rules, eliminations", channels: "Dream Star 15 · Derana 60 Plus 3 · Derana Little Star 1", examples: [
    { text: "අනේ කිර්ති පැස්ක්වෙල් සර් නැද්ද 😢", channel: "Dream Star" },
    { text: "විනිෂ්චය අසාධාරනයි. ඉදිරි වටයේදීවත් විනිසුරැවන් වෙනස් කරන්න.", channel: "Derana 60 Plus" },
  ] },
  { label: "Format, guests and presentation", count: 13, canSupply: false, action: "Programme feedback: length, editing, guest choice", channels: "FM Derana 6 · Dream Star 3 · Derana Little Star 2 · others 2", examples: [
    { text: "එකම ටික තුන් පාරක් විතර කියලා කාලය කා දැම්මා නොවැ.", channel: "FM Derana" },
    { text: "peyak wthi thiyanna thibbe", channel: "FM Derana" },
  ] },
  { label: "New content, topics or guests", count: 10, canSupply: true, action: "Make a new video, episode or interview", channels: "FM Derana 5 · Ada Derana Sports 4 · Dream Star 1", examples: [
    { text: "සමාගමේ යක්කු ගැන වීඩියෝ එකක් කරන්නකෝ", channel: "FM Derana" },
    { text: "Kali ammma ganath karanna", channel: "FM Derana" },
    { text: "Ranithma liyanage interview plz", channel: "Ada Derana Sports" },
  ] },
  { label: "Full episodes and regular uploads", count: 8, canSupply: true, action: "Upload full episodes or keep a regular schedule", channels: "FM Derana 4 · Derana Little Star 3 · TV Derana 1", examples: [
    { text: "ai me program eka youtube danne neththde. apita balanna beha ne please full program eka dannna", channel: "Derana Little Star" },
    { text: "Meke ai full episode eka naththe", channel: "Derana Little Star" },
  ] },
  { label: "Storyline and drama", count: 8, canSupply: false, action: "Feedback for writers", channels: "TV Derana 7 · FM Derana 1", examples: [
    { text: "මේ නාට්‍ය ඉවර කරන්න හිතන්නවත් එපා", channel: "TV Derana" },
    { text: "Araligei ammigei taththigei scine wedipura pennannako please", channel: "TV Derana" },
  ] },
];

/** How the numbers flow from the collected corpus to the gap chart (all values are from the experiment outputs). */
export const dataFlow = {
  collected: { comments: 84002, videos: 10104, channels: 8 },
  split: [
    { key: "training", label: "Training pool", comments: 70184, note: "used to build and test the models" },
    { key: "heldout", label: "Held out", comments: 11710, note: "locked for the final test" },
    { key: "calibration", label: "Calibration", comments: 1613, note: "videos of the first 40 labelled comments" },
    { key: "quarantine", label: "Quarantined", comments: 495, note: "later comments on held-out videos" },
  ],
  labelled: { batch: 504, calibration: 40, binary: 490, yes: 79, no: 411 },
  methods: [
    { name: "Keyword rules", f1: 0.35, precision: 0.29, recall: 0.46, chosen: false },
    { name: "TF-IDF + SVM", f1: 0.47, precision: 0.72, recall: 0.37, chosen: false },
    { name: "TF-IDF + logistic regression", f1: 0.50, precision: 0.64, recall: 0.43, chosen: false },
    { name: "e5 + logistic regression", f1: 0.54, precision: 0.41, recall: 0.79, chosen: true },
  ],
  models: [
    { name: "Request classifier", question: "Is this comment a request?", labels: "490 comments · YES / NO", use: "Estimates how many requests there are", score: "F1 0.54 (rules 0.35)" },
    { name: "Meaningful-comment filter", question: "Does it say something about the content, or is it only a reaction or spam?", labels: "489 comments · the 8 signals grouped", use: "Chooses which comments feed the topics", score: "F1 0.88 (a 4-word rule: 0.85)" },
  ],
  dreamStar: { pool: 44070, meaningful: 13249, season2025: 12239 },
};

/** Same training data and inspected reference; never compare these as binary F1. */
export const latestIntentResults = [
  { model: "TF-IDF + logistic regression", accuracy: 0.370, macroF1: 0.199236 },
  { model: "Frozen E5 + logistic regression", accuracy: 0.175, macroF1: 0.116120 },
  { model: "Majority baseline", accuracy: 0.305, macroF1: 0.058429 },
  { model: "Original partial XLM-R", accuracy: 0.280, macroF1: 0.079071 },
  { model: "Corrective partial XLM-R", accuracy: 0.185, macroF1: 0.139762 },
];
