import json, datetime as dt, statistics as st, math, sys
from config import YEAR, FIRST, RAW, DATA, SCREEN_DATE
sys.argv=['x','x']
exec(open('bt.py').read())
from ind import ind
from zh import ZH
HLA=json.load(open(f'{DATA}/hl.json'))
P=json.load(open(f'{RAW}/px.json'))
J=json.load(open(f'{RAW}/prep.json'))['rows']
FUND=json.load(open(f'{RAW}/fund.json'))['F']
def last_px(t):
    x=P.get(t) or {}
    for i in range(len(x.get('ts') or [])-1,-1,-1):
        c=x['c'][i]; a=x['a'][i] if x['a'] else None
        if c and a: return c,a,dt.datetime.fromtimestamp(x['ts'][i],dt.UTC).date()
    return None
CFGU={'roe_min':12,'roe_years':5,'shy_min':4,'rev_min':5}
def flags(x):
    f=[x['roe'] is not None and x['roe']>=12, x['shy']>=4, x['rg'] is not None and x['rg']>=5]
    return f
Y=YEAR; out=[]; lastd=None
for x in M[Y]:
    cik=x['c']; r=J[str(Y)][cik]; f=flags(x); ok=all(f)
    lp=last_px(x['t']); a0=adj(x['t'],YEAR,4)
    if lp and (lastd is None or lp[2]>lastd): lastd=lp[2]
    fy=[]
    for k,y in enumerate(range(Y-5,Y)):
        q=FUND[cik].get(str(y)); fy.append({'y':(q or {}).get('end','')[:7],'v':r['roes'][k]})
    s=SIC.get(cik,[None,''])
    o=dict(c=x['t'],n=r['n'],zh=ZH.get(x['t'],(None,None))[0],hl=ZH.get(x['t'],(None,None))[1] or HLA.get(x['t']),
        i=ind(s[0]),sic=s[1],p=round(lp[0],2) if lp else None,p0=None,
        ret=round((lp[1]/a0-1)*100,1) if lp and a0 else None,
        rm=round(x['roe'],3) if x['roe'] is not None else None,shy=round(x['shy'],4),y=round(x['dy'],2),
        rg=round(x['rg'],3) if x['rg'] is not None else None,db=round(x['db'],1) if x['db'] is not None else None,
        pb=round(x['pb'],2) if x['pb']<99 else None,mcap=round(r['mcap']/1e9,1),
        f=''.join('1' if b else '0' for b in f),k=sum(f),ok=ok,roe_hist=fy,cik=cik,
        div=round(r['div']/1e6),bb=round(r['bb']/1e6),rev=round((r['rev'] or 0)/1e6),rev0=round((r['rev0'] or 0)/1e6),fy_end=FUND[cik][str(Y-1)]['end'])
    p0=PX_APR=RET.get(x['t'],{}).get(f'{YEAR}-04')
    # raw price at 4/30: use monthly close
    xx=P.get(x['t'])
    for i,ts in enumerate(xx.get('ts') or []):
        d=dt.datetime.fromtimestamp(ts,dt.UTC).date()
        if (d.year,d.month)==(YEAR,4): o['p0']=round(xx['c'][i],2)
    out.append(o)
# history of picks
f=lambda x: x['roe'] is not None and x['roe']>=12 and x['shy']>=4 and x['rg'] is not None and x['rg']>=5
hist={}
for y in range(FIRST,YEAR+1):
    Pk=[x for x in M[y] if f(x)]
    hist[y]=dict(n=len(Pk),ret=sum(x['ret'] for x in Pk)/len(Pk)*min(1,len(Pk)/10)-COST*min(1,len(Pk)/10) if Pk else 0,
        spy=B['SPY'][y],picks=[[x['t'],J[str(y)][x['c']]['n'],round(x['ret']*100,1)] for x in sorted(Pk,key=lambda x:-x['ret'])])
meta=dict(screen_date=SCREEN_DATE,price_date=str(lastd),n=len(out),n_ok=sum(o['ok'] for o in out),config=CFGU,
  backtest=dict(years={str(y):[round(hist[y]['ret']*100,1),round(hist[y]['spy']*100,1),hist[y]['n']] for y in hist}))
json.dump(dict(meta=meta,stocks=out),open(f'{RAW}/us_index.json','w'),ensure_ascii=False,separators=(',',':'))
json.dump({str(k):v for k,v in hist.items()},open(f'{RAW}/us_hist.json','w'),ensure_ascii=False)
print(meta['n'],meta['n_ok'],meta['price_date'])
for y in hist: print(y,hist[y]['n'],round(hist[y]['ret']*100,1),round(hist[y]['spy']*100,1))
