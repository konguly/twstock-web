import json, datetime as dt
from config import YEAR, FIRST, RAW
J=json.load(open(f'{RAW}/fund.json')); F=J['F']; FL=J['float']
t=json.load(open(f'{RAW}/us_tickers.json')); tk={}
for cik,name,tic,ex in t['data']: tk.setdefault(str(cik),[]).append(tic)
D=lambda s: dt.date.fromisoformat(s)
def rec(cik,Y):
    r=F.get(cik,{}).get(str(Y-1))
    if not r: return None
    e=D(r['end'])
    if not (dt.date(Y-1,3,1)<=e<=dt.date(Y,2,15)): return None
    return r
def flt(cik,e):
    best=None
    for s,v in FL.get(cik,{}).items():
        sd=D(s)
        if sd<=e and (e-sd).days<=400 and (best is None or sd>best[0]): best=(sd,v)
    if best: return best[1]
    # 找不到 400 天內的 public float 時，放寬到 800 天（只用來排名）
    for s,v in FL.get(cik,{}).items():
        sd=D(s)
        if sd<=e and (e-sd).days<=800 and (best is None or sd>best[0]): best=(sd,v)
    return best[1] if best else None
U={}
for Y in range(FIRST,YEAR+1):
    c=[]
    for cik in F:
        r=rec(cik,Y)
        if not r or r.get('eq') is None or r.get('ni') is None: continue
        f=flt(cik,D(r['end']))
        if f and f<5e13: c.append((f,cik))
    c.sort(reverse=True); top=[k for _,k in c[:1500]]; U[Y]=top
    print(Y,len(c),'min float %.2fB'%(c[1499][0]/1e9),'no ticker',sum(1 for k in top if k not in tk), 'AAPL' , '320193' in top)
json.dump(U,open(f'{RAW}/univ.json','w'))
allc=set(k for v in U.values() for k in v)
# 要抓股價的代號清單（fetch/yahoo_px.js 用）
pairs=[[c,tk[c][0]] for c in sorted(allc) if c in tk]
json.dump(pairs,open(f'{RAW}/pairs.json','w')); print('union',len(allc),'with ticker',len(pairs))
