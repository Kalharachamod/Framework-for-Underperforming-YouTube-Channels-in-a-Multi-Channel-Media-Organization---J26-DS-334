# Literature notes (full-text reading)

Each entry is from reading the whole paper, not the abstract. Figures are copied from the paper's tables; anything I
computed myself is marked "(computed)". Add new papers at the bottom, one section each.

Template per paper: problem, data, method, results, limits, what we can use, how to cite carefully.

---

## 1. Demotte et al. (2020), Sentiment Analysis of Sinhala News Comments using Sentence-State LSTM Networks

MERCon 2020 (IEEE). University of Moratuwa. 5 pages.

- **Problem.** Binary sentiment classification of Sinhala news comments; Sinhala is low-resource and morphologically rich.
- **Data.** Liyanage's dataset from Lankadeepa (online newspaper): 4.5M comments, 8.9M tokens; 5,010 binary-annotated comments (positive/negative). Original multi-label annotation had Cohen's kappa 0.52; binary annotation 0.92. The dataset reference is "unpublished" [5].
- **Method.** S-LSTM (Zhang et al. 2018) with fastText or Word2Vec 300-d embeddings, additive attention; punctuation removed except "?" (question mark kept because it appears with negative sentiment). 4:1 holdout for preprocessing study; 10-fold CV for comparison.
- **Results.** 10-fold CV accuracy / F1: NB 77.69 / 75.29, DT 76.54 / 76.64, SVM 85.03 / 85.44, LR 86.78 / 85.91, LSTM 86.46 / 86.17, S-LSTM 87.86 / 87.91. fastText better than Word2Vec; removing punctuation helps (holdout accuracy 87.39 vs 84.50). S-LSTM advantage grows with sentence length.
- **Limits.** Binary only (no neutral/mixed, no targets). Sinhala script news comments, not YouTube, no Singlish or code-mixing. Gaps between S-LSTM and LR/LSTM are about 1-1.4 points with no significance test. Data not public.
- **Use for us.**
  - Evidence that agreement drops with finer labels (kappa 0.52 multi-label vs 0.92 binary): supports our simplification of the 8-intent scheme.
  - Baseline reference for Sinhala sentiment; fastText helps with Sinhala morphology; keep question marks.
  - Shows a published low-resource Sinhala paper at 5,010 labelled comments and binary labels: sets a size expectation.
- **Cite carefully.** Say "on a Sinhala news-comment dataset", not "Sinhala sentiment" in general.

## 2. Abdullah et al. (2018), A Comparative Analysis of Common YouTube Comment Spam Filtering Techniques

IEEE (Firat University, Turkey). 4 pages.

- **Problem.** Compare spam filters for YouTube comments.
- **Data.** Said to be 100 channels and 10,000 comments from the YouTube Data API, labelled spam/ham with the TubeSpam labelling tool (automatic labelling). No preprocessing; bag of words; first 5% used for training, the rest for testing.
- **Methods.** WEKA and Python: ANN, DT, ELM, genetic algorithm, ICA, k-NN, LR, NB, SVM.
- **Results (Table II).** Accuracy: Adaptive GA 99.11, ICA-AMUSE 98.34, ELM-AE 97.00, ANN-BP 96.54, SVM 95.88, k-NN 94.23, LR 92.76, NB 89.02, DT 87.35.
- **Limits.** The FN/FP columns (0.0003, 0.0000, ...) are not on the same scale as accuracy and do not reconcile with it (a 0.0000 FP and 0.0003 FN would mean accuracy near 100%, whichever unit is used). Only 5% training data. Labels produced by a tool, so results partly measure agreement with that tool. English only. No per-class precision/recall, no class balance, no significance testing. Dataset origin vs the claim "100 channels, 10,000 comments" is not detailed.
- **Use for us.** General background that spam filtering is feasible on YouTube comments and is a standard preprocessing step; supports the panel's request to address resilience to artificial manipulation (spam, repeated comments).
- **Cite carefully.** Do not quote the 99.11% as evidence of performance; cite it for the problem definition and the method list. English-language data.

## 3. Wijaya et al. (2020), A Simplified Method to Identify the Sarcastic Elements of Bahasa Indonesia in YouTube Comments

ICoICT 2020 (IEEE). Universitas Pelita Harapan, Indonesia. 6 pages.

- **Problem.** Detect sarcasm in comments on a political channel (Najwa Shihab) in the 7 months before the 2019 Indonesian election.
- **Data.** 119,255 comments collected; 7,198 human-labelled: 2,279 sarcastic, 4,919 non-sarcastic (31.7% sarcasm, computed). No inter-annotator agreement reported; number of annotators not stated.
- **Method.** Naive Bayes on n-grams (1 to 10), with and without stop-word removal and slang normalisation; 80/20 split. LDA (10 topics) for topic discovery.
- **Results.** Best configuration, 3-gram with stop words and normalisation: accuracy 0.802, precision 0.938, recall 0.401 (confusion matrix TP 183, FN 273, FP 12, TN 971; test set 1,439, computed to match). The abstract's "precision 1.0, recall 0.651" combines figures from different configurations (precision 1.0 occurs at 5-gram and above; recall 0.651 occurs at 1-gram), so it does not describe one model.
- **Limits.** Majority-class accuracy is about 68.3% (4,919/7,198, computed), so 0.80 is a modest gain. Recall is low: most sarcastic comments are missed. No agreement figure. The "regression testing" step is unclear. A very small model class (Naive Bayes).
- **Use for us.**
  - Sarcasm and irony make stance hard in political and news comments; supports an UNCLEAR/sarcasm handling rule.
  - A caution about reporting accuracy for imbalanced classes: use macro-F1 and per-class recall.
  - LDA topic discovery on comments is a precedent for topic-based analysis of YouTube comments, with the same weakness we found (topics do not separate stance).
- **Cite carefully.** Quote the confusion-matrix-consistent numbers (0.802 / 0.938 / 0.401), not the abstract's.

---

## 4. Qosim et al. (2021), Opinion on Cabinet Reshuffle on YouTube Comments Using 1D CNN

EIConCIT 2021 (IEEE), Indonesia. 6 pages.

- **Problem.** Three-class sentiment (positive/negative/neutral) of comments on one video: the Indonesian President announcing six new ministers (Dec 2020).
- **Data.** 515 comments from one video, manually labelled: positive 479 (93.0%), negative 25, neutral 11. Split 75/25 (test set 129 = 124 + 4 + 1, computed from Table VI).
- **Method.** Case folding, tokenising, stop-word removal, stemming; Keras tokenizer and embedding; 1D CNN (Conv1D, max pooling, dropout, dense layers); epochs 10/30/150/300; compared with Naive Bayes.
- **Results.** Validation accuracy 0.96 at 10, 30 and 150 epochs, 0.94 at 300. Table VI: positive F1 0.97 (support 124); negative precision 1.0, recall 0.25, F1 0.40 (support 4); neutral 0 on all (support 1). Naive Bayes 93%, CNN 96%.
- **Limits.**
  - Always predicting "positive" gives 124/129 = 96.1% (computed), the same as the reported CNN accuracy, so the CNN shows no demonstrated gain. Macro-F1 from the table is about 0.46 (computed).
  - Table V reports training accuracy "100" with loss 1.69 (inconsistent units); the paper itself notes overfitting.
  - Table VII's negative and neutral rows appear swapped relative to Table VI (negative row sums to 1, neutral row sums to 4, but supports are 4 and 1).
  - One video, one annotator-count not stated, no agreement, Naive Bayes setup not described.
- **Use for us.** A clean example of why accuracy misleads on imbalanced data: cite it for the majority-baseline argument and for using macro-F1. Also a precedent for government/news-style YouTube comments.
- **Cite carefully.** Do not cite 96% as performance.

## 5. Dhanalakshmi et al. (2024), Automated Sentiment Analysis for Instant Feedback on YouTube Videos through Comments

CISCON 2024 (IEEE), India. 5 pages.

