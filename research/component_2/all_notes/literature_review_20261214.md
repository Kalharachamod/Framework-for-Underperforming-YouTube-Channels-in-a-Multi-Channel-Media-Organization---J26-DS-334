# Component 2 | Reading notes, 14 December 2026

Goal: help Sri Lankan media teams identify recurring requests and useful programme feedback in Sinhala, Singlish, English and mixed YouTube comments. Assess publication potential through reproducible comparisons and editor utility. Topic and method remain open pending the other papers.

## 01. Demotte et al. (MERCon 2020), Sentiment Analysis of Sinhala News Comments using Sentence-State LSTM Networks
Sections III–V, Tables I–IV. 5,010 binary-labelled Lankadeepa comments. Reported agreement κ 0.52 for earlier multi-label annotation and 0.92 for binary sentiment. S-LSTM with attention, 300d fastText vs Word2Vec, punctuation comparison retaining '?'. Ten-fold F1 87.91%, accuracy 87.86%. Table III holdout counts imply 878/1002 accuracy, slightly different from Table I. Larger advantages over LSTM on longer texts. No direct comparison with eight-intent macro-F1 or evidence for Singlish.

Test subword features, length slices and preprocessing. Keep numbers, emojis and question marks in the reference condition. Compare flat classification, hierarchical alternatives and separate predictions for intent and channel actionability. An explicit request may target someone else. Consider aspect-level feedback with new labels for aspects and sentiment if editorial value justifies the effort.

## 02. Abdullah et al. (2018), A Comparative Analysis of Common YouTube Comment Spam Filtering Techniques
Sections III–V, Tables I–II. YouTube Data API, 10,000 comments from 100 channels, automatic spam/ham labels, text-only bag of words, nine methods. Reported AGA accuracy 99.11%, ICA–AMUSE 98.34%, LR 92.76%. First 5% training described, ANN also mentions ten folds. FP/FN figures difficult to reconcile with accuracy. No independent Sinhala benchmark.

Keep spam separate from irrelevance. Audit genuine requests wrongly filtered, including contextual links. Compare unfiltered, flagged and deduplicated request rankings under controlled repetition. Measure top-request stability and genuine requests lost. Spam filtering alone cannot demonstrate resistance to manipulation.

## 03. Wijaya et al. (ICoICT 2020), A Simplified Method to Identify the Sarcastic Elements of Bahasa Indonesia in Youtube Comments
Sections III–V, Tables IV–VII. One Indonesian political channel, seven months, 119,255 total, 7,198 human-labelled (2,279 sarcastic), 80/20. Naive Bayes with 1–10 grams, stopwords and slang normalization comparison. LDA found ten topics. Table VII normalized trigram accuracy 0.802, precision 0.938, recall 0.401 (183 of 456). Abstract combines metrics from different settings. No evidence for transfer to Sri Lanka.

Review sarcasm as a difficult subset, preserve underlying requests and record target. Compare comment alone vs title plus available parent. Compare LDA and embedding clusters for recurring actions, manually verify examples. Topic frequency alone cannot establish demand.

## Decisions still open
40 calibration comments separate. Proposed 500 main comments, 4 channels across news and entertainment, Derana/Hiru/ITN candidates. Preserve video-disjoint train/dev/test and check duplicate leakage. Independently double-label a subset before adjudication. Record class support and agreement. Increase labelled counts only as indicated by development learning curves and rare-class coverage. 1,000/1,500/2,000 are possible milestones, not publication requirements. Keep final test sealed. Measure actual labelling time and consistency before setting daily quotas.
Evaluate intent macro-F1, per-class precision/recall, actionability and editor-confirmed usefulness of top recurring requests. These are proposals, not completed experiments or novelty claims.

## 04. Qosim et al. (EIConCIT 2021), Cabinet reshuffle opinion classification using 1D CNN
DOI 10.1109/EIConCIT50028.2021.9431884. Tables II, IV–VIII. One Indonesian government video, 515 manual labels (479 positive, 25 negative, 11 neutral), 75/25 split. Keras embeddings, Conv1D, pooling, dropout, softmax. At epoch 300 training accuracy reached 100% and validation accuracy fell to 94%. Reported CNN 96% vs Naive Bayes 93%. Table VI implies always predicting positive scores 124/129 = 96.12%. Approximate macro-F1 from rounded values is 0.457. Table VII reverses minority supports relative to VI. Use a majority baseline, per-class support, recall and macro-F1 on unseen videos.

## 05. Dhanalakshmi et al. (CISCON 2024), Automated Sentiment Analysis for Instant Feedback on YouTube videos through comments
DOI 10.1109/CISCON62171.2024.10696587. Sections IV–VI. YouTube Data API v3, top-level only, VADER and charts. Table I lists five extraction examples totalling 4,388. Results show four 100-comment breakdowns (positive/neutral/negative): product 49/42/9, education 51/35/14, music 64/31/5, news 42/33/25. Video lists differ. Counts describe predictions. No independent labelled accuracy or measured time savings reported. Separate reactions to news subjects from broadcaster feedback.

## 06. Rathod et al. (IC2SDT 2024), Comment Compass
DOI 10.1109/IC2SDT62152.2024.10696483. Sections III–IV, Figs. 2–4. Python scraping, VADER and OpenAI prompts for requested topics, criticism and recurring questions. One demonstrated Mr Manny Harvard video, 276 comments (135 positive, 102 neutral, 39 negative). Authors acknowledge AI inaccuracies and manual verification. No per-request counts, independent evidence matching or measured engagement lift reported. Direct prior work on actionable insights.

