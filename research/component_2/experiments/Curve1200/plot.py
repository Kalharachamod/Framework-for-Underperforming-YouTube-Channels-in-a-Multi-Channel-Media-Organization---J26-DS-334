import json
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
r=json.load(open('metrics.json'))
x=[405,802,1000,1100,1200]
fig,axes=plt.subplots(1,3,figsize=(16,5.3))
fig.subplots_adjust(left=.055,right=.98,top=.72,bottom=.26,wspace=.27)
fig.text(.055,.9,'Audience feedback   /   Learning curves',fontsize=21,weight='bold',color='#162941')
fig.text(.055,.82,'Five fixed video folds   •   811 evaluation comments   •   241 videos   •   F1 scores on a common scale',fontsize=12,color='#48586b')
for ax,(name,key,title,color) in zip(axes,[('demand Hybrid','F1','Demand F1','#057d72'),('pairs Weighted context','F1','Pair micro-F1','#315bc0'),('pairs Weighted context','macro','Pair macro-F1','#934689')]):
 y=[r['grouped']['models'][name][str(i)][key] for i in x]
 ax.set_title(title,loc='left',weight='bold',pad=12,color=color)
 ax.set(ylim=(0,.64),xlim=(345,1280),xticks=x,yticks=[0,.2,.4,.6])
 ax.tick_params(length=0,pad=7,colors='#415770')
 ax.spines[:].set_visible(False)
 ax.grid(axis='y',color='#e2e9f2')
 ax.plot(x,y,'o-',color=color,lw=2.5,ms=7)
 for i,j in zip(x,y):ax.annotate(f'{j:.3f}',(i,j),xytext=(0,-19 if i==1100 else 10),textcoords='offset points',ha='center',color=color,weight='bold')
fig.text(.055,.13,'X-axis = completed annotations. Training pools before folds (one unclear demand excluded at 1,200): 330, 651, 811, 887 and 967 comments.',fontsize=11)
fig.text(.055,.06,'Demand uses character TF-IDF + E5. Target–sentiment pairs use weighted context SVMs. Audit rows excluded.',fontsize=11,color='#48586b')
fig.savefig('LearningCurve.png',dpi=145)
