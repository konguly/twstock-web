import json, datetime as dt, os
from ind import ind
from config import YEAR, RAW, DATA, OUT, SCREEN_DATE
D=json.load(open(f'{RAW}/us_index.json')); S=D['stocks']; M=D['meta']
F=json.load(open(f'{RAW}/fund.json'))['F']; G=json.load(open(f'{RAW}/sec_gp.json'))
NL=json.load(open(f'{DATA}/newl.json')); HL=json.load(open(f'{DATA}/hl.json'))
# ---- 新上市 ----
for t,v in NL.items():
    cik=v['cik']; p,mc,ipo,name=v['price'],v['mcap_b'],v['ipo'],v['name']; fs=F.get(cik,{})
    ks=sorted(k for k in fs if fs[k].get('end','')<=SCREEN_DATE)
    rg=shy=None; fy=None
    if len(ks)>=2:
        a,b=fs[ks[-1]],fs[ks[-2]]
        if a.get('rev') and b.get('rev'): rg=round((a['rev']/b['rev']-1)*100,3)
        fy=a['end']
        shy=round(((a.get('div') or 0)+(a.get('bb') or 0))/(mc*1e9)*100,4)
    elif ks: fy=fs[ks[-1]]['end']
    f='0'+('-' if shy is None else '1' if shy>=4 else '0')+('-' if rg is None else '1' if rg>=5 else '0')
    S.append(dict(c=t,n=name,zh=None,hl=HL.get(t),i=ind(v['sic']),p=p,p0=None,rm=None,shy=shy,rg=rg,mcap=mc,f=f,cik=cik,ipo=ipo,fy_end=fy))
# ---- 成長力道（會計年度，百萬美元） ----
byc={}
for k,m in G.items():
    c=k.split('|')[0]
    for cik,(v,end,st) in m.items(): byc.setdefault(cik,{}).setdefault(c,{})[end]=v
FIN={}
for s in S:
    cik=s['cik']; fs=F.get(cik,{}); b=byc.get(cik,{}); L=[]
    for y in range(YEAR-7,YEAR+1):
        q=fs.get(str(y))
        if not q or q['end']>dt.date.today().isoformat(): continue
        e=q['end']; rev=q.get('rev')
        gp=b.get('GrossProfit',{}).get(e)
        if gp is None and rev:
            for cc in ('CostOfRevenue','CostOfGoodsAndServicesSold'):
                if e in b.get(cc,{}): gp=rev-b[cc][e]; break
        op=b.get('OperatingIncomeLoss',{}).get(e)
        if op is None and rev and e in b.get('CostsAndExpenses',{}): op=rev-b['CostsAndExpenses'][e]
        if rev is None and op is None: continue
        r=lambda v: None if v is None else round(v/1e6)
        L.append([e[:7],r(rev),r(gp),r(op)])
    if L: FIN[s['c']]=L
json.dump(FIN,open(f'{OUT}/fin.json','w'),separators=(',',':'))
# ---- 網站資料 ----
cols=['c','n','zh','hl','i','p','p0','rm','shy','rg','mcap','f','div','bb','rev','rev0','fy_end','rh','cik','ipo']
rows=[]
for s in S:
    s=dict(s); s['rh']=[r['v'] if r['v'] is None or r['v']<-900 else round(r['v']) for r in s.get('roe_hist',[])] or None
    if s.get('rh') and all(v is None for v in s['rh']): s['rh']=None
    r=[s.get(c) for c in cols]
    while r and r[-1] is None: r.pop()
    rows.append(r)
M=dict(M); M['n']=len(S); M['n_new']=len(NL)
json.dump(dict(meta=M,cols=cols,rows=rows),open(f'{RAW}/us_site.json','w'),ensure_ascii=False,separators=(',',':'))
json.dump(dict(meta=M,stocks=S),open(f'{RAW}/us_index_full.json','w'),ensure_ascii=False,separators=(',',':'))
print(len(S), M['n_ok'], os.path.getsize(f'{RAW}/us_site.json'), os.path.getsize(f'{OUT}/fin.json'), len(FIN))