## Proposed comparison after papers 04–06
Compare a fixed AI prompt with intent + actionability + action/target extraction + grouping on identical held-out Sri Lankan news and entertainment comments. Match context and separately test adding title and parent. Separate inferred ideas from requests. Show supporting comments, count distinct commenters where possible and test repeated-copy sensitivity. Independent bilingual reviewers should check top-five evidence precision, missed requests against a reference list, count error and editor decision time. Five comments per video can test labels but cannot establish episode-wide rankings. Reserve larger separate held-out episode pools with documented collection windows and coverage. No protocol changes yet.


## 07. Rahyadi et al. (ICBIR 2023), Corpse Whisper
DOI 10.1109/ICBIR57571.2023.10147564. Sections III–V, Tables I and IV, Figs. 9–12. Purposively selected one viral Indonesian horror film. Hadzy for comments, manual polarity coding and sarcasm review, Social Blade for channel trends. Apparent praise sometimes conveyed boredom or criticism of acting, audio or plot. Table I reports 4,122 positive and 134 negative, Table IV reports 386 sarcastic within apparent positives. Text also mentions 277 comments without reconciling counts. Methods end in September 2022, conclusion in August. External publicity and channel-level trends prevent causal attribution of growth to sarcasm. Audit apparent praise and sarcasm separately from intent. Do not equate activity with approval or demand.

## 08. Pradhan (ICIIP 2021), Extracting Sentiments from YouTube Comments
DOI 10.1109/ICIIP53038.2021.9702561. Sections IV–VI, Figs. 3–7. YouTube Data API v3, English selection with langdetect, emoji and special character removal, NLTK VADER polarity counts. No human-labelled performance benchmark reported. Section V.A.3 explicitly leaves context for future work. Latin-script Sinhala may be lost by English filtering. Test title and parent context on identical comments. Evaluate emoji retention separately. This paper provides motivation, not evidence of improvement.

## 09. Dias, Welikala and Dias (ICTer 2018), Identifying Racist Social Media Comments in Sinhala Language Using Text Analytics Models with Machine Learning
Sections III–V, Tables I–X. Public Sinhala Facebook comments manually labelled by intent. Table I contrasts similar terms with different intentions. No independent agreement statistic reported. Azure ML Studio, TF-IDF n-grams (size 2), two-class SVM, stated random 75/25 split. Original 184 (73/111), threshold 0.60, accuracy 0.708, F1 0.533. Expanded 238 (100/138), threshold 0.75, accuracy 0.576, F1 0.242. Tables V and IX as printed imply precision 4/11 and 4/29 with recall 1, the reverse of Tables VI and X. Table V totals 24 rather than expected 46. Threshold, tuning and evaluation samples differ. No isolated dataset-size effect. Romanized Sinhala proposed as future work, no Singlish performance reported.

## Candidate experiment after papers 07–09
Primary question: does adding video title and parent context reduce false channel-directed requests in Sinhala and Singlish replies without missing genuine requests? Compare comment only, comment plus title, and comment plus title plus parent on the same video-disjoint splits with identical model family and tuning budget. Keep folds fixed for learning curves, tune thresholds only on development, seal test data. Report request precision/recall, intent macro-F1 and counts, paired errors on replies and context-needed cases. Audit links answering requests, sarcasm and requests to third parties. Separate flags for review from primary labels. Evaluate recurring requests on larger episode pools as described above. No annotation or protocol changes made.

## 10. Valpadasu et al. (ICICCS 2023), Machine Learning based Spam Comments Detection on YouTube
DOI 10.1109/ICICCS56967.2023.10142608. Sections VI, VIII–XI. Approximately 2,000 manually labelled binary examples. Among seven classifiers Naive Bayes had the highest reported accuracy (92.78%), ahead of Decision Tree (90.38%) and Logistic (88.32%). A web form classifies one comment. Split details, label agreement and per-class errors are insufficient to infer protection of genuine requests. Candidate lightweight comparator if enough local spam is labelled. A link in a helpful reply should not automatically count as spam.

## 11. Bhuiyan et al. (ICSIPA 2017), Retrieving YouTube Video by Sentiment Analysis on User Comment
Sections III–V, Tables I–III. About one million comments across 1,000 videos, 100 per category. SentiStrength on cleaned text vs adjectives selected via Stanford POS. Ten volunteers inspected 100 videos to inform an average standard deviation threshold above 0.5. Combined reported retrieval accuracy 68.945% entertainment and 57.565% news/politics. Processed text alone scored 82.33% and 80.24% respectively. Combined column appears to average individual accuracies, making independent validation of the combined rule unclear. Dispersion does not directly measure editorial quality or unmet demand. Compare feature sets separately, validate request ranking with independent editorial judgements by domain.

## 12. Daryanto and Al Irsyadi (SIML 2026), Web-Based Detection of Online Gambling Promotional Comments on YouTube Using Logistic Regression and TF-IDF
DOI 10.1109/SIML69834.2026.11621791. Sections II–IV, Tables I–III, Figs. 2–5. Manual binary labels for 18,902 comments on videos published July–September 2025. Removed 8,914 duplicates and one empty entry. Promotional share shifted from 9,820/18,902 (52.0%) to 2,261/9,987 (22.6%). Normalized Unicode variants and obfuscation. Combined word 1–3 and char_wb 2–4 TF-IDF fitted on training only. Balanced L2 logistic regression, stratified 80/20 split, five-fold mean F1 0.9902. Test 442 TP, 1,544 TN, 2 FP, 10 FN, accuracy 99.40%, promotional F1 0.9866. Video/channel URL web interface. Narrow task and repetitive cues, no external validation or feature ablation. No demonstrated transfer to general spam, Singlish or eight intents.