- **Problem.** Give creators a quick sentiment summary of comments.
- **Data.** Five videos from different categories (songs, motivational talk, education, gaming, movie) via the YouTube Data API, top-level comments only (replies ignored); demos on about 100 comments each (product review 100, education 100, music 100, news 100).
- **Method.** VADER lexicon (English), compound score with a 0.05 threshold into positive/neutral/negative; pie/bar charts.
- **Results.** Only sentiment counts (for example product review 49/42/9; education 51/35/14; music 64/31/5; news 42/33/25). No accuracy, precision, recall, human labels or baseline.
- **Limits.** No ground truth or evaluation at all; the conclusion that lexicon methods are "more advantageous" than machine learning is not tested. VADER is English-only. Related-work list is a list of weaknesses of other papers without comparison.
- **Use for us.** Shows the creator need ("instant feedback") and the common tool choice (VADER); a contrast to our human-labelled evaluation. Also lists emoji handling as an open issue.
- **Cite carefully.** Motivation only; no performance claim can be taken from it.

## 6. Rathod et al. (2024), Comment Compass

IC2SDT 2024 (IEEE), India. 5 pages.

- **Problem.** Give creators "actionable insights" from comments.
- **Data and method.** One video ("I spent a real day with Harvard students"); Python scraper; NLTK VADER sentiment, pie chart; OpenAI API prompts to generate requested topics, constructive criticism and repeated questions.
- **Results.** Qualitative only: sentiment "mostly positive" and a few AI-generated example topics and questions. No counts, no metrics, no human check; the claim that AI suggestions "align with frequent requests" is stated, not shown. The description of VADER's compound score is internally inconsistent.
- **Limits.** One video, English, no evaluation of the AI-generated insights, no accuracy; acknowledged risk of AI inaccuracy "necessitating manual verification".
- **Use for us.** The closest published idea to our goal (comments to creator insights), which makes it the right paper to position against: it states that actionable insight extraction is under-explored, and it provides no validation. Our contribution would be validated, human-labelled extraction for code-mixed Sinhala/Singlish/English.
- **Cite carefully.** Treat it as a motivating system description, not as evidence that LLM-generated insights are reliable. It cites Poché et al. (2017), which is worth reading directly.

## 7. Rahyadi et al. (2023), Corpse Whisper: Indonesian Movie and YouTube Comments Interaction

ICBIR 2023 (IEEE), Thailand. 5 pages. Qualitative marketing-communication case study.

- **Problem.** How sarcastic comments on a viral Indonesian horror film (Corpse Whisper) relate to views and channel growth.
- **Data.** One video; comments May to September 2022 collected through a third-party website; counts are inconsistent: text says 277 comments were found, Table I gives 4,122 positive + 134 negative = 4,256, and Table IV reports 386 sarcastic comments (more than 277). Manual categorisation into positive, negative, irrelevant and sarcastic; no method or agreement reported.
- **Argument.** Sarcastic comments, boosted by influencers' sarcastic remarks, increased curiosity and views; channel growth after June 2022 (Social Blade).
- **Limits.** Causal claim made from timing only; no statistics; no classification method; inconsistent counts.
- **Use for us.** Qualitative evidence that ironic or sarcastic praise is common in entertainment comments, which defeats naive sentiment (positive words, negative meaning); supports an UNCLEAR/sarcasm rule and human labelling. Also suggests criticism and sarcasm can drive engagement, so "negative" does not always mean "bad for the channel".
- **Cite carefully.** As a case-study illustration of sarcasm in Indonesian entertainment comments, not as evidence of an effect on views.

---

## Cross-paper observations (papers 1 to 7)

- Many of these papers report accuracy only, on small or imbalanced samples, without per-class results or agreement (papers 2, 4, 5, 6, 7). Papers 1 and 3 give richer tables.
- None handles Sinhala-English code-mixing, per-target sentiment, or request/demand labels together.
- Paper 1 gives direct support for simplifying labels (kappa 0.52 to 0.92). Papers 3, 4 and 7 support careful handling of sarcasm and class imbalance.
- Comment Compass (6) is closest in aim (actionable insight for creators) but has no validation: our human-labelled evaluation is the differentiator.

---

## 8. Pradhan (2021), Extracting Sentiments from YouTube Comments

ICIIP 2021 (IEEE), India. 4 pages.

- **Problem.** Sentiment (positive/negative/neutral) of the comments on a YouTube video.
- **Data and method.** One video's comments via the YouTube Data API; emojis removed (Demoji), non-English comments discarded with a language detector (langdetect), special characters removed; NLTK VADER lexicon.
- **Results.** A count and percentage of positive, negative and neutral comments (a chart); the conclusion is that positives outnumber negatives. No numbers in the text, no ground truth, no accuracy, no baseline.
- **Limits.** Single video; English only (comments in other languages are deliberately dropped); no evaluation; the "research questions" at the end are answered by assertion ("Yes, our approach can work for streaming data"); context is not considered (the author says so). Large parts of the paper describe YouTube history and formats.
- **Use for us.** A clear example of the common pipeline that excludes non-English text, which is the gap for Sinhala/Singlish/English comments. Not usable as performance evidence.

## 9. Dias, Welikala and Dias (2018), Identifying Racist Social Media Comments in Sinhala Using Text Analytics Models with Machine Learning

ICTer 2018 (IEEE), Sri Lanka. 6 pages. Closest to us in language and in annotation.

- **Problem.** Classify Sinhala Facebook comments as racist or non-racist by intent, motivated by the March 2018 social media ban in Sri Lanka and Facebook's lack of Sinhala moderators.
- **Data.** 184 comments (73 racist, 111 non-racist), later expanded to 238 (100 racist, 138 non-racist). Labelled "based on intent"; no annotator count or agreement reported. 75/25 split.
- **Method.** Azure ML Studio, two-class SVM, TF-IDF bigrams, stop-word and number removal; hyperparameters tuned by random sweep; the decision threshold was set to 0.6, then 0.75, after seeing the confusion matrix.
- **Results.** Smaller corpus: accuracy 0.708, precision 1.000, recall 0.364, F1 0.533. Expanded corpus: accuracy 0.576, precision 1.000, recall 0.138, F1 0.242. The authors reverted to the smaller corpus because it scored higher.
- **Checks I did.** The confusion matrices fit the table values only if read as rows = true class: the smaller test set totals 24 comments (4 true positives of 11 racist; 17 correct of 24), although 25% of 184 would be 46; the larger totals 59 (34 correct). Majority-class accuracy is about 54.2% and 50.8% (computed), so 70.8% and 57.6% are modest gains, and 4 true positives is a very small basis.
- **Limits.** Tiny test sets; threshold chosen on the test results (leakage); choosing the smaller corpus because it scored better; no agreement; Sinhala script only (they note Singlish as future work).
- **Use for us.**
  - Motivation: Sinhala NLP resources are scarce and moderation need is real.
  - The literature survey quotes Ross et al. (2017): hate speech is "a fuzzy construct that requires significantly better definitions and guidelines in order to be annotated reliably", which supports our focus on a written guide and agreement.
  - Labelling by intent rather than keywords (their Table I).
  - A cautionary example for our own evaluation: separate test data, no tuning on it.
- **Cite carefully.** For motivation and annotation difficulty, not for performance.

## 10. Valpadasu et al. (2023), Machine Learning based Spam Comments Detection on YouTube

ICICCS 2023 (IEEE), India. 6 pages.

- **Problem.** Detect spam (scam links, promotion, duplicates) in YouTube comments.
- **Data.** About 2,000 manually labelled comments (spam = 1, genuine = 0); source and split not stated (the survey cites TubeSpam).
- **Method.** Naive Bayes; a web page with a "Detect" button.
- **Results.** Accuracy 92.78%, reported as the highest of several algorithms, but the comparison table is not present in the text I extracted and no precision, recall or confusion matrix is given. Two sample comments are classified correctly. The conclusion says it is "18% more effective than the previous strategy" without support.
- **Limits.** No split ratio, no per-class metrics, no baseline, no error analysis; space spent on UML diagrams and a tennis example for Bayes' rule.
- **Use for us.** A definition of spam (comments that collect data, redirect users, or are repetitive and untargeted) and a reminder of the scam risk; the survey section lists related YouTube spam work. Not usable as performance evidence.

## 11. Bhuiyan et al. (2017), Retrieving YouTube Video by Sentiment Analysis on User Comment

ICSIPA 2017 (IEEE), Malaysia. 5 pages.

