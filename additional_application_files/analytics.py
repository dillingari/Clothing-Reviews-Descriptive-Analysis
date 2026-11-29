"""Shared deterministic calculations used by the app and exported analysis."""
from __future__ import annotations
import math
import pandas as pd
AGE_ORDER=['Under 30','30–39','40–49','50–59','60+']
SCENARIOS=['Baseline','Remove matching extras','Exclude ages 80+','Exclude Clothing ID 1119']

def validate(d):
    required=['Clothing ID','Age','Rating','Recommended IND','Department Name','Class Name','Low Rating','Age Group']
    if not set(required)<=set(d): raise ValueError('Required columns are missing.')
    if not d.Rating.isin([1,2,3,4,5]).all(): raise ValueError('Ratings must be 1–5.')
    if not d['Recommended IND'].isin([0,1]).all(): raise ValueError('Recommendations must be 0 or 1.')
    if d[['Department Name','Class Name','Age','Age Group']].isna().any().any(): raise ValueError('Required grouping fields contain missing values.')
    low=d['Low Rating'].astype(str).str.lower().map({'true':True,'false':False,'1':True,'0':False})
    if not low.eq(d.Rating.isin([1,2])).all(): raise ValueError('Low-rating flags do not match ratings.')
    age=pd.cut(d.Age,[0,30,40,50,60,float('inf')],right=False,labels=AGE_ORDER).astype(str)
    if not age.eq(d['Age Group']).all(): raise ValueError('Age-group boundaries do not match.')
    return True

def scenario(d,name):
    if name=='Remove matching extras': return d.drop_duplicates().copy()
    if name=='Exclude ages 80+': return d[d.Age<80].copy()
    if name=='Exclude Clothing ID 1119': return d[d['Clothing ID']!=1119].copy()
    return d.copy()

def select(d,departments,classes,ages):
    return d[d['Department Name'].isin(departments)&d['Class Name'].isin(classes)&d['Age Group'].isin(ages)].copy()

def wilson(k,n):
    if n==0:return float('nan'),float('nan')
    z=1.959963984540054;p=k/n;den=1+z*z/n
    mid=(p+z*z/(2*n))/den;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return max(0,mid-h)*100,min(1,mid+h)*100

def summarize(d,groups,min_n=30):
    cols=list(groups)+['Reviews','Valid ratings','Low count','Low %','Low lower','Low upper','Valid recommendations','Recommended count','Rec %','Rec lower','Rec upper','Eligible','Precision note']
    rows=[]
    for keys,g in d.groupby(groups,observed=True,dropna=False):
        if not isinstance(keys,tuple):keys=(keys,)
        row=dict(zip(groups,keys)); n=int(g.Rating.isin([1,2,3,4,5]).sum());k=int(g.Rating.isin([1,2]).sum());m=int(g['Recommended IND'].isin([0,1]).sum());j=int(g['Recommended IND'].eq(1).sum());lo,hi=wilson(k,n);rl,ru=wilson(j,m)
        row.update({'Reviews':len(g),'Valid ratings':n,'Low count':k,'Low %':100*k/n if n else float('nan'),'Low lower':lo,'Low upper':hi,'Valid recommendations':m,'Recommended count':j,'Rec %':100*j/m if m else float('nan'),'Rec lower':rl,'Rec upper':ru,'Eligible':min(n,m)>=min_n,'Precision note':'Very small group' if min(n,m)<min_n else ('Wide interval: interpret cautiously' if max(hi-lo,ru-rl)>10 else 'Inspect interval and coverage')});rows.append(row)
    return pd.DataFrame(rows,columns=cols)

def sensitivity(d,groups):
    base=summarize(d,groups).set_index(groups);out=[]
    for s in SCENARIOS[1:]:
        x=summarize(scenario(d,s),groups).set_index(groups)
        common=base.index.intersection(x.index)
        a=base.loc[common];b=x.loc[common]
        out.append({'Scenario':s,'Rows retained':len(scenario(d,s)),'Max absolute low-rate change (pp)':float((a['Low %']-b['Low %']).abs().max()),'Max absolute recommendation change (pp)':float((a['Rec %']-b['Rec %']).abs().max()),'Groups absent after exclusion':len(base.index.difference(x.index))})
    return pd.DataFrame(out)

def evidence(d,filters,level,min_n):
    groups=['Department Name'] if level=='Department' else ['Department Name','Class Name']
    a=summarize(d,groups,min_n);b=summarize(d,groups+['Age Group'],min_n)
    keep=groups+['Reviews','Low count','Low %','Low lower','Low upper','Recommended count','Rec %','Rec lower','Rec upper','Eligible','Precision note']
    return {'filters':filters,'definitions':{'unit':'one review, not one unique customer','low':'100 * count rated 1 or 2 / valid ratings','recommendation':'100 * count recommended / valid recommendations','interval':'approximate 95% Wilson interval assuming independent binomial reviews'},'current_review_count':len(d),'category_results':a[keep].round(2).to_dict('records'),'age_results':b[keep[:len(groups)]+['Age Group']+keep[len(groups):]].round(2).to_dict('records'),'limits':['One anonymous women\'s clothing retailer; voluntary reviews; no dates, sales or profit.','Intervals do not correct product/customer dependence, selection bias or multiple comparisons.','Trend has a smaller baseline group (119 reviews); use current filtered n and intervals.','Below-threshold cells are exploratory; passing the threshold does not ensure reliability.']}