## Proposed robustness experiment after papers 10–12
Keep original rows. Deduplicate API records by comment ID. Separately prevent repeated-text leakage across model partitions. For each request theme within an episode and fixed time window show raw comments, distinct known commenter accounts and missing-ID coverage. Count each known account once per theme for a second ranking. Do not collapse independent voices with matching text. Compare raw, spam-screened and account-capped rankings against blind human review on larger held-out episode pools. Stress-test synthetic copies from one account and coordinated repetition across accounts separately. Record top-five overlap, largest rank shift and genuine requests wrongly excluded. Account capping alone does not resolve multi-account manipulation. Report news and entertainment separately. No dataset, labels or implementation changed.

## 13. Sentiment Classification of Sinhala Content in Social Media – An Ensemble Approach

Jayasuriya, Munasinghe and Thelijjagoda (ICIIS 2021), pp. 140–145.

The authors studied binary sentiment on Sinhala sports YouTube comments from 2015–2020. They manually separated long comments into independent sentiments. The balanced set contained 2,210 units (1,105 per class). They describe a 1,660/550 split and a stacking evaluation with six outer folds and three inner folds for out-of-fold predictions. They removed non-Sinhala text and numbers. Across 13 algorithms and 82 settings per algorithm, they considered 1,066 candidates varying word and character n-grams, word boundaries and stop word handling. They sampled learners from accuracy tiers.

The best stack combined nine character models and one word model with logistic regression learning from their predictions. It achieved 83.8% accuracy and F1 of 0.83. The earlier character 3+4 gram Naive Bayes result they cite reached 82.35% accuracy, a difference of 1.45 percentage points. This comparison does not establish a benefit for mixed-script intent prediction.

For C2, retain English, Romanized Sinhala and meaningful numbers such as episode numbers. Compare character features with and without spaces against word features. Consider a small stack only if development errors differ across models. Train the second model on predictions made for videos excluded from each first model's training fold. Keep the final test videos separate.

## 14. Sinhala Text Extraction from YouTube Thumbnails using Convolutional Spiking Neural Networks

De Silva, Ahangama and Perera (FITI 2021). DOI 10.1109/FITI54902.2021.9833041.

The pipeline segments text regions, lines, words and glyphs, compares a three-layer convolutional spiking neural network with template matching, then applies Sinhala vowel modifier rules and dictionary correction. The authors built 24,700 images across 247 symbols including digits, but trained on 30 common character classes due to resource limits.

Table I reports 29/30 correct (96.67%, mean 3.97 seconds) versus 27/30 (90%, 46.45 seconds). The discussion separately reports 85% versus 65% on 20 images. Keep the two evaluations separate. Neither establishes full-thumbnail transcription accuracy in our setting. Overlapping, vertical and diagonal text remain problematic.

For C2, first compare comment alone with comment plus title and available parent comment. On an ambiguous subset, add manually transcribed thumbnail text to estimate its incremental value before building OCR. A visible name alone cannot establish who is being asked to act.

## 15. Sinhala-English Code-Mixed Corpus for Sentiment Analysis – Development and Baseline Evaluation

W.A.S.C. Perera and H.A. Caldera (ACDSA 2026). DOI 10.1109/ACDSA67686.2026.11467734.

From over 50,000 Latin-script YouTube comments across multiple domains including politics, reality shows, music and interviews, the authors manually retained examples containing both an English word and a Romanized Sinhala word. Their 13,414 comments of 2–15 words exclude pure Romanized Sinhala, pure English and Sinhala-script mixtures. They anonymized identifying information and retained emojis. They report worse results when removing repeated letters, without a quantified difference. They retained repeated letters while removing repeated words.

Three independent annotators labelled sentiment. The final distribution was 5,717 positive, 5,657 negative and 2,040 neutral. Krippendorff's alpha was 0.885 nominal and 0.890 ordinal. These describe agreement. C2's eight intent classes have no natural order. Measure nominal agreement on independently labelled overlap before discussion. Keep the 40 collaborative calibration examples separate from independent reliability evidence.

Table II, fixed 80/20 split, Macro-F1. Multinomial NB 0.7418, logistic regression 0.7366, SVM 0.7327, BERT 0.7303, DistilBERT 0.7289, XLM-R 0.7048, ALBERT 0.6960, KNN 0.6939, random forest 0.6924 and decision tree 0.6122. Multinomial NB neutral precision was 0.4910 and recall 0.6691. Methods used different imbalance treatments including SMOTE, focal loss and class weighting. Video separation and statistically significant superiority are not established. These scores cannot benchmark our eight-class intent task directly.

### Proposed C2 study after papers 13–15

- Retain the proposed 500-comment starting sample across four channels covering news and entertainment. Group by video before splitting. Record support by intent and manually verified language/script group. Latin script alone cannot identify Singlish. Expand weakly represented classes in development without altering the natural test distribution.
- Compare word, character and combined TF-IDF using Multinomial NB, Complement NB, logistic regression and linear SVM. Compare with E5 and XLM-R on identical video groups. Test repeated-letter normalization separately. Report Macro-F1, per-class precision and recall, and sample counts by script and domain. Fit transformations on training folds only.
- Keep intent, channel actionability and spam separate. Test whether adding title and parent context helps identify the requested action and target. Distinguish uploading an episode from sharing an existing link.
- Evaluate grouping separately with human-labelled pairs from held-out videos covering equivalent requests across scripts and different actions on the same topic. Measure pairwise precision, recall and F1. Have reviewers check the top five requests per programme against supporting comments. Repeat the ranking after duplicate and spam controls. These are proposed tests, not completed results.

## 16. Self-Reflective and Introspective Feature Model for Hate Content Detection in Sinhala YouTube Videos