- **Problem.** Rank or retrieve relevant and high-quality videos using comment sentiment rather than views and likes.
- **Data.** 1,000 videos (10 categories, 100 each), up to 1,000 comments per video (about 1 million comments).
- **Method.** Remove dates, links, numbers, special characters, emoticons and non-English text; two datasets (all words without stop words; adjectives only via Stanford POS tagger); SentiStrength lexicon; the standard deviation of sentiment scores per video; threshold 0.5 chosen after 10 volunteers inspected 100 videos.
- **Results (Table II).** "Accuracy" by category for dataset 1: science and technology 86.88%, entertainment 82.33%, news and politics 80.24%, cartoon 64.55%; dataset 2 is lower (34.89% to 63.99%). The "both datasets together" value is simply the mean of the two (for example (86.88 + 63.99)/2 = 75.435, computed), and the abstract's "maximum 75.435%" refers to that mean.
- **Limits.** Ground truth for "relevant and high quality" is the volunteers' judgement on only 100 videos; "accuracy" is not defined; the threshold was set from the same inspection; Table III's "accuracy" values (for example 1.13) are standard deviations, not accuracies; English lexicon, non-English comments removed.
- **Use for us.** Early example of using comment sentiment as a quality signal for videos; performance varying by domain (news and cartoons lower) supports testing across domains; again non-English text is discarded.
- **Cite carefully.** For the idea and the domain variation; avoid quoting its "accuracy" figures.

---

## Cross-paper observations, papers 8 to 11

- Papers 8, 10 and 11 report little or no evaluation; paper 9 has an evaluation but on tiny test sets with threshold tuning on test results.
- The English-only pipeline is the norm (papers 5, 8, 11 discard non-English comments). Paper 9 is the only one in Sinhala, and it says Singlish is future work. This is the gap Component 2 addresses, subject to a wider literature search.
- Paper 9's literature survey (Ross et al. 2017; Warner and Hirschberg 2012; Davidson et al. 2017) is worth following up for annotation-reliability arguments.

---

## 12. Yanto et al. (2025), Spam Detection on YouTube Comment Section: Comparison Between Deep Learning and Machine Learning Methods

IAICT 2025 (IEEE), Indonesia. 6 pages.

- **Problem.** Compare classical ML and deep learning for YouTube comment spam.
- **Data.** 2,519 comments: the public "YouTube Spam Collection" (UCI) plus some comments scraped by the authors; 80/20 split, test set 500; labels for scraped comments not described; roughly balanced classes. No mention of duplicate removal.
- **Method.** Tokenising, lemmatising, stop-word removal; TF-IDF for classical models, Word2Vec skip-gram for LSTM/GRU; hyperparameter tuning; LR, RF, SVM, FastText, LSTM, GRU. Metrics: accuracy, F1, ROC AUC; per-class precision/recall for FastText and GRU.
- **Results.** Accuracy: FastText 0.9600, RF 0.9580, SVM 0.9560, LR 0.9420, GRU 0.9160, LSTM 0.8920. For FastText, spam precision 0.9748 / recall 0.9431; for GRU, spam precision 0.9636 / recall 0.8618 (so spam is under-detected). Conclusion: classical ML beats deep learning here.
- **Limits.**
  - FastText is itself a shallow neural network, yet it is grouped with "classical" ML.
  - On 500 test comments, 0.9600 vs 0.9580 is one comment, so the ranking among the top models is not meaningful; no confidence intervals or repeated splits.
  - The deep-learning decision thresholds (0.9 for LSTM, 0.35 for GRU) were chosen on the test set.
  - The statement that no earlier work compares ML and DL contradicts its own references (for example Airlangga 2024).
  - English only; small data.
- **Use for us.** Evidence that simple TF-IDF-based models are strong on small data, which justifies strong classical baselines next to transformers; a more complete metric set than most spam papers (per-class precision/recall).
- **Cite carefully.** Do not use the model ranking; use it for the small-data point and the spam under-detection pattern.

## 13. Makrynioti et al. (2023), Unveiling Conversational Patterns: Intent Classification and Clustering in Reddit's Firearm Trade Community

IEEE BigData 2023, Greece (CERTH). 10 pages. The closest published example to our intent labelling.

- **Problem.** Find suspicious firearm-trade conversations on Reddit by classifying the intent of each post and comment, then clustering the intent sequences of each thread.
- **Data.** r/GunDeals: 587 posts with comments (4.96 MB). Intent labels (Table II): Advice 6,182; Comment 5,360; Information Seeking 2,416; Offer 1,101; Request 400; Social 294; Exchange 116; Tutorial 53 (total 15,922, computed). Two annotators labelled; **no agreement figure is reported.** Categories are taken from Caines et al. (2018, underground forums) plus an added "Advice".
- **Method.** DIET (RASA) transformer intent classifier, 80/20 split, 300 epochs. Then each thread's predicted intents are polynomial-encoded, zero-padded to 56 values, and clustered (K-Means, agglomerative, DBSCAN; k = 7, 9, 12). Cluster quality by silhouette score plus a manual look at 10 threads per cluster.
- **Results.** Intent accuracy 64.7%, weighted F1 0.644. Per class (Table IV): Information Seeking F1 0.814, Offer 0.745, Advice 0.655, Comment 0.589, Exchange 0.285, Social 0.194, **Request 0.107 (support 18)**, Tutorial 0.000. Macro-F1 about 0.42 (computed; not reported by the authors). Best clustering: agglomerative, 12 clusters, Ward linkage, silhouette 0.364.
- **Limits.**
  - The rare intents that matter for the stated purpose (Request, Exchange) are the ones the classifier gets wrong, yet clusters 4 and 6 are presented as "crucial for suspicious activity" because of them.
  - Intents were predicted for all threads, including the data the classifier was trained on (the authors say so).
  - Silhouette scores rise with more clusters; the authors capped at 12 for interpretability. Cluster evaluation is a manual look at 10 threads; no agreement.
  - Single-label intents for long comments that contain several intents (acknowledged); future work suggests multi-label.
  - Text parameters in Table III (DBSCAN min samples 150, 200) differ from those in the text (200, 300).
- **Use for us.**
  - A published precedent for an 8-category intent scheme, derived from an earlier forum-intent taxonomy ("informed by prior work"), annotated by two people.
  - A clear illustration of the problem we hit: rare request classes with very low F1 and a weighted average that hides it (use macro-F1).
  - Multi-intent comments, and conversation context, are acknowledged as issues, which supports our parent-comment handling and a multi-label option.
- **Cite carefully.** The paper omits annotator agreement; do not claim its taxonomy was validated.

## 14. Shekhar et al. (2021), Utilizing Topic Modelling to Identify Abusive Comments on YouTube

CONIT 2021 (IEEE), India. 5 pages.

