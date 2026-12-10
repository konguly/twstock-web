import json, datetime as dt, bisect
from config import YEAR, FIRST, RAW
J=json.load(open(f'{RAW}/fund.json')); F=J['F']; SH=J['shares']; FL=J['float']
U={int(k):v for k,v in json.load(open(f'{RAW}/univ.json')).items()}
P=json.load(open(f'{RAW}/px.json'))
t=json.load(open(f'{RAW}/us_tickers.json')); tk={}
for cik,name,tic,ex in t['data']: tk.setdefault(str(cik),(tic,name))
D=dt.date.fromisoformat
def ym(ts): d=dt.datetime.fromtimestamp(ts, dt.UTC).date(); return (d.year,d.month)
PX={}
for tic,x in P.items():
    m={}
    for i,ts in enumerate(x.get('ts') or []):
        c=x['c'][i]; a=x['a'][i] if x['a'] else None
        if c and a: m[ym(ts)]=(c,a)
    sp=[(dt.datetime.fromtimestamp(int(v['date']),dt.UTC).date(), v['numerator']/v['denominator']) for v in (x['ev'].get('splits') or {}).values()]
    dv=[(dt.datetime.fromtimestamp(int(v['date']),dt.UTC).date(), v['amount']) for v in (x['ev'].get('dividends') or {}).values()]
    PX[tic]={'m':m,'sp':sp,'dv':dv}
def S_after(tic,d):
    s=1.0
    for sd,r in PX[tic]['sp']:
        if sd>d: s*=r
    return s
OUT={}
for Y in range(FIRST,YEAR+1):
    rows={}
    for cik in U[Y]:
        if cik not in tk: continue
        tic=tk[cik][0]
        if tic not in PX: continue
        px=PX[tic]['m'].get((Y,4))
        if not px: continue
        r=F[cik][str(Y-1)]; e=D(r['end'])
        # shares: latest share count date <= Y-04-30 and >= e - 60d
        sh=None
        for s,v in SH.get(cik,{}).items():
            sd=D(s)
            if e-dt.timedelta(days=60)<=sd<=dt.date(Y,4,30) and (sh is None or sd>sh[0]): sh=(sd,v)
        flt=None
        for s_,v in FL.get(cik,{}).items():
            sd=D(s_)
            if sd<=e and (e-sd).days<=400 and (flt is None or sd>flt[0]): flt=(sd,v)
        mf=None
        if flt:
            fm=PX[tic]['m'].get((flt[0].year,flt[0].month))
            if fm: mf=flt[1]*px[1]/fm[1]/0.85
        ms=px[0]*sh[1]*S_after(tic,sh[0]) if sh else None
        if ms and mf and 0.4<ms/mf<4: mcap=ms
        elif mf: mcap=mf
        elif ms and ms>3e8: mcap=ms
        else: continue
        # 部分公司申報的 public float 單位錯（多了 1000 倍）：市值/淨值 > 200 時逐次除以 1000
        rv0=F[cik][str(Y-1)].get('rev'); eq0=F[cik][str(Y-1)].get('eq')
        if rv0 and rv0>0:
            while mcap/rv0>100: mcap/=1000
        elif eq0 and eq0>0:
            while mcap/eq0>1000: mcap/=1000
        # dividends trailing 12m (split-adjusted like close)
        dps=sum(a for d,a in PX[tic]['dv'] if dt.date(Y-1,5,1)<=d<=dt.date(Y,4,30))
        hist=[]
        for y in range(Y-6,Y):
            q=F[cik].get(str(y)); hist.append(q)
        def roe(i):
            q=hist[i]; p=hist[i-1]
            if not q or q.get('ni') is None or not q.get('eq'): return None
            eq=q['eq']; 
            if p and p.get('eq') and p['eq']>0: eq=(eq+p['eq'])/2
            return q['ni']/eq*100 if eq>0 else -999
        roes=[roe(i) for i in range(1,6)]
        cur=hist[5]; prev=hist[4]
        rows[cik]=dict(t=tic,n=tk[cik][1],mcap=mcap,flt=flt[1] if flt else None,
            roes=roes, eq=cur['eq'], ni=cur['ni'], rev=cur.get('rev'), rev0=(prev or {}).get('rev'),
            liab=cur.get('liab'), assets=cur.get('assets'), div=cur.get('div') or 0, bb=cur.get('bb') or 0,
            cfo=cur.get('cfo'), capex=cur.get('capex') or 0, dy=dps/px[0]*100 if px[0] else None)
    OUT[Y]=rows; print(Y,len(rows))
# returns: adj close ratio Apr Y -> Apr Y+1 (or latest)
RET={}
for tic,v in PX.items():
    m=v['m']; RET[tic]={f'{k[0]}-{k[1]:02d}':a for k,(c,a) in m.items()}
json.dump({'rows':OUT,'ret':RET},open(f'{RAW}/prep.json','w'))