Eranga De Saa and Lochandaka Ranathunga, University of Moratuwa, FITI 2020. DOI 10.1109/FITI52050.2020.9424875. The two supplied copies match in extracted text after removing the IEEE access footer. The extra ensemble paper matches entry 13.

Sections III–IV. Three people labelled by majority vote. The study sampled 1,000 Sinhala videos with at least 100 comments each (450 hate, 550 non-hate) and 2,000 comments (1,050 positive, 950 negative). Both stages report 80/20 training and validation. The paper alternates between sentiment and hate terminology for comment labels, so avoid treating negative feedback as hate.

- Comment stage. After cleaning, POS tagging and stemming, selected Sinhala negators mark the preceding word. Features include word vectors and positive/negative lexicon percentages. Tables II–III report 77% accuracy for count and TF-IDF vectors versus 74% for Word2Vec with logistic regression. Logistic regression and SVM each reached 77% accuracy and 0.76 F1. The lexicon approach reached 52% accuracy.
- Video stage. The model uses positive-to-negative comment and like-to-dislike ratios alongside title, description, tags and thumbnail text. Tables IV–V report 89% accuracy and 0.89 F1 for TF-IDF with logistic regression. The 73% count-vector comparison changes the representation. It does not isolate the value of adding metadata.
- Limits. No reported video-disjoint check across both stages, no demonstrated performance on low-comment videos, incomplete negation coverage and unresolved sarcasm. See section VI.

### Proposed C2 experiment on opposing requests

Keep the existing intent, actionability and spam fields. On a development subset, record requested action, target and whether the viewer wants it to happen or stop. Include Sinhala and Romanized negators and ambiguous cases. Compare a baseline with a negation-aware variant on identical video groups. Separately compare comment alone with title and parent context. Check the fraction of opposing pairs incorrectly merged and recall for equivalent requests across scripts. Use human-reviewed pairs from unseen videos. At programme level, check the top five requests against evidence comments before and after duplicate and spam filtering, including low-volume episodes. These are proposals only.

## 17. Proxona — Supporting Creators’ Sensemaking and Ideation with LLM-Powered Audience Personas

Choi et al., CHI 2025. DOI 10.1145/3706598.3714034. Sections 3–7, Figures 4 and 7, Appendix B.

Following interviews with 13 creators, the system selects the longest 200 comments plus the three longest from each uncovered video. GPT-4 infers dimensions and values describing audience traits. MiniLM embeds comments with those attributes, k-means groups them and GPT-4 generates interactive profiles with retrieval support for responses. In forced comparisons with semantic clustering, evaluators preferred the structured approach for audience similarity in 6.4 of 10 comparisons on average. This is a preference measure. Reviewers flagged 10 of 203 responses for inaccurate references to channel or video content under a narrow hallucination definition.

In a separate within-participant study, 11 Korean-language creators planned storylines using Proxona and a Docs-based workflow. Reported discovery of new audience preferences averaged 5.45 vs 4.18 (p < .05). Proxona reached the 30-minute limit versus 14.64 minutes on average for Docs. Perceived usefulness cannot establish time savings or improved engagement. Comments exclude silent viewers and length selection risks missing short requests.

C2 adaptation. Test whether structured action, target and direction improve grouping over text alone. Show actual evidence and counterexamples. Retain short comments and avoid inferring demographics. Evaluate reviewer decisions and time separately.

## 18. Analyzing User Comments on YouTube Coding Tutorial Videos

Poché et al., IEEE ICPC 2017. DOI 10.1109/ICPC.2017.26. Tables I, III and V, Figures 1–3.

From 41,773 comments on 12 tutorials the team randomly sampled 500 per video. Five annotators labelled each of 6,000 comments separately with majority voting. About 30% were content concerns spanning questions, errors, future requests and presentation suggestions. Miscellaneous included praise, insults and spam. The 30% is neither an explicit request rate nor a prevalence estimate for entertainment.

Ten-fold cross-validation. Table III gives SVM precision 0.79, recall 0.75 and F1 0.77 despite the abstract's accuracy wording. Stemming plus stop-word removal reduced SVM F1 to 0.70. Best NB F1 was 0.68. Separation by video is not established. In a separate summary evaluation, 12 programmers produced 30 ten-comment reference summaries across six videos. SumBasic ranked first on average by term-overlap recall, followed by Hybrid TF-IDF. Lexical overlap can miss paraphrases. References were drawn from concern lists, so end-to-end performance should also be tested.

C2 adaptation. Compare representative comment selection against a frequency baseline with redundancy control. Preserve wording that signals questions and negation. Keep praise separate from spam. Evaluate summaries using both manually identified requests and predicted requests to locate error propagation.

## 19. BERTopic — Neural topic modeling with a class-based TF-IDF procedure

Maarten Grootendorst, arXiv 2203.05794v1 (2022). Sections 3–7, Tables 1–3.

Document embeddings are reduced with UMAP and grouped with HDBSCAN, which can leave outliers. Class-based TF-IDF combines texts within each cluster and ranks distinctive terms. Class here means discovered cluster. Static tests on 20 Newsgroups, BBC News and Trump tweets compare 10–50 topics using NPMI coherence and topic diversity. BERTopic-MPNet had the highest tweet coherence in Table 1 (0.066), while CTM led diversity on all three datasets. Dynamic tests used tweets and UN speeches. Topic words discard order and one primary topic per document can obscure multiple requests. These benchmarks do not establish Sinhala request equivalence.

C2 adaptation. Use multilingual E5 as a candidate embedding model. Compare topic discovery on all comments with request grouping on eligible comments. Report unassigned rates and inspect short and rare requests. Pool development episodes for low-volume programmes and keep episode IDs for reporting. Do not force unrelated comments into a group.

### Proposed experiment after 17–19