- **Problem.** Find which YouTube uploaders attract the most abusive comments.
- **Data and method.** Videos of a handful of hand-picked YouTube personalities; comments of each uploader concatenated into a single document (a document-term matrix with 8 rows and 7,143 columns); LDA with 4 topics; TextBlob polarity and subjectivity; counts of mild and swear words.
- **Results.** Qualitative claims: some uploaders get more swear words; named individuals are called "worse victims of cyber-bullying"; the authors propose contacting YouTube or "cyber police" to ban comments on one uploader's videos.
- **Limits.** LDA on 8 documents is not meaningful; no labels, no evaluation, no validation of "abusive"; TextBlob is an English polarity tool; speculative personal explanations (for example about an uploader's appearance); it identifies real, named individuals, including a minor, and proposes action against them.
- **Use for us.** A caution on topic models (LDA on aggregated documents, no check that topics mean anything) and on ethics: use hashed commenter identifiers, do not identify or accuse individuals.
- **Cite carefully.** Better not to cite as evidence; at most as an example of the weak use of LDA and polarity tools.

## 15. Daryanto and Irsyadi (2026), Web-Based Detection of Online Gambling Promotional Comments on YouTube Using Logistic Regression and TF-IDF

SIML 2026 (IEEE), Indonesia. 5 pages.

- **Problem.** Detect gambling promotion that evades filters with obfuscation (decorative Unicode, spaced letters, leetspeak).
- **Data.** 18,902 raw comments (July to September 2025, several channels); after duplicate removal 9,987 (8,914, about 47%, removed as duplicates; computed). Classes after cleaning: 2,261 promotional, 7,726 non-promotional. Labels: manual review; promotional if it has gambling keywords, obfuscated patterns or links. No annotator count or agreement.
- **Method.** Normalisation (Unicode variants, leetspeak, repeated and separated characters); TF-IDF word (1 to 3) plus character (2 to 4) n-grams via FeatureUnion; logistic regression (L2, C = 10, balanced classes); 80/20 stratified split with the vectoriser fitted on training data only; stratified 5-fold CV; ROC.
- **Results.** Test set 1,998: TN 1,544, TP 442, FP 2, FN 10. Accuracy 0.994; promotional precision 0.9955, recall 0.9779 (checked against the matrix, computed). CV mean F1 0.9902 (sd 0.0024); AUC 0.9998. Majority-class accuracy is about 77.4% (computed).
- **Limits.** The labelling rule uses the same cues the model learns (keywords, obfuscation, links), so the task is partly circular and easy; no baseline or comparison model (the authors say so); few channels and a short period; no annotator agreement. The authors themselves caution that results are inflated by repetitive cues.
- **Use for us.**
  - A good model of careful practice: deduplication before splitting, vectoriser fit on training only, CV plus error analysis, and an honest limitations section.
  - Duplicates inflate data: nearly half of the raw comments were duplicates, which supports our duplicate and spam handling for the panel's "artificial manipulation" comment.
  - Obfuscated text (decorative Unicode, spaced letters) is a relevant normalisation topic for Sinhala/Singlish comments too; check how common it is in our corpus before claiming this.
- **Cite carefully.** Treat 99.4% as the performance on an easy, partly circular task.

---

## Cross-paper observations, papers 12 to 15

- Spam and promotion detection is repeatedly reported at 92 to 99% accuracy on small, easy, mostly English or Indonesian data (papers 2, 10, 12, 15). Treat as background, not as evidence for our harder problem.
- Paper 13 is the one that matters for the intent scheme (rare request classes, no agreement reported, single-label limits).
- Paper 14 is a caution on topic models and on ethics.
- Paper 15 shows good practice for deduplication, leakage control and reporting.

---

## 16. Jayasuriya, Munasinghe and Thelijjagoda (2021), Sentiment Classification of Sinhala Content in Social Media: An Ensemble Approach

ICIIS 2021 (IEEE), SLIIT Business School, Sri Lanka. 6 pages.

Reading note: the PDF text layer was empty, so I read it with the Mac's built-in text recognition (OCR). The body text is reliable; some table cells came out scrambled (Table IV), so only figures I could cross-check are quoted.

- **Problem.** Binary (positive/negative) sentiment of Sinhala YouTube comments in the sports domain; improve on the authors' earlier work with word and character n-grams.
- **Data.** Comments from sports videos, 2015 to 2020; 2,210 comments, balanced 1,105 positive / 1,105 negative; train 1,660 / test 550 (830+830 and 275+275). Comments longer than five sentences were split manually so each part holds one sentiment (2,810 sentences in total). Corpus 21,753 words, 8,090 unique. Cleaning keeps only Sinhala characters and punctuation (all non-Sinhala characters removed). The paper does not describe who labelled the comments or any agreement.
- **Method.** 13 scikit-learn algorithms with word n-grams and character n-grams (with and without word-boundary awareness), with and without stop-word removal: (5 + 18 + 18) x 2 = 82 base learners per algorithm, 1,066 in total (checked). A stacking ensemble picks up to 10 base learners at random from accuracy groups (>80%, 80 to 77%, 77 to 65%), adding one only if it raises accuracy by more than 0.5%; a meta-classifier is trained on out-of-sample predictions (3-fold CV inside 6-fold CV).
- **Results.** Earlier study (as restated here): word unigram logistic regression accuracy 0.7435 (kappa 0.487); best character n-gram single model (LR, N=4) 0.8065 (kappa 0.613); best combinations about 0.82 (MNB/CNB/LR). Stacking ensemble with an LR meta-classifier 83.8%, about 1.5 points above the best single model (0.838 vs 0.8235, computed).
- **Limits.** The ensemble is chosen by a random search that maximises the same accuracy that is then reported, over a pool of 1,066 learners, so the 1.5-point gain is likely to be optimistic and is within what selection alone could produce; no separate untouched test set is described for the final ensemble. Binary only (no neutral or mixed). One domain, Sinhala script only. No annotation process or agreement described. The claim that models do not transfer across domains is stated, not tested.
- **Use for us.**
  - Character n-grams beat word n-grams on Sinhala (about 0.81 vs 0.74), explained by spelling variation; this supports including a character n-gram TF-IDF baseline for our noisy Sinhala/Singlish text.
  - A local (SLIIT) reference for Sinhala sentiment and for a dataset of about 2,000 comments, similar in size to our target.
- **Cite carefully.** Quote the single-model results; treat 83.8% as selection-optimistic.

## 17. Perera and Caldera (2026), Sinhala-English Code-Mixed Corpus for Sentiment Analysis: Development and Baseline Evaluation

ACDSA 2026 (IEEE), University of Vavuniya / UCSC. 7 pages. The closest paper to our language setting and to our annotation reporting.

- **Problem.** A sentiment-annotated corpus for Sinhala-English code-mixed (Singlish plus English) YouTube comments, with baselines.
- **Data.** Over 50,000 comments collected; each reviewed by hand; kept only comments with at least one English word and at least one romanised Sinhala word, 2 to 15 words long; 13,414 comments from varied domains (politics, education, telecom, technology, reality shows, TV, interviews, music, movies). Anonymised; emojis kept. Token mix: 48.40% Singlish, 44.06% English, 0.03% other, 7.51% unknown. Labels: Positive 5,717, Negative 5,657, Neutral 2,040 (neutral defined as no clear emotion: factual, objective, informational, including asking questions and giving instructions).
- **Annotation.** Three annotators per comment, following Mohammad's (2016) practical guide to sentiment annotation; Krippendorff's alpha 0.885 (nominal) and 0.890 (ordinal). The paper lists three "difficult examples" (a possibly sarcastic comment, a comment that praises only the rap part of a song, and a context-dependent two-word comment) as typical ambiguity.
- **Method.** One 80/20 split stored as two files; lowercase, remove numbers and punctuation, keep repeated letters (removing them lowered performance, as in "lassssanai"); TF-IDF; SMOTE for classical models; weighted loss or focal loss for transformers; macro-F1 as the main metric.
- **Results (macro-F1).** MNB 0.7418, LR 0.7366, SVM 0.7327, BERT 0.7303, DistilBERT 0.7289, XLM-R 0.7048, ALBERT 0.6960, KNN 0.6939, RF 0.6924, DT 0.6122. Test supports 1,144 / 1,131 / 408. Neutral class is weakest for all models (precision and recall about 0.3 to 0.7). Transformers did not clearly beat classical models.
- **Limits.** Single split, no confidence intervals; differences among the top models (0.7418 vs 0.7303) are small. The corpus is restricted to short (2 to 15 words), Latin-script comments that were selected by hand as code-mixed, so it is not a random sample of comments; Sinhala-script comments are future work. Three-class sentiment only (no target or demand). The conclusion that results "validated the dataset quality" does not follow from baseline scores. The reported alpha is high compared with Tamil-English (0.66) and similar to Malayalam-English (0.89) in its related-work section.
- **Use for us.**
  - A direct precedent for how to report annotation: three annotators, Krippendorff's alpha (nominal and ordinal), a list of difficult examples, an anonymisation statement.
  - Baselines and metric choice (macro-F1) to compare against; classical models are competitive with transformers on this kind of data, which supports strong TF-IDF baselines.
  - Neutral is the hard class; and they define neutral to include questions, which is consistent with our rule that a question is NEUTRAL.
  - Keep repeated letters in preprocessing.
  - Our data differs in that it includes Sinhala script and Latin script, longer comments, several programme types and target-level labels, which is a way to state our contribution.
- **Cite carefully.** Report their alpha as theirs, on short hand-selected comments; do not read it as a ceiling for other schemes.

## 18. De Silva, Ahangama and Perera (2021), Sinhala Text Extraction from YouTube Thumbnails using Convolutional Spiking Neural Networks

FITI 2021 (IEEE), University of Moratuwa. 6 pages.

- **Problem.** Read Sinhala text printed in YouTube thumbnails.
- **Data and method.** 247 Sinhala characters (including 10 digits) in about 100 fonts each (24,700 images), but the network was trained on only 30 common characters because training on all took too long. Pipeline: background removal, line, word and character segmentation, a convolutional spiking neural network (Nengo-DL) compared with template matching, and dictionary-based spelling correction.
- **Results.** On a test set of 30 isolated character images, CSNN 29/30 (96.67%) and template matching 27/30 (90%); time 3.97 s vs 46.45 s. The discussion section reports different numbers (20 random images: CSNN 85%, template matching 65%), and the abstract says about 85%.
- **Limits.** Very small test sets of isolated characters, not whole thumbnails; inconsistent accuracy figures (96.67% vs 85%); end-to-end text extraction is not evaluated; only 30 of 247 characters are covered.
- **Use for us.** Marginal. It shows that Sinhala text in video thumbnails is unexplored as a content signal; at most a one-line mention in future work on video-side (supply) features. Not recommended as evidence.

---

## Cross-paper observations, papers 16 to 18 and the Sinhala picture so far

- Published Sinhala sentiment and classification datasets are small: 184 to 238 racist-comment items (paper 9), 2,210 sports comments (16), 5,010 news comments (1), 13,414 short Latin-script code-mixed comments (17). A labelled set of about 2,000 comments is in the same range.
- Almost all are binary or three-class sentiment, one domain, and either Sinhala script only (1, 9, 16) or Latin script only (17). None labels targets or demand.
- Where agreement is reported (1: 0.52 multi-label vs 0.92 binary; 17: 0.885), simpler labels give higher agreement; papers 9 and 16 give no process or agreement.
- Classical models are competitive with transformers on these small datasets (papers 16 and 17).

---

## 19. De Saa and Ranathunga (2020), Self-Reflective and Introspective Feature Model for Hate Content Detection in Sinhala YouTube Videos

FITI 2020 (IEEE), University of Moratuwa. 6 pages. (The "(1)" copy of this file is identical; the "Ensemble Approach (1)" file is a second copy of paper 16.)

- **Problem.** Decide whether a Sinhala YouTube video is hateful, using its comments ("introspective" data) and its own text ("self-reflective": thumbnail text, title, description, tags).
- **Data.** 1,000 randomly chosen Sinhala videos with at least 100 comments each, labelled hate (450) or not hate (550) by three people using majority vote and YouTube's hate-speech policy. A separate 2,000-comment set (1,050 "positive", 950 "negative") for the comment classifier.
- **Method.** Two stages: a comment classifier (TF-IDF or counts or word2vec, positive/negative word percentages, Sinhala negation handling that appends "not_" to the word before නැහැ, බෑ, එපා and similar), then a video classifier using TF-IDF of the video's text, the ratio of positive to negative comments predicted by stage one, and the like/dislike ratio. 80/20 split; logistic regression, SVM, random forest, neural network, naive Bayes, and a lexicon method.
- **Results.** Comment classifier: LR and SVM accuracy 0.77, random forest 0.75, ANN 0.74, lexicon 0.52. Video classifier: TF-IDF 0.89 vs counts 0.73 (with LR); LR 0.89, RF 0.83, MNB 0.83, ANN 0.81. Test sets are about 400 comments and 200 videos.
- **Limits.**
  - The comment labels are described both as sentiment (positive/negative) and as hateful or not, and the lexicon is built from the "not hate" class, so the "sentiment" task is really hate vs not hate; sentiment and hate are conflated.
  - Video labels were probably assigned from the same title, thumbnail and description text that the model then reads, so the 0.89 may measure label leakage; the comment classifier's output is also used on the same videos it may have been trained on (not described).
  - Single split, no confusion matrices, precision, recall, F1 and accuracy almost identical (weighted averages); majority-class accuracy is about 55% (computed). No agreement figure for the three annotators.
  - The like/dislike ratio feature: I believe YouTube has since hidden public dislike counts, so this feature may no longer be obtainable; check before relying on it.
- **Use for us.**
  - Precedent for combining comments with video metadata (title, description, tags) for Sinhala YouTube, which parallels our supply side.
  - Sinhala negation handling (negators affect the previous word), a possible preprocessing feature for Sinhala-script comments.
  - Three-annotator majority vote, and future work that names sarcasm as unsolved.
- **Cite carefully.** Treat 89% as an optimistic video-level result on a small test set; do not use it as a sentiment benchmark.

---

## Running list of papers read in full (19)

1 Demotte 2020 | 2 Abdullah 2018 | 3 Wijaya 2020 | 4 Qosim 2021 | 5 Dhanalakshmi 2024 | 6 Rathod 2024 | 7 Rahyadi 2023 | 8 Pradhan 2021 | 9 Dias 2018 | 10 Valpadasu 2023 | 11 Bhuiyan 2017 | 12 Yanto 2025 | 13 Makrynioti 2023 | 14 Shekhar 2021 | 15 Daryanto 2026 | 16 Jayasuriya 2021 | 17 Perera 2026 | 18 De Silva 2021 | 19 De Saa 2020.
Not yet read in full: Poché et al. 2017, Möller et al. 2023, and the other papers in the master sheet.

---

## 20. Haturusinghe et al., Subasa: Adapting Language Models for Low-resourced Offensive Language Detection in Sinhala

University of Kelaniya / RIT / George Mason. 11 pages (venue and year are not shown in the text I read; it cites 2024 work). Code and models are public.

- **Problem.** Offensive-language detection for Sinhala (binary, offensive or not), where resources and LLM support are weak.
- **Data.** SOLD (Ranasinghe et al., 2024): Sinhala-script tweets, 7,500 train and 2,500 test; train split 9:1 into 6,750 / 750. Sentence labels by majority vote of three annotators; token-level "rationales" kept where at least two of three agree. Class-imbalanced (hence macro-F1).
- **Method.** (1) XLM-R base with an intermediate "masked rationale prediction" (MRP) step before fine-tuning; (2) QLoRA instruction-tuning of Llama 3.1 8B, Llama 3.2 3B and Mistral 7B with a prompt asking for OFF/NOT plus the offensive phrases.
- **Results (macro-F1).** Subasa-XLM-R 0.84, vanilla fine-tuned XLM-R 0.82, 2D CNN 0.76, 1D CNN 0.69; Subasa-Llama-3.1-8B 0.826, Subasa-Llama-3.2-3B 0.804, Subasa-Mistral 0.799; zero-shot GPT-4o 0.733, Aya101 0.690; the untuned instruct models 0.586 (Llama 3.1), 0.373 (Llama 3.2) and 0.295 (Mistral), the last two predicting almost one class. Ablation: no intermediate task 0.82, MLM 0.83, MRP 0.84 (mask ratios 0.25 to 1.0 give 0.82 to 0.84).
- **Checks I did.** The per-class numbers for the XLM-R and fine-tuned Llama rows reconcile with their macro-F1 (computed). The GPT-4o row does not: offensive precision 0.622 and recall 0.584 imply F1 of about 0.60, not the 0.748 shown, so its 0.733 cannot be verified from Table 4.
- **Limits.** Single run per configuration, no seeds or confidence intervals, so the 1 to 2 point gains for MRP are within plausible noise; "fine-tuned small model beats zero-shot GPT-4o" compares a trained model with an untuned one using the training prompt; Twitter and Sinhala script only (no Romanised or mixed text); offensive language, not YouTube or intent.
- **Use for us.**
  - A useful expectation for our plan: zero-shot LLMs are weak in Sinhala (GPT-4o 0.73; open instruct models 0.3 to 0.6), while a fine-tuned XLM-R base on about 7k labels reaches 0.82. That supports validating Gemini on our blind labels and comparing it with a fine-tuned XLM-R and strong classical baselines, rather than assuming zero-shot is enough.
  - Reporting style: per-class precision, recall and F1, weighted and macro, and an ablation.
  - Three-annotator majority vote and token-level evidence spans (a possible model for an "evidence span" field in our labels).
- **Cite carefully.** Do not use the GPT-4o figure.

## 21. Timoshenko and Hauser (2019, working-paper version June 2018), Identifying Customer Needs from User-Generated Content

Published in Marketing Science 38(1): 1-20 (cite the published version; this is the working paper, 50 pages).

- **Problem.** Can user-generated content (UGC) replace or complement customer interviews for finding customer needs, and can machine learning make the review cheaper?
- **Data.** 115,099 Amazon oral-care reviews (1996 to 2014); 12,000 sentences sampled (8,000 + 4,000) and fully coded by three professional analysts; a benchmark set of 86 interview-based customer needs (6 primary, 22 secondary groups) from a consulting firm.
- **Method.** A human-machine hybrid: split into sentences; train skip-gram embeddings on the corpus; a CNN filters "informative" sentences; sentence embeddings are clustered (Ward) and one sentence is sampled per cluster to avoid redundancy; analysts then write the needs.
- **Results.** 52% of the 8,000 sentences contain at least one customer need (9.2% two or more); the most frequent 10% of needs make up 54% of informative sentences while 17 needs appear at most 5 times. From 8,000 sentences analysts found 74 of 86 interview needs plus 8 new ones; with 4,000 more, 83 of 86, and 91 needs overall from UGC against 86 from interviews. A blind re-coding of 200 sentences gave 80% agreement with the same analyst two weeks later and 70% with the original coders (71.4% of needs recovered). A survey of 197 customers rated needs: needs found by both sources were most important; UGC-unique needs were less important but accounted for about 20% of "hidden opportunities" (low importance, low current performance). The CNN's accuracy on informative-vs-not is about 74% (SVM 66%; human inter-coder 70%) and stabilises after about 500 labelled sentences. ML screening cuts the sentences needed by about 15 to 22%, and overall cost by 46 to 52% against interviews. Three further industry applications (kitchen appliances, skin treatment, prepared foods) are described.
- **Findings that bear directly on our claims.**
  - **Frequency is not importance:** mention frequency correlates only weakly with importance (r = 0.21, p = 0.06); using only needs above the median frequency would miss 29% of high-importance needs and 72% of hidden opportunities. So "what is discussed most" must not be presented as "what matters most".
  - **Most UGC is repetitive or uninformative:** a filter for informative comments (like our meaningful-comment filter) and diversity sampling are justified; helpfulness ratings do not predict informativeness (r = 0.01).
  - **Human review remains the last step:** the output is decision support for analysts.
  - Validation design worth copying: compare with an independent benchmark (interviews), measure agreement of coders, and run a prioritisation survey.
- **Limits.** One product category as the main test, English Amazon reviews, sentence level; self-selection could matter in other categories (the authors say so); the efficiency gains are modest.
- **Use for us.** The strongest published precedent for mining demand from comments; supports our filter-then-cluster pipeline, the claim that comments carry real information, and the need for an independent check (for us: a content planner's view, later uploads, or the finale/elimination order).
- **Cite carefully.** The 70% inter-coder figure is for a harder task (needs from sentences) than ours.

## 22. Egger and Yu (2022), A Topic Modeling Comparison Between LDA, NMF, Top2Vec, and BERTopic to Demystify Twitter Posts

Frontiers in Sociology 7:886498. 14 pages.

- **Problem.** Compare four topic models on short social-media text.
- **Data.** 31,800 unique English tweets (from 50,000) collected in November 2021 with #covidtravel / #covid + #travel.
- **Method.** LDA (grid search; 14 topics, coherence 0.52), NMF (10 topics by coherence), Top2Vec (universal sentence encoder, UMAP + HDBSCAN, automatic topic count), BERTopic (sentence-transformers, UMAP + HDBSCAN, c-TF-IDF). LDA and NMF used preprocessed text; the embedding models used the raw text.
- **Results.** Evaluation is by the authors' reading of the topics, not by a metric. They report BERTopic about 343 topics and Top2Vec 253 (309 in the search example), too many to read, so topics were merged (Top2Vec to 10); LDA gave several vague topics; NMF gave clear, standard topics; BERTopic gave the most novel insight. They recommend BERTopic and NMF, with Top2Vec next and LDA last.
- **Limits.** One English Covid-travel dataset; judged by interpretation, no ground truth or agreement; the embedding models used default settings while LDA and NMF were tuned; topic counts in the text are inconsistent (309 vs 253 for Top2Vec); results change between runs (acknowledged).
- **Their summary of disadvantages (Table 5).** Embedding methods produce too many topics, many outliers, one topic per document, poor suitability for small data (below about 1,000 documents), and no objective evaluation metrics; LDA needs the topic count in advance and gives overlapping, non-deterministic topics.
- **Use for us.** Supports using embeddings (and a fixed number of clusters) for short text, and explains our own experience that BERTopic-style HDBSCAN put most comments in one group; also supports reporting stability across settings and giving topics human names after reading examples.
- **Cite carefully.** A qualitative comparison on one dataset, not a benchmark.

## 23. Wang, Orton, Wagenseller and Xu (2018), Towards Understanding Community Interests With Topic Modeling

IEEE Access 6, 24660-24667. 8 pages.

- **Problem.** Do Twitter users in a structure-based community share topical interests?
- **Data.** Follower network of 190,520 users and 1,001,528 edges (2013); communities from two algorithms (1,883 CAA communities covering 24,146 users; 8,526 Infomap communities covering 153,216 users); up to 3,200 recent tweets per user (mean 1,462), aggregated into one document per user.
- **Method.** LDA trained on English Wikipedia (over 5 million articles), with 25, 50, 75 and 100 topics and default priors; a user's tweets are mapped to a topic distribution; similarity is the Jensen-Shannon divergence between two users' topic distributions (range 0 to ln 2); "internal" similarity (within a clique or community) is compared with "external" similarity (random users of the same number).
- **Results.** Most cliques and communities of 4 to 150 users have internal JSD below 0.2 and lower than external JSD; larger communities behave unexpectedly (unexplained). As the number of topics increases, both internal and external JSD increase.
- **Limits.** Topic quality judged by looking at topic words (no coherence metric); LDA trained on Wikipedia, not tweets; default priors; no statistical tests; 2013 data; "validates the topic model" is circular.
- **Use for us.** Two practical points for our divergence analysis: (1) JSD values depend on the number of topics, so any reported gap must be given with a sensitivity check across k; (2) interpret a JSD against a random baseline (their external similarity), which we can mimic by shuffling comment-to-video assignments. It is not evidence about audience demand.
- **Cite carefully.** Only for the JSD-on-topic-distributions method and the dependence on k.

---

## Running list of papers read in full (23)

1 Demotte 2020 | 2 Abdullah 2018 | 3 Wijaya 2020 | 4 Qosim 2021 | 5 Dhanalakshmi 2024 | 6 Rathod 2024 | 7 Rahyadi 2023 | 8 Pradhan 2021 | 9 Dias 2018 | 10 Valpadasu 2023 | 11 Bhuiyan 2017 | 12 Yanto 2025 | 13 Makrynioti 2023 | 14 Shekhar 2021 | 15 Daryanto 2026 | 16 Jayasuriya 2021 | 17 Perera 2026 | 18 De Silva 2021 | 19 De Saa 2020 | 20 Subasa | 21 Timoshenko and Hauser | 22 Egger and Yu 2022 | 23 Wang et al. 2018.
Present in `Research_PP1/untitled folder` but not yet read in full: Poché 2017, Möller 2023, Pinto, mE5, MMTEB, BERTopic, Nielsen (JSD), Kullback-Leibler, TubeSpam, script sensitivity, transliteration evaluation, SinMix2Mono, "Quantifying and Visualizing the Demand and Supply", "unsupervised cross lingual", MTER, "On the language".

---

## 24. Poché et al. (2017), Analyzing User Comments on YouTube Coding Tutorial Videos

IEEE/ACM ICPC 2017, Louisiana State University. 11 pages. (`poche.pdf` and `Analyzing_User_Comments_on_YouTube_Coding_Tutorial_Videos.pdf` are the same paper.)

- **Problem.** Help creators of coding tutorials find the useful comments (questions, errors, requests, suggestions) among many.
- **Data.** 12 coding-tutorial videos (HTML, C++, Android, CSS, Java, MySQL, Python, C#; 2010 to 2015); 41,773 comments collected on 6 September 2016; 500 random comments per video, 6,000 in total. Five annotators (two PhD students, two senior undergraduates, one professor) labelled each comment; majority vote; about 3 weeks. No agreement statistic is reported.
- **Labels.** Two classes. *Content concerns* (useful): questions or concerns about parts of the content, errors in the video, requests for future content (for example "Can you make a Arcpy video?"), suggestions to improve quality or media settings. *Miscellaneous*: praise, insults, spam. From Table I the useful counts add up to 1,827 of 6,000 (30.5%, computed).
- **Method.** Weka, multinomial Naive Bayes and SVM (SMO, universal kernel), 10-fold cross-validation; stemming and stop-word removal variants. Then extractive summarisation of the useful comments with TF, hybrid TF-IDF and SumBasic (redundancy control), judged by 12 programmers who each chose 10 representative comments for 2 to 3 videos (6 videos, 30 reference summaries); metric is term-overlap recall against a random baseline; a pilot with two programmers motivated the design.
- **Results.** SVM P 0.79, R 0.75, F 0.77; NB F 0.68; SVM with stemming F 0.75 and with stemming plus stop-word removal F 0.70. Removing stop words hurt because question words ("why", "what", "is") signal content concerns. SumBasic gave the best recall, then hybrid TF-IDF, then TF; all beat random.
- **Limits.** The abstract calls 77% "accuracy" but 0.77 is an F-measure, and the table does not say for which class or averaging. With 30.5% useful comments, accuracy of a majority guess would be about 69.5% (computed). Coding-tutorial domain, English, small sample (12 videos); no coder agreement; recall by term overlap is a weak summary metric; evaluation by programmers on 6 videos.
- **Use for us.**
  - The "informative vs miscellaneous" split is the precedent for our meaningful-comment filter, and "requests for future content" and "suggestions to improve" sit inside its useful class (a binary label, not an 8-way intent scheme).
  - About 30% informative is a reference point for how much of a comment stream is actionable under a narrow definition (Möller's broader definition gives 78 to 83%).
  - Do not strip question words in preprocessing.
  - Extractive summarisation with redundancy control is a workable way to present a ranked list of requests.
- **Cite carefully.** Say "F-measure 0.77", not "accuracy 77%"; say it is a binary useful/not useful scheme.

## 25. Möller, Vermeer and Baumgartner (2024), Cutting Through the Comment Chaos: A Supervised Machine Learning Approach to Identifying Relevant YouTube Comments

Social Science Computer Review 42(1): 162-185 (online 2023), University of Amsterdam. 24 pages.

- **Problem.** What share of comments on music videos is relevant to researchers, and why are the relevant ones relevant?
- **Data.** 309 selected top-viewed English or instrumental music videos (305 returned by the API); the 600 most recent top-level comments per video (replies not collected); 182,367 comments (22 to 29 April 2022). Video title, description, upload date, channel and lyrics were included as inputs alongside the comment text. A random subset of 21,152 comments was hand-coded, with 2,256 (about 10%) coded by all three coders: 16,625 English (78.6%); of these 13,819 relevant (83.1%).
- **Definition and labels.** Relevant means the comment reflects a viewer's thoughts or experience of the video or its maker, or the social experience of watching it. Six reasons (a comment can have several): positive evaluation 39.5%, community 29.6%, personal experience 25.6%, providing information 8.2%, negative evaluation 2.7%, requesting information 0.9% (126 comments), plus "other" 6.3%. The categories come from Uses and Gratifications theory (information sharing, information seeking, social interaction). The codebook was refined over four sessions; three coders had seven training sessions and two practice rounds; the codebook is on OSF.
- **Reliability.** Percentage agreement 0.88 to 0.99; Krippendorff's alpha: English 0.90, positive evaluation 0.76, community 0.75, negative evaluation 0.72, personal experience 0.71, requesting information 0.71, providing information 0.65, relevance 0.64, other 0.36 (the text gives 0.34 for "other"); threshold 0.667 not met for three variables.
- **Method.** scikit-learn: multinomial NB, logistic regression, KNN, C4.5 decision tree and SVM, each with count or TF-IDF features, 80/20 split, 90 models (10 per variable); weighted accuracy, precision, recall and F1; 5-fold cross-validation as a check.
- **Results.** Best: English 0.88 accuracy (LR, count vectoriser); relevance 0.81 accuracy and F1 (LR, count); positive evaluation F1 0.80; personal experience and community 0.85 (LR, count). Applied to the other 161,215 comments: 84.3% English, 77.8% of those relevant. For rare categories the automatic distribution departs from the manual one: requesting information 0.05% vs 0.91% (about 18 times lower), providing information 3.1% vs 8.2%.
- **Checks I did.** Accuracies of about 0.98 for negative evaluation and 0.99 for requesting information are the same as predicting "absent" for everything, since those categories are 2.7% and 0.9% of the data (97.3% and 99.1%, computed); the footnotes admit several of the best models predicted none of the minority class (precision and F1 ill-defined). For requesting information, the top features were comment-ID tokens, that is, the model memorised individual comments rather than learning words that signal a request.
- **Limits.** Music videos only, top-level comments only, English only; weighted averages hide the rare classes; low reliability for relevance and "other"; classifiers for rare categories failed (the authors say so).
- **Authors' recommendations.** Quality of the manual annotation limits the model; broad categories that cover many cases work better than rare ones (at a cost in theoretical detail); justify preprocessing choices (stop-word removal was not always needed); compare vectorisers; retrain for other genres.
- **Use for us.**
  - A published precedent for an "informed by theory" comment scheme with multi-label categories, three coders, Krippendorff's alpha and an open codebook.
  - Direct evidence that requests are rare in entertainment comments (under 1%) and that classifiers on a rare class fail without enough examples: it supports macro-F1 and per-class reporting, and the finding that explicit requests need more examples or a different approach.
  - Definition matters: a narrow definition (Poché, 30% useful) and a broad one (Möller, 78 to 83% relevant) give very different shares.
  - Including the video's metadata with the comment is a reasonable design for our context features.
- **Cite carefully.** "Requesting information" is a request for information, not for content; Codex's description of the categories and counts matches the paper.

---

## Running list of papers read in full (25)

1 Demotte 2020 | 2 Abdullah 2018 | 3 Wijaya 2020 | 4 Qosim 2021 | 5 Dhanalakshmi 2024 | 6 Rathod 2024 | 7 Rahyadi 2023 | 8 Pradhan 2021 | 9 Dias 2018 | 10 Valpadasu 2023 | 11 Bhuiyan 2017 | 12 Yanto 2025 | 13 Makrynioti 2023 | 14 Shekhar 2021 | 15 Daryanto 2026 | 16 Jayasuriya 2021 | 17 Perera 2026 | 18 De Silva 2021 | 19 De Saa 2020 | 20 Subasa | 21 Timoshenko and Hauser | 22 Egger and Yu 2022 | 23 Wang et al. 2018 | 24 Poché 2017 | 25 Möller 2024.
Still unread in `untitled folder`: Proxona, Pinto, Goswami (demand and supply gap), mE5, MTEB, MMTEB, XLM-R, Libovický, Script Sensitivity, SinMix2Mono, transliteration ambiguity, BERTopic, Nielsen (JSD), Kullback-Leibler symmetrisation, TubeSpam.

---

## 26. Goswami, Mohapatra and Zhai (2019), Quantifying and Visualizing the Demand and Supply Gap from E-commerce Search Data using Topic Models

WWW '19 Companion (ACM), 6 pages; Walmart Labs data.

- **Problem.** Measure and visualise the gap between what customers search for (demand) and what the catalogue offers (supply) on an e-commerce site.
- **Data.** Six months of Walmart.com search queries and the product catalogue (titles, descriptions, attributes); click data for engagement. The data is proprietary.
- **Method.** LDA (R package `lda`, Gibbs sampling, 100 topics). Queries are too short, so queries are grouped by the item clicked and each group is a document; items use title + description. Supply and demand distributions over words are compared with a symmetrised Kullback-Leibler divergence (the formula as printed repeats D(ps, pd) in both terms; the second should be D(pd, ps)). Differential word clouds (weighted by query traffic and by item count), with words common to both removed, show excess demand and excess supply (for example excess demand for "jansport" bags).
- **Validation.** They remove 5 to 95 topics from the inventory at random and plot clicks against the divergence; clicks fall as the distance grows (Figure 4).
- **Limits.** The validation is a simulation: removing inventory mechanically reduces clicks, so it shows the metric moves when supply is cut, not that it measures real unmet demand; no correlation coefficient, confidence interval or held-out outcome is reported; one retailer; the topic count is fixed at 100 with no sensitivity check; no human check that the "excess demand" words are real opportunities.
- **Why it matters for us.** It is the closest published form of our demand-minus-supply idea. Differences: their demand is an explicit intent signal (search queries), while comments mix opinion, reactions and a small number of requests; so our demand layer needs a filter (our meaningful-comment and request detection). Our choice of Jensen-Shannon divergence (bounded, finite when a topic has zero supply) is a defensible change from the symmetrised KL used here.
- **Use.** Cite as precedent for demand-vs-supply topic comparison and for word-cloud-style gap visualisation; do not borrow its validation. For our own, add a real outside check and a topic-count sensitivity analysis.

## 27. Choi, Kang, Choi, Lee and Kim (2025), Proxona: Supporting Creators' Sensemaking and Ideation with LLM-Powered Audience Personas

CHI '25 (ACM), KAIST / Cornell / UT Austin. 32 pages. Read: main text, technical evaluation, user study, discussion, limitations and appendix tables.

- **Problem.** Creators have view counts and demographics but not the "why" behind their audience; comments carry it but are too many.
- **Formative study.** 13 YouTube creators (interviews, thematic analysis): analytics are quantitative; comments are often surface-level; translating insight into a plan is hard.
- **System.** Uses GPT-4 (gpt-4-1106-preview). Summarises each video's transcript and comments; derives channel-specific "dimensions" and "values" (for example Expertise: novice, expert); takes the 200 longest comments (plus the 3 longest per video), has GPT-4 label each comment with values, embeds comment + values with all-MiniLM-L6-v2, clusters with k-means (k from inertia), and then writes a persona per cluster. Creators chat with personas and ask for feedback on a storyline draft (retrieval-augmented chat over transcript summaries).
- **Technical evaluation.**
  - Dimensions and values: 3 creators rated 6 channels; relevance 3.68/5 (dimensions) and 3.6/5 (values); overlap flagged 6.67% and 7.62%.
  - Clustering: against a comment-only baseline, Proxona's clusters were judged better on "audience similarity" in 6.4 of 10 reference comments on average across 5 channels (Channel D only 5 of 10); the same clusters were also judged more similar in wording in 5.8 of 10.
  - Personas: 6 creators compared with a pure-LLM baseline on 7 channels; Proxona higher on completeness (4.06 vs 3.49), diversity (4.06 vs 3.40), serendipity (3.94 vs 3.06), multi-dimensionality (3.74 vs 3.26; Wilcoxon, significant), but rated less "like real people" (3.51 vs 3.89, not significant).
  - Hallucination in persona chat: 10 of 203 responses (4.93%), Cohen's kappa 0.804.
- **User study.** 11 Korean-language creators, same task twice (storyline for an unrelated product) with their usual tools ("Docs") first and Proxona second (not counterbalanced), 30 minutes cap; Proxona sessions used the full 30 minutes while Docs averaged 14.6. Self-reported 7-point ratings were higher with Proxona (for example understanding viewers 6.09 vs 4.73; storyline completeness 86.8 vs 73.0), most with p < .05 by Wilcoxon, n = 11. Participants valued discovering hidden segments; some felt overwhelmed by several personas; a few asked it for predictions (view counts), which the authors call undesirable.
- **Limits.** Outcomes are perceptions on a one-off task with a fixed order; no real-world outcome (views, engagement) and no test that the personas match the real audience; comments are a subset of viewers and the pipeline keeps only the longest comments, dropping short ones; the personas are LLM-generated and could reinforce creators' beliefs (the authors note LLMs tend to be agreeable); the embedding model is, as far as I know, an English model although the study was in Korean (the authors acknowledge weaker LLM performance outside English); cold start with few comments.
- **Use for us.**
  - The nearest published system to "comments to creator insight", so it is the main thing to position against: it produces simulated personas and measures usability, while we extract measurable signals (target, sentiment, demand) and validate extraction against human labels.
  - Supports our framing: creators lack the "why", comments hold it, and the output should be decision support that stays grounded in source comments.
  - Design cautions to copy: show source comments, avoid prediction claims, keep the creator in charge, and report limits on who comments.
- **Cite carefully.** Its evidence is self-reported on 11 creators; do not cite it as showing that personas improve content performance.

---

## Running list of papers read in full (27)

1 Demotte 2020 | 2 Abdullah 2018 | 3 Wijaya 2020 | 4 Qosim 2021 | 5 Dhanalakshmi 2024 | 6 Rathod 2024 | 7 Rahyadi 2023 | 8 Pradhan 2021 | 9 Dias 2018 | 10 Valpadasu 2023 | 11 Bhuiyan 2017 | 12 Yanto 2025 | 13 Makrynioti 2023 | 14 Shekhar 2021 | 15 Daryanto 2026 | 16 Jayasuriya 2021 | 17 Perera 2026 | 18 De Silva 2021 | 19 De Saa 2020 | 20 Subasa | 21 Timoshenko and Hauser | 22 Egger and Yu 2022 | 23 Wang et al. 2018 | 24 Poché 2017 | 25 Möller 2024 | 26 Goswami 2019 | 27 Proxona 2025.
Still unread in `untitled folder`: Pinto, mE5, MTEB, MMTEB, XLM-R, Libovický, Script Sensitivity, SinMix2Mono, transliteration ambiguity, BERTopic, Nielsen (JSD), Kullback-Leibler symmetrisation, TubeSpam.

---
## Added 16 Dec 2026 — stronger papers (text extracted and read by me; subagents could only get binary)

### 28. Severyn et al., ACL 2014, "Opinion Mining on YouTube"
- Data: 208 videos, ~35k comments, two product domains (tablets, cars). Each comment labelled for TYPE (product / video / off-topic-spam) and POLARITY (positive/negative/neutral; a comment can be both about video and product).
- Agreement: 5 annotators on 100 comments; Krippendorff alpha 60.6 (auto) and 72.1 (tablets) for sentiment; 64.1 and 79.3 for type. The rest labelled by ONE coder.
- Key idea: the same comment can be positive about the video and negative about the product; the TARGET changes the label. Closest classic precedent for "sentiment per target in YouTube comments".
- Limits: English, products only, no demand/request label, single coder for most data.
- Use: cite as precedent for target-dependent YouTube comment labelling and for reporting alpha on a sample.

### 29. Orbach et al., EMNLP 2021, YASO (targeted sentiment benchmark)
- 2,215 English sentences, many review domains; targets marked then sentiment (positive/negative/mixed/none) by 5-10 crowd annotators; 20 annotators for target phase, 45 for sentiment phase; Cohen's kappa in moderate range.
- Lesson: target-level sentiment is hard to agree on; they report agreement honestly and release data. Their label set (pos/neg/mixed/none) matches ours.
- Limits: English only, reviews, no demand label.
- Use: design template (mark target, then sentiment; multiple annotators; report kappa).

### 30. Patwa et al., SemEval-2020 Task 9 (SentiMix)
- Hinglish 20k and Spanglish 19k tweets; sentence-level pos/neg/neutral; ~60 annotators for Hinglish; inter-annotator agreement 55% for Hinglish (as reported); best F1 75.0 (Hinglish), 80.6 (Spanglish); BERT-like and ensembles dominated.
- Lesson: even a big shared task has modest agreement on code-mixed data; sentence-level only.
- Use: evidence that code-mixed labelling is noisy and that agreement must be reported; motivates our smaller but carefully validated set.

### 31. Senevirathna et al., ICAC 2025 (arXiv 2504.13545), Sinhala/English/code-mixed banking ABSA  <-- CLOSEST COMPETITOR
- Data: 13,000 comments (8,000 English, 5,000 Sinhala + code-mixed), scraped from YouTube by banking keywords; 5 aspects (Trust & Security, Digital Banking, Customer Support, Loans & Credit, Transactions & Payments); sentiment pos/neutral/negative per aspect; Cohen's kappa 0.82; classes "balanced".
- Models: BERT (English), XLM-R + lexicon correction (Sinhala/code-mixed); acc 88.4, F1 0.84; SHAP/LIME.
- My checks: single domain (banking); aspects are a fixed topic list, not named entities in the show; balanced classes mean the data was sampled/curated, not natural; no request/demand label; no cross-domain test; kappa on unstated sample.
- Limits (theirs): small annotated data, code-mixed handling.
- Use: MUST cite. Shows the nearest prior work is ABSA on Sinhala/code-mixed YouTube comments but in one domain, with generic aspects and no demand signal. Our difference: media-programme targets + demand signal + cross-programme-type evaluation.
- Also found (snippets only, not read): SalAngaBhava (Sinhala market ABSA), GeeSanBhava (Sinhala music-video comments, emotion), arXiv 2504.10679 (5,000 code-mixed YouTube comments, aspect classification).

### Also verified to exist (not read in full): Pontiki et al. SemEval-2014 Task 4 (S14-2004); Artstein & Poesio 2008 (J08-4004); Khanuja et al. GLUECoS ACL 2020; Bender & Friedman TACL 2018 data statements.
### Searches that found NO dataset of: per-contestant/judge/programme-element sentiment + demand signal on YouTube comments for TV programmes (any language). Still say "to the best of our knowledge" and repeat the search before submission.
