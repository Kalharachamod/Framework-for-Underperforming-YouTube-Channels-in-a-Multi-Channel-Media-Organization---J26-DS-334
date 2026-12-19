import json,statistics as st
from pathlib import Path
r=json.loads(Path('setfit_demand.json').read_text())
assert len(r)==10 and all(sum(v[k] for k in ('tp','tn','fp','fn'))==299 for v in r.values())
lines=['# Can 64 examples teach E5 to spot audience demand?','',
'Exploratory development experiment with AI labels only. All three runs use the same 299 non-ambiguous development comments (25 positive). The original 100 audit comments and all human labels stay outside the experiment. Training and development share no videos or normalized comment texts. Two training and one development item marked unclear were excluded.','',
'Explicit requests, implicit requests and preferences for change count as demand. There are 158 positives among 1,598 eligible training comments. No subtype prediction or sentiment classification is scored here.','',
'## Mean performance','',
'| Method | Precision | Recall | Demand F1 | F1 range | Macro F1 | Average precision |','|---|---:|---:|---:|---:|---:|---:|']
seeds=[17,42,73]
for key,name in [('frozen-32','Frozen E5, 64'),('setfit-32','SetFit-style E5, 64'),('frozen-full','Frozen E5, 1,598'),('setfit-full-head','Adapt on 64, fit head on 1,598')]:
 rows=[r[key]] if key in r else [r[f'{key}-{s}'] for s in seeds]
 def avg(k):return st.mean(x[k] for x in rows)
 f=[x['F1'] for x in rows]
 lines.append(f"| {name} | {avg('precision'):.3f} | {avg('recall'):.3f} | {avg('F1'):.3f} | {min(f):.3f}–{max(f):.3f} | {avg('macro'):.3f} | {avg('AP'):.3f} |")
lines+=['','The earlier character TF-IDF + E5 baseline trained on 1,598 scored 0.551 demand F1 (19 hits, 25 false positives). Only compare scores from this binary task. Ranges show variability across samples and training seeds, not confidence intervals.','',
'## Counts per run','','| Run | Hits | False alarms | Missed | Correct negatives | Demand F1 |','|---|---:|---:|---:|---:|---:|']
for key,v in r.items():lines.append(f"| {key} | {v['tp']} | {v['fp']} | {v['fn']} | {v['tn']} | {v['F1']:.3f} |")
lines+=['','## Reproduction','',
'Run setfit_demand.py with the absa_2k_v1 directory, then report_setfit.py from ContextPilot2000. PyTorch 2.14.1, Transformers 5.20.1, scikit-learn 1.9.1. Uses private local pilot inputs.','',
'Local implementation of the [SetFit approach](https://arxiv.org/abs/2209.11055) with multilingual E5-small, comment only, query prefix, 128 tokens. Each seed draws 32 training comments per class without replacement. Frozen and adapted heads use identical samples for the 64-example comparison. For each anchor, sample five same-class and five opposite-class pairs with replacement, excluding self. Train transformer blocks with frozen input embeddings, cosine MSE, 40 batches of 16 pairs, AdamW 2e-5. Use normalized mean pooling, training-centred and normalized features, balanced logistic regression and default decision threshold. The larger head uses all eligible training rows after adapting on 64. No official SetFit package or external inference service used.','',
'The repeated development comparisons and small positive count limit generalization. Confirm with human labels and previously unseen videos before deployment.']
Path('SetFitDemand.md').write_text('\n'.join(lines)+'\n')
print('\n'.join(lines[8:14]))