- On the same eligible comments compare simple lexical grouping, E5 text-only grouping and E5 with predicted action, target and direction. Hold grouping settings constant for the last comparison. Keep a separate all-comment topic view for discussion.
- Use video-disjoint evaluation with human-reviewed equivalent, opposite and unrelated request pairs. Report pair F1, opposite-request merge rate, unassigned rate and coverage of human priorities in the top five. Repeat end to end including missed requests. Inspect per-script performance and stability after duplicate filtering.
- Give media staff matched unseen episodes and counterbalance raw comments, a generic AI summary and the dashboard. Ask them to identify the top three supported requests and cite evidence. Measure correct priorities, unsupported claims, time and confidence separately. Do not claim audience growth from this study. All experiments here are proposals.

## 20. SinMix2Mono — A Dataset for Code-mixed Romanized Sinhala Translation and Transliteration

Dias, Sumanathilaka, Sindhujan and Nimna (EAMT 2026). Sections 3–7, Tables 1–3 and 5, annotation appendices.

The authors collected 19,955 YouTube comments across five domains (including 5,405 news/law/politics and 1,153 entertainment) and incorporated filtered Swa-Bhasha data. Distinguish source comments from processed sentence pairs. The pipeline combined trigram/rule transliteration, Claude-assisted translation of English expressions and human post-editing. Errors included incorrect sense, translating a name and excessive formality. Only the primary author validated training data. Three native speakers independently judged the sampled gold pairs as correct, incorrect or invalid. Reported Gwet AC1 was 0.7465. The authors corrected, removed or replaced examples after review.

Table 1 lists 22,225 training pairs, 2,549 gold pairs (sampled at 4–20 words) and a separate 510-pair challenge generated with Gemini and human review across 34 ambiguous forms with English and Sinhala readings (AC1 0.7068). Table 5 gives fine-tuned SwaBhasha-mBART 49.70 BLEU, 78.47 chrF column and 81.19 BERTScore on the paper's scale. Table 2 reports BLEU 77.64 on Sinhala transliteration and 49.29 on mixed ambiguity for this model. These are conversion metrics. The corpus supplies no audience intent ground truth.

C2 relevance. Preserve short requests, names, episode numbers, emojis and negation. Keep raw text alongside any automatic conversion. Check whether translation changes the action or target and verify data overlap before using external training material.

## 21. Evaluating Transliteration Ambiguity in Adhoc Romanized Sinhala — A Dataset for Transliteration Disambiguation

Sandun Sameera Perera and Deshan Sumanathilaka (RANLP 2025), pp. 934–942. DOI 10.26615/978-954-452-098-4-107. Tables 1–5 and sections 3–5.

The authors filtered dictionary entries for two distinct frequent Sinhala readings. Each of 22 forms has 10 examples per reading and 10 with both, yielding 440 single-sense and 220 dual-sense pairs. Source Sinhala examples, Claude-generated dual-sense sentences, rule-based Romanization and manual correction make this a controlled challenge. Table 3 reports fine-tuned BERT F1 of 0.9626 and 0.9389 respectively, versus 0.3430 and 0.3333 for a rule converter. Section 4.2 excludes outputs outside the two predefined readings from F1. Coverage is limited and these scores cannot establish performance on natural YouTube requests. Report conversion failures explicitly in C2.

## 22. Symmetrizing the Kullback-Leibler distance

Don H. Johnson and Sinan Sinanović, Rice University. Sections I–III, equation 3 and Table I.

The paper relates directional KL to asymmetric testing and studies symmetric alternatives for comparing distributions. For positive finite directional KL values a and b, the resistor-average is ab/(a+b), half their harmonic mean. It bounds the Chernoff distance from above. Examples include Gaussian, Laplacian and Poisson distributions. The paper's averaged J-divergence is distinct from Jensen–Shannon divergence. It offers no validation of topic mismatch as unmet audience demand. Keep this as background for a possible distribution comparison with matched categories, time windows and meaningful denominators. A ranked list of requests does not require divergence.

### Proposed controlled experiment after 20–22

Freeze human labels on the original text before reviewing machine conversions. Use the same video-disjoint splits, classifier family and tuning budget for original text, selective transliteration preserving English and names, full Sinhala conversion, and optional original plus converted features. Fit transformations on training folds only. Use a development subset to check feasibility first. Report intent Macro-F1, actionable-request precision/recall, conversion failure count and changed action/target/negation. Include all failed cases via original-text fallback. Separate natural evaluation from ambiguous and short examples used for stress testing. Check the top requests against human rankings on unseen episodes. No annotation or model changes made in this review.

## 23. MMTEB — Massive Multilingual Text Embedding Benchmark

Enevoldsen et al., ICLR 2025. Sections 2–4, Table 2, limitations and appendices (PDF pp. 47 and 53).

The full collection has over 500 tasks across ten categories and more than 250 languages. The authors reduce evaluation cost through embedding caching, downsampling and removal of predictable tasks using rank correlations, followed by review. Table 2 reports a selected 132-dataset multilingual benchmark and uses Borda ranks separately from mean scores. Across the tested models multilingual-e5-large-instruct (560M parameters) ranked first with mean 63.2 and clustering 51.5. E5-large scored 58.6 and 42.9, E5-base 57.0 and 42.7, E5-small 55.5 and 41.7 respectively. These are benchmark aggregates, not intent accuracies. The language inventory lists seven entries for Sinhala, including a news classification dataset in the task catalogue. Task coverage varies across languages. No direct evidence here establishes performance on mixed-script Sri Lankan audience requests.

C2 proposal. Keep multilingual-e5-small as a low-cost baseline. Compare large-instruct using the appropriate input format, recording inference time, memory and downstream task scores. If attributing a gain to instruction tuning, include E5-large as the size-matched control. Cache text embeddings by model revision and input settings. Keep video splits fixed.

