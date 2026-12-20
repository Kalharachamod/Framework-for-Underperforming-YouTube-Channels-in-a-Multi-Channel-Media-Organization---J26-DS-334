import json,statistics
r=json.load(open('followup.json'))
print('''# Programme feedback · follow-up experiments

Fixed snapshot of 1,000 researcher annotations. AI advice on selected ambiguous cases was discussed during annotation. No AI pilot labels entered these models. 43 audit records excluded. Both evaluations are exploratory and reuse earlier development data. The original, weighted and hybrid demand reference scores were reproduced before comparison.

## Findings

Separating target identification and pooling sentiment evidence across targets recovered more multi-target rows but introduced extra targets. The blended method improved grouped pair micro-F1 slightly while losing ground on development. Keep the original comparator. For demand, the two-stage logistic gate caught more requests at the cost of extra false positives. No method correctly classified a change preference. Review label boundaries before adding targeted training examples.

## Design

Five grouped folds on 811 training records (241 videos) and one development split of 146 records (49 videos). Exclude matching videos and normalized text from each training fold. Pair scores use micro-F1 and macro-F1 over observed pairs. Multi hits count rows with multiple distinct targets on both sides, regardless of identities. Multi exact requires every pair correct. Invalid counts include conflicting sentiments or unspecified plus another target.

Original uses E5 plus programme SVM. Weighted uses balanced pair SVMs with character features, E5, title and programme. Constrained enforces one sentiment per target and exclusive unspecified. Separate uses balanced target SVMs and one shared sentiment SVM using target identity and comment features. Count gate limits output to one or two targets based on binary logistic regression. Blended adds joint pair and shared sentiment margins without calibration.

Demand uses character TF-IDF and E5. Single stage directly predicts four classes. Two stage first detects demand then predicts subtype with logistic regression on positive training rows. SVM replaces only the binary gate. No unclear examples were available. Subtype F1 includes misses by the gate.''')
for k,n in [('grouped','Grouped cross-validation'),('dev','Development')]:
 print('\n## '+n+'\n\n| Approach | Target F1 | Pair micro | Pair macro | Exact | Multi hits | False multi | Multi exact | Invalid |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|')
 for name,x in r[k].items():
  if 'target' in x:print(f"| {name} | {x['target']:.3f} | {x['F1']:.3f} | {x['macro']:.3f} | {x['exact']} | {x['multiHits']} | {x['multiPred']-x['multiHits']} | {x['multiExact']} | {x['conflict']} |")
 print('\n| Approach | Binary F1 | Hits | False alarms | Missed | Explicit F1 | Implicit F1 | Change F1 |\n|---|---:|---:|---:|---:|---:|---:|---:|')
 for name,x in r[k].items():
  if 'tp' in x:print(f"| {name} | {x['F1']:.3f} | {x['tp']} | {x['fp']} | {x['fn']} | "+' | '.join(f'{v:.3f}' for v in x['per_class'][1:])+' |')
print('''
## Retrospective active learning

30 seeded draws of 200 initial training comments. Rank the remaining 611 by balanced logistic regression and reveal 100 labels. Features use the entire unlabelled training text pool. Refit on 300 labels and score the same development set with 11 positives. Mixed takes 50 likely then 50 uncertain. Half random uses 50 likely and 50 random. This simulation measures yield on an existing pool, not independent replications or future accuracy.

| Policy | Mean demands per 100 | Range | Mean dev F1 |
|---|---:|---:|---:|''')
for k,v in json.load(open('acquisition.json')).items():
 n,f,*_=zip(*v)
 print(f'| {k} | {statistics.mean(n):.1f} | {min(n)}–{max(n)} | {statistics.mean(f):.3f} |')
print('''
Likely selection found roughly three times as many demand examples as random selection. The small mean F1 difference does not establish a reliable improvement. Keep any enrichment separate from prevalence estimates and held-out samples.

Run followup.py and acquisition.py from Pilot1000 with the local absa_2k_v1 directory argument, then run followup_report.py. Confusion matrix order in followup.json is no demand, explicit, implicit, change. Rows are true labels.''')
