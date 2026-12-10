import json, collections, glob, os
from config import YEAR, RAW
# 讀 raw/ 底下所有 SEC frames 檔（sec_gp.json 是成長力道用的，另外讀）
d={}
for fn in sorted(glob.glob(f'{RAW}/sec_*.json')):
    if os.path.basename(fn)!='sec_gp.json': d.update(json.load(open(fn)))
# instants: concept -> cik -> {end: val}
inst=collections.defaultdict(lambda: collections.defaultdict(dict))
for k,m in d.items():
    c,p=k.split('|')
    if p.endswith('I'):
        for cik,v in m.items(): inst[c][cik][v[1]]=v[0]
def g(c,cik,end):
    return inst[c].get(cik,{}).get(end)
F={}  # cik -> CY -> rec
dur=['NetIncomeLoss','ProfitLoss','Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet','NetCashProvidedByUsedInOperatingActivities','PaymentsToAcquirePropertyPlantAndEquipment','PaymentsOfDividends','PaymentsOfDividendsCommonStock','PaymentsForRepurchaseOfCommonStock','CommonStockDividendsPerShareDeclared','CommonStockDividendsPerShareCashPaid']
for y in range(2009,YEAR):
    for c in dur:
        for cik,v in d.get(f'{c}|CY{y}',{}).items():
            r=F.setdefault(cik,{}).setdefault(y,{})
            r[c]=v[0]; 
            if c in('NetIncomeLoss','ProfitLoss') or 'end' not in r: r.setdefault('end',v[1])
for cik,ys in F.items():
    for y,r in ys.items():
        e=r['end']
        r['eq']=g('StockholdersEquity',cik,e) or g('StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest',cik,e)
        r['liab']=g('Liabilities',cik,e); r['assets']=g('Assets',cik,e)
        r['ni']=r.get('NetIncomeLoss', r.get('ProfitLoss'))
        rv=[r.get(x) for x in ('Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet') if r.get(x)]
        r['rev']=max(rv) if rv else None
        r['div']=r.get('PaymentsOfDividendsCommonStock') or r.get('PaymentsOfDividends') or 0
        r['bb']=r.get('PaymentsForRepurchaseOfCommonStock') or 0
        r['cfo']=r.get('NetCashProvidedByUsedInOperatingActivities'); r['capex']=r.get('PaymentsToAcquirePropertyPlantAndEquipment') or 0
        if r['liab'] is None and r['assets'] and r['eq'] is not None: r['liab']=r['assets']-r['eq']
        for x in dur: r.pop(x,None)
# 依「會計年度結束日」重新編年度：3 月以後結束算當年，1-2 月結束算前一年（零售業）
def fyk(e):
    y,m=int(e[:4]),int(e[5:7]); return y if m>=3 else y-1
F2={}
for cik,ys in F.items():
    for y,r in ys.items():
        k=fyk(r['end']); old=F2.setdefault(cik,{}).get(k)
        if old is None or r['end']>old['end']: F2[cik][k]=r
F=F2
# float and shares series
fl=inst['EntityPublicFloat']; sh=inst['EntityCommonStockSharesOutstanding']
json.dump({'F':F,'float':fl,'shares':sh},open(f'{RAW}/fund.json','w'))
print(len(F))