## 24. Cutting Through the Comment Chaos — A Supervised Machine Learning Approach to Identifying Relevant YouTube Comments

A. Marthe Möller, Susan A. M. Vermeer and Susanne E. Baumgartner. Social Science Computer Review 42(1), 162–185 (2024, copyright 2023). DOI 10.1177/08944393231173895. Tables 1–5 and discussion.

The authors collected 182,367 comments associated with 305 music videos. Four codebook sessions, seven training sessions and two practice rounds preceded annotation. Of 21,152 annotated comments, 2,256 were coded by all three assistants. Majority voting resolved disagreements. Of 16,625 English comments, 13,819 were relevant. Multiple labels were allowed among positive and negative evaluations, providing or requesting information, personal experience and community. Other was exclusive. Requesting information had raw agreement 0.99 and Krippendorff alpha 0.71. Other had 0.92 and 0.36 respectively.

The authors included raw comments, metadata, IDs and song lyrics. Separate binary models used counts or TF-IDF with NB, logistic regression, KNN, decision trees and SVM. They used a random 80/20 split and five-fold checks of selected models. Table 3 and note 2 show some models with 0.99 accuracy predicted no information requests. The authors selected a count-based tree for this rare category. Human labels included 126/13,819 information requests (0.91%). On a different, automatically filtered sample the pipeline predicted 53/105,785 (0.05%). Different denominators preclude deriving recall from this comparison. Information requests differ from requests for new content. Comment IDs surfaced as predictors, indicating possible spurious associations.

C2 proposal. Preserve the eight primary labels and independent actionability/spam fields. Flag multiple intents during a pilot audit. Evaluate a separate channel-actionability classifier alongside the eight-class classifier without discarding comments upstream. Exclude IDs from features and group by video. Report true, predicted and missed counts, per-class precision, recall and F1, Macro-F1 and the always-negative baseline. Estimate count errors on the same fully reviewed episodes. Keep enriched training examples and natural evaluation distinct. Use independent overlap and report pre-adjudication agreement by field.

## 25. MTEB — Massive Text Embedding Benchmark

Muennighoff, Tazi, Magne and Reimers. Supplied MTER.pdf is MTEB, arXiv 2210.07316v3 (2023). Sections 3–4, Figure 4 and appendix.

The original benchmark spans 58 datasets, 112 languages and eight task types, with ten multilingual datasets. Nearly 5,000 experiments on over 30 models showed substantial rank changes by task. Frozen embeddings with logistic regression test classification. Mini-batch k-means with known class count and V-measure tests clustering. Semantic similarity uses Spearman correlation with human judgements. Figure 4 illustrates trade-offs between speed, embedding size and quality. Known cluster counts are unlikely for new requests.

### Proposed evaluation after 23–25

Compare the same encoders separately for intent prediction and grouping equivalent requests. First hold the classifier and video split constant, then hold grouping settings constant with thresholds tuned on development videos only. Evaluate grouping on human-confirmed requests first and on automatic outputs second. Use pairwise F1, opposing-request merge rate, unassigned fraction and human top-five coverage. Measure latency per 1,000 comments on the same hardware. For dashboard counts report absolute count error by episode and inspect false positives and false negatives separately, as they can cancel. This is a proposed design. No labels, models or dashboard results changed.

## 26. Multilingual E5 Text Embeddings — A Technical Report

Wang et al., Microsoft, arXiv 2402.05672v1 (2024). Sections 2–3, Tables 1–4 and 6, training appendix.

Small starts from multilingual MiniLM, base from XLM-R Base and large from XLM-R Large. Contrastive training uses roughly one billion multilingual pairs and in-batch negatives. The standard models then use roughly 1.6 million labelled examples with hard negatives and cross-encoder distillation. Large-instruct uses a different mixture with an additional 500,000 synthetic examples. Changes between large and large-instruct cannot be attributed solely to prompts.

MIRACL development averages across 16 languages (Table 6 excludes Sinhala) give nDCG@10 of 60.8, 62.3, 66.5 and 65.7 for small, base, large and large-instruct respectively. Corresponding Recall@100 is 92.4, 93.1, 94.3 and 94.6. Different winners by metric support task-specific comparisons. Bitext mining does not establish request equivalence.

C2 proposal. Keep small as the cost baseline. Compare frozen XLM-R Base with E5-base for matched-backbone sentence retrieval, fixing pooling protocol per model and documenting input format. Evaluate same-action cross-script pairs against hard negatives with the same target but opposite direction or a different action. Include genuinely unrelated comments and test on unseen videos.

## 27. On a Generalization of the Jensen–Shannon Divergence and the Jensen–Shannon Centroid

Frank Nielsen, Entropy 22(2), 221 (2020). DOI 10.3390/e22020221. Equations 2–4, Algorithm 1 and Figures 2–4.

Standard equal-weight JS averages the KL divergences of two normalized distributions to their midpoint. It is symmetric, finite even with differing support and bounded by log 2 (one bit with base-2 logs). Its square root is a metric. The paper develops vector-skew generalizations and a concave-convex procedure for categorical centroids, illustrated with greyscale histograms. These results establish mathematical properties without validating a media demand score.

C2 proposal. Only consider a secondary episode-to-episode comparison with a shared request taxonomy and consistent observation windows. Show counts and signed category changes. A zero-total window has no request distribution. Verify log base and divergence versus square root before interpreting a UI value. A score of 0.155 does not mean 15.5% unmet demand.

## 28. TubeSpam — Comment Spam Filtering on YouTube

Alberto, Lochter and Almeida (2015). Sections III–VI, Tables I and IV.

