"""Run from TENSYMP after benchmark.py with compare10 on PYTHONPATH."""
from shared import *
import gc, random, time, torch, setfit, transformers, sentence_transformers
from sentence_transformers import SentenceTransformer
from datasets import Dataset
from sklearn.preprocessing import StandardScaler, Normalizer
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LogisticRegression
from setfit import Trainer,TrainingArguments,SetFitModel
root=Path(__file__).parent
path=Path.home()/'.cache/huggingface/hub/models--intfloat--multilingual-e5-small/snapshots/614241f622f53c4eeff9890bdc4f31cfecc418b3'
torch.set_num_threads(4)
print(setfit.__version__,torch.__version__,transformers.__version__,sentence_transformers.__version__)
texts=['query: '+r['text'] for r in rows]
def head():
 return make_pipeline(StandardScaler(with_std=False),Normalizer(),LogisticRegression(class_weight='balanced',solver='liblinear',random_state=17,max_iter=1000))
def batch(ids):
 return [texts[i] for i in ids]
def trainfold(f,tr,te):
 random.seed(17);np.random.seed(17);torch.manual_seed(17)
 rng=np.random.default_rng(17)
 few=np.concatenate([rng.choice(tr[d[tr]==k],32,replace=False) for k in (0,1)])
 assert not set(te)&set(few)
 data=Dataset.from_dict({'text':batch(few),'label':d[few].tolist()})
 body=SentenceTransformer(str(path),device='cpu',local_files_only=True)
 body.max_seq_length=128
 body[0].auto_model.embeddings.requires_grad_(False)
 model=SetFitModel(model_body=body,model_head=head(),normalize_embeddings=True)
 args=TrainingArguments(output_dir=str(root/'tmp'),batch_size=16,num_epochs=1,num_iterations=5,body_learning_rate=2e-5,save_strategy='no',report_to='none',seed=17,logging_steps=10,show_progress_bar=False)
 trainer=Trainer(model=model,args=args,train_dataset=data)
 print('training',f,len(tr),len(te),len(few),flush=True)
 trainer.train()
 steps=trainer.st_trainer.state.global_step
 assert steps==40,steps
 evalX=body.encode(batch(te),normalize_embeddings=True,show_progress_bar=False)
 small=model.model_head.decision_function(evalX)
 model.model_head=head()
 model.fit(batch(tr),d[tr].tolist(),num_epochs=1)
 full=model.model_head.decision_function(evalX)
 assert np.isfinite([small,full]).all()
 print('finished',f,steps,flush=True)
 return small,full
start=time.time()
for j,(tr,te) in enumerate(splits):
 file=root/f'fold{j}_PRIVATE.npz'
 if not file.exists():
  small,full=trainfold(j,tr,te)
  np.savez(file,te=te,small=small,full=full,labels=d[te])
  gc.collect()
 print('elapsed',int(time.time()-start))
