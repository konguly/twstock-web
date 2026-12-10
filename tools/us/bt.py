import json, itertools, math, statistics as st, sys
from config import YEAR, FIRST, END, RAW
J=json.load(open(f'{RAW}/prep.json')); R=J['rows']; RET=J['ret']
SIC=json.load(open(f'{RAW}/sic.json')) if len(sys.argv)>1 else {}
COST=0.002
def fin(cik):
    s=SIC.get(cik)
    if not s or not s[0]: return False
    s=int(s[0]); return 6000<=s<=6799
def adj(t,y,m):
    return RET.get(t,{}).get(f'{y}-{m:02d}')
def last_adj(t,y0,y1,m1):
    # latest available adj between Apr y0 and (y1,m1)
    best=None
    for k,v in RET.get(t,{}).items():
        yy,mm=map(int,k.split('-'))
        if (y0,4)<(yy,mm)<=(y1,m1): 
            if best is None or (yy,mm)>best[0]: best=((yy,mm),v)
    return best[1] if best else None
M={}
for Y,rows in R.items():
    Y=int(Y); L=[]
    for cik,r in rows.items():
        if fin(cik): continue
        roes=r['roes']
        rm=min(roes) if all(x is not None for x in roes) else None
        mc=r['mcap']
        pb=mc/r['eq'] if r['eq'] and r['eq']>0 else 99
        rg=(r['rev']/r['rev0']-1)*100 if r['rev'] and r['rev0'] and r['rev0']>0 else None
        db=r['liab']/r['assets']*100 if r['liab'] is not None and r['assets'] else None
        fcf=((r['cfo'] or 0)-r['capex'])/mc*100 if r['cfo'] is not None else None
        y1,m1=(Y+1,4) if Y<YEAR else END
        a0=adj(r['t'],Y,4); a1=adj(r['t'],y1,m1) or last_adj(r['t'],Y,y1,m1)
        ret=a1/a0-1 if a0 and a1 else 0.0
        L.append(dict(c=cik,t=r['t'],n=r['n'],roe=rm,pb=pb,dy=r['dy'] or 0,shy=(r['div']+r['bb'])/mc*100,fcf=fcf,ey=r['ni']/mc*100,rg=rg,db=db,ret=ret))
    M[Y]=L
def bench(t):
    out={}
    for Y in range(FIRST,YEAR+1):
        y1,m1=(Y+1,4) if Y<YEAR else END
        a0=adj(t,Y,4); a1=adj(t,y1,m1); out[Y]=a1/a0-1
    return out
B={'SPY':bench('SPY'),'RSP':bench('RSP'),'UNIV':{Y:st.mean(x['ret'] for x in M[Y]) for Y in M}}
def run(f, years):
    rets={}; ns={}; wins=[]
    for Y in years:
        P=[x for x in M[Y] if f(x)]
        n=len(P); ns[Y]=n
        if n==0: rets[Y]=0; continue
        w=min(1,n/10)
        r=w*st.mean(x['ret'] for x in P)-COST*w
        rets[Y]=r; wins+= [x['ret']>0 for x in P]
    return rets,ns,(sum(wins)/len(wins) if wins else 0)
def cagr(rets,years, partial=None):
    v=math.prod(1+rets[y] for y in years); n=len(years)
    return v**(1/n)-1
