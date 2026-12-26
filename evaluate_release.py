import csv,json,numpy as np
from pathlib import Path
from scipy.optimize import linear_sum_assignment
def read(path):
    with open(path) as f:return list(csv.DictReader(f))
rows=read('release-audit.csv')
assert len(rows)==17782 and all(int(r['frame'])==i for i,r in enumerate(rows))
refs={int(r['frame']):int(r['visual_estimate']) for r in read('manual-comparison.csv')}
tp=pred=truth=0
for line in Path('concert-labels.txt').read_text().splitlines():
    i,counts,points=line.split('|')
    refs[int(i)]=sum(map(int,counts.split()))
    gt=[list(map(int,p.split(','))) for p in points.split()]
    det=[]
    for d in json.loads(Path('.venv/newframes/'+i+'.json').read_text()):
        if d['kind']!='person':continue
        x,y,r,b=d['box']
        u,v=(x+r)*800-640,(y+b)*450-600
        if 0<=u<320 and 0<=v<300:det.append([u,v])
    pred+=len(det);truth+=len(gt)
    if det and gt:
        cost=np.linalg.norm(np.array(gt)[:,None]-np.array(det)[None],axis=-1)
        a,b=linear_sum_assignment(np.where(cost<=24,cost,10000))
        tp+=int((cost[a,b]<=24).sum())
print('points',tp,pred,truth,'precision recall',tp/pred,tp/truth)
with open('release-comparison.csv','w',newline='') as f:
    w=csv.writer(f);w.writerow(['frame','manual','tracked','stabilized','density'])
    for i,n in sorted(refs.items()):w.writerow([i,n,rows[i]['people'],rows[i]['occupancy'],rows[i]['density_estimate']])
for key in ['people','occupancy']:
    a=np.array([int(r[key]) for r in rows if r['method']=='detect'])
    print(key,len(a),'peak',a.max(),'avg',a.mean(),'change',abs(np.diff(a)).mean(),'jumps',sum(abs(np.diff(a))>=20),'MAE',np.mean([abs(int(rows[i][key])-n) for i,n in refs.items()]))
