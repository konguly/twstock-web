"""回測：python backtest.py [規則名] [起始年] [結束年]，例如 python backtest.py 'A 核心' 2015 2025"""
import json, sys, math, statistics as st, datetime as dt
from config import RAW, OUT, COST, RULES, UPPER, FIRST
R = json.load(open(f'{RAW}/rows.json'))
TW = json.load(open(f'{RAW}/twse.json'))
name = sys.argv[1] if len(sys.argv) > 1 else 'A 核心'
y0 = int(sys.argv[2]) if len(sys.argv) > 2 else FIRST
y1 = int(sys.argv[3]) if len(sys.argv) > 3 else max(r['Y'] for r in R) - 1
rule = RULES[name]
def sel(r):
    for k, v in rule.items():
        x = r.get(k)
        if x is None: return False
        if (x > v) if k in UPPER else (x < v): return False
    return True
def run(f, stress=False, cost=True):
    out = []
    for Y in range(y0, y1 + 1):
        p = [r for r in R if r['Y'] == Y and f(r)]
        rr = [r['ret'] if r['ret'] is not None else (-0.5 if stress else None) for r in p]
        rr = [x for x in rr if x is not None]
        w = min(1, len(rr) / 10)              # 不到 10 檔時，沒用到的錢放現金
        m = (st.mean(rr) - (COST if cost else 0)) * w if rr else 0
        out.append(dict(Y=Y, n=len(rr), ret=m, lose=sum(x < 0 for x in rr) / len(rr) if rr else 0,
                        picks=[[r['c'], r['name'], r['ret']] for r in p]))
    return out
# 0050 含息報酬（對照）
def bench():
    def num(s):
        try: return float(str(s).replace(',', ''))
        except: return None
    def roc(s):
        s = s.replace('年', '/').replace('月', '/').replace('日', '')
        a = s.split('/') if '/' in s else [s[:-4], s[-4:-2], s[-2:]]
        return dt.date(int(a[0]) + 1911, int(a[1]), int(a[2]))
    ev = [(roc(r[0]), num(r[3]) / num(r[4])) for r in TW['ex'] + TW.get('split', []) if r[1] == '0050' and num(r[3]) and num(r[4])]
    ds = sorted(TW['px']); D = lambda d: dt.date(int(d[:4]), int(d[4:6]), int(d[6:]))
    out = {}
    for a, b in zip(ds, ds[1:]):
        f = 1
        for e, x in ev:
            if D(a) < e <= D(b): f *= x
        p0, p1 = TW['px'][a].get('0050'), TW['px'][b].get('0050')
        if p0 and p1: out[D(a).year] = p1 * f / p0 - 1
    return out
B = bench(); res = run(sel); U = run(lambda r: True, cost=False); S = run(sel, stress=True)
cagr = lambda xs: math.prod(1 + x for x in xs) ** (1 / len(xs)) - 1
print(f'規則：{name} {rule}')
print('年度  檔數   本方法   0050  全部股票平均  虧損檔比例')
for r, u in zip(res, U):
    print(f"{r['Y']}  {r['n']:4d}  {r['ret']*100:6.1f}%  {B.get(r['Y'],0)*100:6.1f}%  {u['ret']*100:6.1f}%   {r['lose']*100:4.0f}%")
m = [r['ret'] for r in res]; b = [B.get(r['Y'], 0) for r in res]
print(f"年化：本方法 {cagr(m)*100:.1f}%  0050 {cagr(b)*100:.1f}%  全部股票平均 {cagr([u['ret'] for u in U])*100:.1f}%  "
      f"下市股算 -50% 壓力測試 {cagr([s['ret'] for s in S])*100:.1f}%  最差一年 {min(m)*100:.1f}%")
json.dump(dict(rule=name, years=res, bench=B), open(f'{OUT}/bt_{name.split()[0]}_{y0}_{y1}.json', 'w'), ensure_ascii=False)
