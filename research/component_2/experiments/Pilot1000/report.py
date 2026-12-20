import json
s=json.load(open('metrics.json'))
print('''# Programme feedback at 1,000 manual annotations

The 1,000 saved records include 45 explicit requests, 25 implicit requests, 13 change preferences and 917 comments without demand. The first three categories count as demand. These are researcher annotations, with AI discussion of some ambiguous cases. No AI pilot labels were used for training or scoring.

## Findings

Character TF-IDF plus multilingual E5 led binary demand F1 at the latest checkpoint in both comparisons. The 802 to 1,000 gain was small in grouped cross-validation and zero on the development split. Programme metadata alone predicts many common pairs. The strongest pair model changes between splits, and rare combinations remain difficult.

## Comparison design

The original 405 labels matched the archived snapshot. The 802 checkpoint was reconstructed by latest save time for each completed record and matches its recorded counts. Edits can affect that ordering. Each checkpoint uses only its training partition. All 43 audit records stay out of these runs. Earlier pilots used different partitions, so their scores are not directly comparable. Audit designation alone does not guarantee historical independence.

Every evaluation fold excludes matching video IDs and normalized comment text from fitting. Frozen multilingual E5 features are centred on each training fold. Hybrid combines character TF-IDF and E5. Context adds programme and video title. Demand uses balanced logistic regression. Pair models use one linear SVM per observed pair, retaining nonnegative margins and at least the best pair. Weighted context uses balanced class weights. Multiple predictions can conflict, so these are raw model scores. Pair macro-F1 covers combinations observed in that evaluation set. Target micro-F1 ignores sentiment.

Intervals below show 95% paired percentile ranges for the change from 802 to 1,000 using 5,000 resamples of videos with fixed predictions. They omit training variation and model selection. Results are exploratory.''')
for part in ('grouped','dev'):
 a=s[part]
 print('\n##', 'Five-fold video-grouped cross-validation' if part=='grouped' else 'Fixed development videos')
 print(f"\n{a['n']} comments from {a['videos']} videos, {a['positive']} demand comments, {a['multi']} multi-target comments and {a['active']} observed pairs. Training counts by fold follow.\n")
 for n in ['405','802','1000']:print('-',n,'annotations →',', '.join(map(str,a[n])))
 print('\n| Model | F1 at 405 | F1 at 802 | F1 at 1,000 | Change interval |\n|---|---:|---:|---:|---:|')
 for k,m in a['models'].items():
  l,h=a['delta'][k]['802']
  print('|',k,'|',' | '.join(f"{v['F1']:.3f}" for v in m.values()),f'| {l:+.3f} to {h:+.3f} |')
 print('\nDemand rows use positive-class F1. Pair rows use micro-F1.\n\n| Model at 1,000 | Target micro | Pair macro | Exact comments | Predicted multi |\n|---|---:|---:|---:|---:|')
 for k,m in a['models'].items():
  v=m['1000']
  if 'target' in v:print(f"| {k} | {v['target']:.3f} | {v['macro']:.3f} | {v['exact']} | {v['multi']} |")
 v=a['models']['demand Hybrid']['1000']
 print(f"\nHybrid demand screening found {v['tp']} requests, missed {v['fn']} and raised {v['fp']} false alarms. Precision {v['precision']:.3f}, recall {v['recall']:.3f}.")
print('\nReproduce from Pilot1000 with run.py and the local absa_2k_v1 directory, followed by report.py. Keep private snapshots local. scikit-learn',s['sklearn'])
