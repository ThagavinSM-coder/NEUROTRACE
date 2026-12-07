import numpy as np
import pandas as pd
from collections import defaultdict, deque
from sklearn.ensemble import GradientBoostingClassifier, IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import average_precision_score, roc_auc_score, precision_score, recall_score, f1_score
from xgboost import XGBClassifier

FEATURES=['amount','hour','amount_ratio','new_device','new_location','new_recipient','last_hour','history_count','code_distance','code_mean_distance','code_min_distance','code_long_distance']
ALPHABET='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'

def generate(n=20000, seed=42):
    r=np.random.default_rng(seed); profiles=[(r.uniform(300,6000),r.integers(8,21),r.integers(0,8),r.integers(0,8)) for _ in range(800)]
    rows=[]
    for i in range(n):
        a=int(r.integers(800)); base,h,d,l=profiles[a]; fraud=int(r.random()<.02)
        unusual=r.random()<(.75 if fraud else .10)
        scenario=int(r.integers(5)) if unusual else -1
        amount=round(float(base*r.lognormal(1.2 if scenario in (0,4) else 0,.65)),2)
        hour=int((h+r.normal(0,6 if scenario in (1,4) else 2))%24)
        device=int(r.integers(8)) if scenario in (2,4) and r.random()<.75 else int(d)
        location=int(r.integers(8)) if scenario in (2,4) and r.random()<.65 else int(l)
        recipient=int(r.integers(30)) if scenario in (3,4) else int(r.integers(5))
        rows.append(dict(account=f'ACC{a:04}', timestamp=pd.Timestamp('2025-01-01')+pd.Timedelta(days=i//480,hours=hour,seconds=(i%480)*7),amount=amount,hour=hour,device=device,location=location,recipient=recipient,is_fraud=fraud))
    return pd.DataFrame(rows)

def encode(row, ratio, velocity):
    # Quantized behavioural values, not a cryptographic hash or label encoding.
    vals=[min(35,int(np.log1p(row.amount)*3)),min(35,int(ratio*4)),row.hour//3,row.device,row.location,row.recipient//3,min(35,velocity),row.recipient%3]
    return ''.join(ALPHABET[int(v)] for v in vals)

def features(raw):
    history=defaultdict(lambda:dict(n=0,total=0,devices=set(),locations=set(),recipients=set(),times=deque(),codes=deque(maxlen=50)))
    out=[]
    for i,row in enumerate(raw.sort_values('timestamp',kind='stable').itertuples(index=False)):
        h=history[row.account]; n=h['n']; ratio=row.amount/(h['total']/n) if n and h['total'] else 1.
        while h['times'] and row.timestamp-h['times'][0]>pd.Timedelta(hours=1): h['times'].popleft()
        code=encode(row,ratio,len(h['times'])); distances=[sum(a!=b for a,b in zip(code,c))/8 for c in h['codes']]
        out.append(dict(**row._asdict(),reference='TXN'+code+np.base_repr(i,36).zfill(4),amount_ratio=ratio,new_device=int(n>0 and row.device not in h['devices']),new_location=int(n>0 and row.location not in h['locations']),new_recipient=int(n>0 and row.recipient not in h['recipients']),last_hour=len(h['times']),history_count=n,code_distance=distances[-1] if distances else 0.,code_mean_distance=np.mean(distances[-10:]) if distances else 0.,code_min_distance=min(distances) if distances else 0.,code_long_distance=np.mean(distances) if distances else 0.,previous_code=h['codes'][-1] if distances else None))
        h['n']+=1; h['total']+=row.amount; h['devices'].add(row.device); h['locations'].add(row.location); h['recipients'].add(row.recipient); h['times'].append(row.timestamp); h['codes'].append(code)
    return pd.DataFrame(out)

class RuleFit:
    """RuleFit-style tree-path rules plus scaled linear terms, L1 logistic fit."""
    def fit(self,X,y):
        self.trees=GradientBoostingClassifier(n_estimators=45,max_depth=2,random_state=42).fit(X,y); self.rules=[]
        for estimator in self.trees.estimators_.ravel():
            t=estimator.tree_
            def walk(node,path):
                if t.children_left[node]==-1:
                    if path: self.rules.append(tuple(path))
                    return
                j=t.feature[node]; v=t.threshold[node]; walk(t.children_left[node],path+[(j,v,False)]); walk(t.children_right[node],path+[(j,v,True)])
            walk(0,[])
        self.rules=list(dict.fromkeys(self.rules)); self.scaler=StandardScaler().fit(X); self.model=LogisticRegression(l1_ratio=1.0,solver='liblinear',C=.2,max_iter=1000).fit(self.transform(X),y); return self
    def transform(self,X):
        a=np.asarray(X); rules=[np.logical_and.reduce([a[:,j]>v if gt else a[:,j]<=v for j,v,gt in rule]) for rule in self.rules]; return np.column_stack([self.scaler.transform(X),*rules])
    def predict_proba(self,X): return self.model.predict_proba(self.transform(X))[:,1]
    def explain(self,X):
        z=self.transform(X)[0]; coef=self.model.coef_[0]; terms=[]
        for i,rule in enumerate(self.rules):
            k=len(FEATURES)+i
            if z[k] and coef[k]>0: terms.append((float(coef[k]),' AND '.join(f'{FEATURES[j]} {">" if gt else "≤"} {v:.2f}' for j,v,gt in rule)))
        return [s for _,s in sorted(terms,reverse=True)[:3]] or ['No positive active rule; linear terms may contribute.']

def train(n=50000, raw=None):
    from sklearn.metrics import confusion_matrix
    df=features(generate(n) if raw is None else raw); n=len(df); a=int(n*.7); b=int(n*.85)
    tr,va,te=df.iloc[:a],df.iloc[a:b],df.iloc[b:].copy()
    y=tr.is_fraud
    def evaluate(score, threshold):
        flag=score>=threshold
        return dict(roc_auc=float(roc_auc_score(te.is_fraud,score)),pr_auc=float(average_precision_score(te.is_fraud,score)),precision=float(precision_score(te.is_fraud,flag,zero_division=0)),recall=float(recall_score(te.is_fraud,flag,zero_division=0)),f1=float(f1_score(te.is_fraud,flag,zero_division=0)),threshold=float(threshold),confusion=confusion_matrix(te.is_fraud,flag,labels=[0,1]).tolist())
    def choose(v):
        return max(np.unique(np.quantile(v,np.linspace(0,1,150))),key=lambda t:f1_score(va.is_fraud,v>=t,zero_division=0))
    comparison={}
    for name,cols in [('Conventional',[c for c in FEATURES if not c.startswith('code_')]),('Code only',[c for c in FEATURES if c.startswith('code_')]),('Hybrid features',FEATURES)]:
        print('Training benchmark:',name,flush=True)
        model=XGBClassifier(n_estimators=100,max_depth=4,n_jobs=2,eval_metric='logloss',random_state=42).fit(tr[cols],y)
        v=model.predict_proba(va[cols])[:,1]; score=model.predict_proba(te[cols])[:,1]
        comparison[name]=evaluate(score,choose(v))
    xgb=model
    print('Training RuleFit and Isolation Forest...',flush=True)
    X=tr[FEATURES]; rf=RuleFit().fit(X,y)
    iso=IsolationForest(n_estimators=70,random_state=42,n_jobs=2).fit(X[y==0]); ref=np.sort(-iso.score_samples(X[y==0]))
    def predict(frame):
        x=frame[FEATURES]; return np.array([rf.predict_proba(x),xgb.predict_proba(x)[:,1],np.searchsorted(ref,-iso.score_samples(x))/len(ref)])
    v=predict(va); t=predict(te)
    candidates=[]
    for w in [(1,0,0),(0,1,0),(.5,.5,0),(.7,.3,0),(.3,.7,0),(.45,.45,.1),(.4,.4,.2)]:
        score=np.array(w)@v; threshold=choose(score); candidates.append((f1_score(va.is_fraud,score>=threshold,zero_division=0),w,threshold))
    _,w,threshold=max(candidates,key=lambda x:x[0]); score=np.array(w)@t
    te['rulefit'],te['xgboost'],te['anomaly']=t; te['score']=score; te['flag']=score>=threshold
    metrics=evaluate(score,threshold); metrics.update(train=a,validation=b-a,test=n-b,weights=list(w),comparison=comparison)
    rf.live_predict = predict
    return df,te,rf,metrics