Five popular videos yielded 1,956 manually labelled comments (1,005 spam, 951 legitimate). Collaborative tagging used a tool called Labeling. Text-only term counts excluded metadata. Stratified temporal holdout used earlier 70% for training and later 30% for testing with ten-fold tuning inside training. Metrics included spam caught, legitimate comments blocked, F-measure and MCC. On Psy, RBF SVM caught 94.34% of spam with 1.89% legitimate blocked. Linear SVM caught 90.57% with zero legitimate blocked in that test. TubeSpam used Bernoulli NB for low computational cost and incremental learning from corrections. Five videos with near-balanced labels cannot establish performance at local prevalence or detect coordinated behaviour.

C2 proposal. Separate spam content from evidence of repeated activity. Treat unrelated promotion and malicious solicitation as spam candidates. A relevant link answering a request can be legitimate. Route uncertain links to review and keep original labels intact. Evaluate spam recall, legitimate false-positive rate, MCC and genuine actionable requests lost. Compare raw, filtered and per-author-per-request episode counts without treating repeated wording across people as proof of manipulation. Stress-test rank stability with controlled duplicates on a separate copy.

## 29. Unsupervised Cross-lingual Representation Learning at Scale

Conneau et al., arXiv 1911.02116v2 (2020). Sections 3–5, XNLI results and Appendices A–B.

XLM-R learns by predicting masked tokens on over two terabytes of filtered CommonCrawl spanning 100 languages. Appendix A lists Sinhala at 243 million tokens and 3.6 GiB. Appendix B reports 12 layers and 270M parameters for Base, 24 layers and 550M for Large. The authors study transfer versus competition for shared capacity. English-trained XNLI cross-lingual mean accuracy is 66.3 for mBERT, 76.2 for XLM-R Base and 80.9 for XLM-R Large. Sinhala is absent from that XNLI evaluation. Pretraining coverage cannot establish Singlish intent quality.

C2 proposal. Distinguish self-supervised pretraining from supervised eight-class fine-tuning. Keep actionability and spam separate. Compare models on identical held-out videos with per-script support and per-class errors. Assess request ranking separately from classification. These notes record proposals only.

## 30. Subasa — Adapting Language Models for Low-resourced Offensive Language Detection in Sinhala

Haturusinghe et al. Sections 3–4, Figure 1, Tables 3 and 7. The SOLD corpus has 10,000 Sinhala-script tweets, split 6,750/750/2,500 into training, validation and test. Three annotators provided sentence decisions and token-level evidence by majority. Romanized and mixed scripts were excluded.

Masked Rationale Prediction (MRP) masks part of the human token-level rationale labels and learns to reconstruct them before binary fine-tuning. Table 3 reports Macro-F1 0.82 for direct XLM-R Base fine-tuning and 0.84 for Subasa-XLM-R. The paper also evaluates QLoRA adaptation of larger models. Its discussion reports 0.83 for intermediate MLM at 50% masking, whereas Appendix Table 7 reports 0.84 for both MLM settings and the best MRP. Avoid claiming MRP beats MLM. The binary task and dataset differ from C2.

C2 proposal. On a small development subset, highlight exact supporting text for action, target and negation. Record implicit or unresolved targets separately. Check reviewer agreement and added time before extending the guide. A supervised rationale experiment requires token annotations. Compare against direct fine-tuning and an intermediate language-model baseline if enough data exist.

## 31. Identifying Customer Needs from User-Generated Content

Artem Timoshenko and John R. Hauser, supplied June 2018 manuscript. Sections 4–7, Figure 7 and Appendix Figures A3–A4.

From 115,099 Amazon oral-care reviews, analysts fully coded 8,000 sentences, then searched 4,000 more specifically for 12 missed interview needs. The first pass recovered 74 of 86 interview needs and eight additional needs. The targeted pass recovered nine more, yielding 83 of 86 interview needs overall. Human analysts identified these needs. The first 8,000 had 52% informative sentences, 9.2% expressing multiple needs. Frequent needs dominated.

For efficiency tests, repeated splits of 6,700 preprocessed sentences used 3,700 for training and 3,000 held out. A CNN screened informative sentences. Ward clustering of averaged word embeddings allowed sampling one sentence per cluster to reduce redundancy. Figure 7 estimates 62.4 needs on average after reviewing about 700 selected sentences versus 824.3 randomly selected sentences (about 15% fewer). This measures discovery under a review budget. Product results cannot establish local audience demand or time savings.

C2 proposal. Maintain separate frequency and discovery views. Rank using all eligible evidence, preserving per-episode comment and distinct commenter counts. Select diverse examples only for display. Never estimate prevalence from one example per cluster.

## 32. A Topic Modeling Comparison Between LDA, NMF, Top2Vec, and BERTopic to Demystify Twitter Posts

Roman Egger and Joanne Yu, Frontiers in Sociology (2022), DOI 10.3389/fsoc.2022.886498. Methods, Tables 1–5 and limitations.

50,000 English COVID travel tweets yielded 31,800 unique tweets after cleaning. The authors examined 14 LDA and 10 NMF topics, embedding-based topic reduction, keywords and original posts. They favoured NMF and BERTopic in this qualitative setting. Different topic counts, outliers and interpretive judgement limit universal rankings. A coherent theme may still mix incompatible actions.

C2 proposal. Compare TF-IDF plus NMF against multilingual E5 plus BERTopic on the same eligible text. For NMF declare the assignment and low-confidence rules. Report unassigned counts for both methods, inspect short, rare and multi-intent examples and assess human request coverage and opposite-action merges. Keep preprocessing and parameter selection inside development data.

## 33. Towards Understanding Community Interests With Topic Modeling

Wang, Orton, Wagenseller and Xu, IEEE Access (2018), DOI 10.1109/ACCESS.2018.2815904. Section III, equation 1, Figures 4–7.

The authors used CAA and Infomap on a Twitter follower graph, retaining 1,883 and 8,526 communities respectively. A Wikipedia-trained LDA model mapped aggregated user tweets into topic distributions. Mean within-community divergence was generally smaller than between-community divergence, with exceptions. They used natural-log JSD bounded by ln(2) and distinguished its square root. Network association does not establish why people joined, audience demand, or shared commenter identity.

C2 proposal. Optionally compare episode request mixes with the same categories and equal observation windows, reporting signed changes and counts. C3 may measure audience overlap separately. Similar distributions can arise from completely different people.

### Proposed cross-paper evaluation after 30–33

On fully reviewed held-out episodes, define distinct actionable requests by action, target and direction with independent adjudication. Give reviewers equal budgets of 10 and 20 comments per eligible episode. Compare random selection, random selection after screening, and screening plus diversity. Counterbalance episodes across reviewers and repeat random draws. Measure distinct verified needs recovered, fraction of reference needs covered, unsupported claims, time, and recall of rare needs. Include requests missed by screening in the reference denominator. Report episodes with zero reference requests separately. Use full eligible counts to rank popular requests independently. All work above is proposed, with no changes to labels, models or dashboard.

## 34. On the Language Neutrality of Pre-trained Multilingual Representations

Libovický, Rosa and Fraser, arXiv 2004.05160v4 (2020). Sections 3–6 and Table 3.

Five probes examine language identity, language similarity, parallel sentence retrieval, word alignment and translation quality estimation. Language-specific centering subtracts the language mean vector. A supervised projection uses paired sentences. In WMT14 retrieval with 3,000 sentences in six languages and 30 directed pairs, mean-pooled XLM-R averaged 0.883 accuracy without modification, 0.923 centered and 0.996 projected. Sinhala was absent. Translation retrieval differs from determining whether requests ask for the same action. Centering assumes the language is known, problematic within mixed comments.

C2 proposal. Test matched cross-script requests against same-script comments with different actions. Compare unchanged embeddings first. If there is evidence of script bias, estimate script means using training data only and check whether centering helps without merging opposing actions. Script grouping is a proposed adaptation, not a finding from this paper.

## 35. Quantifying time-dependent Media Agenda and Public Opinion by topic modeling

Pinto, Albanese, Dorso and Balenzuela, arXiv 1807.05184v3 (2019). Sections 2, 3.4, Figure 4 and Appendix C, equation 6.

The authors analysed 11,815 political articles from four Argentine outlets (31 July–5 November 2017). TF-IDF and NMF yielded ten interpretable topics. Topic keywords defined the Google Trends searches and Twitter queries (24,360 sampled tweets). The authors compared normalized time profiles with Shannon entropy for diversity and Jensen–Shannon distance (square root of divergence) for discrepancy. Tukey fences flagged unusual dates. Public attention to a missing person sometimes concentrated much more strongly than media coverage. A shared topic space enables comparison but misses interests outside the media-derived vocabulary. Attention is an indirect proxy and does not establish a request or failure to fulfil one.

C2 proposal. Discover requests independently of the catalogue and allow new or unmatched items. For optional distribution comparisons align categories and time windows, document distance versus divergence, and show directional counts. A broad shared topic such as voting cannot by itself establish fulfilment.

Duplicate check. All 11 pages of poche.pdf matched entry 18 in extracted text after excluding IEEE access footers. Counted once.

## 36. Quantifying and Visualizing the Demand and Supply Gap from E-commerce Search Data using Topic Models

Goswami, Mohapatra and Zhai (2019), DOI 10.1145/3308560.3316605. Sections 3–4, Figures 3–4.

Six months of Walmart search queries and available products were represented with a common category vocabulary. The authors grouped short queries through common clicked items, used 100-topic LDA and compared demand and supply word distributions. Differential word clouds highlighted possible mismatches. Simulated removals associated larger differences with fewer clicks. This does not demonstrate causal effects on real YouTube engagement. Section 3.2 describes symmetric KL but prints the same directional KL twice. Do not reproduce that formula as symmetric or attribute Jensen–Shannon divergence to this study.

C2 proposal. Match explicit requests to verified episode and content format using a defined catalogue and observation period. Separate existing availability, later publication, no verified match and unresolved cases. A comment is weaker evidence than a search for a specific item. Human-check both links and candidate misses before reporting coverage.

## 37. Script Sensitivity — Benchmarking Language Models on Unicode, Romanized and Mixed-Script Sinhala

Rajapakse and Weerasinghe, arXiv 2601.14958v3 (2026). Sections III–VI, Table II and Figure 3.

The authors selected 500 parallel Sinhala-script and Romanized sentence pairs plus 500 distinct naturally mixed-script sentences using multilingual MiniLM, K-means and centroid representatives. They evaluated 24 decoder-only models (350M–14B) by token perplexity. Model rank correlation between Sinhala script and Romanized text was 0.519 (p = 0.009). Tokenization affects perplexity. Mixed examples differ in length and content from the paired set. The metric does not measure intent classification or directly test E5 or XLM-R.

### Proposed experiment after 34–37

Create a separate paired diagnostic drawn from held-out videos. Have bilingual reviewers check meaning, action, target and negation across script variants. Keep all versions together and exclude duplicates from frequency counts. Compare intent macro-F1 by script, the fraction of paired predictions that disagree, the fraction where both are correct, and request retrieval Recall@5 with same-topic hard negatives. Evaluate natural mixed-script examples separately. Report support and uncertainty by video. Begin with unmodified models and investigate normalization only on development data. No annotation or model changes in this review.
