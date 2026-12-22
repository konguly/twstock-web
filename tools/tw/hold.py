"""分份輪替回測：python hold.py [規則名] [持有年數] [起始年] [結束年]，例如 python hold.py 'D 四條件' 3 2005 2025

資金分成 h 份，第一年全部買當年名單，之後每年只換其中 1 份，每份抱滿 h 年。
虧損比例＝抱滿 h 年後仍虧錢的股票比例（還沒抱滿的年度不算）。持有中下市的，用最後查得到的價格。"""
import json, math, sys, statistics as st, collections
from config import RAW, COST, RULES, UPPER
name = sys.argv[1] if len(sys.argv) > 1 else 'D 四條件'
h, y0, y1 = (int(sys.argv[i]) if len(sys.argv) > i else d for i, d in ((2, 3), (3, 2005), (4, 2025)))
rule = RULES[name]; rows = json.load(open(f'{RAW}/rows.json'))
ok = lambda r: all(r.get(k) is not None and (r[k] <= v if k in UPPER else r[k] >= v) for k, v in rule.items())
ret, P = collections.defaultdict(dict), collections.defaultdict(list)
for r in rows:
    if r['ret'] is not None: ret[r['c']][r['Y']] = r['ret']
    if r['ret'] is not None and ok(r): P[r['Y']].append(r['c'])
tot = [0] * (y1 - y0 + 1)
for s in range(h):
    v, w, ex = 1, None, 0
    for i, Y in enumerate(range(y0, y1 + 1)):
        if w is None or i % h == s:
            if w is not None: v *= 1 - COST * ex
            p = P[Y]; ex = min(1, len(p) / 10); w = {c: 1 / len(p) for c in p}   # 不到 10 檔時留現金
        n = {c: x * (1 + ret[c].get(Y, 0)) for c, x in w.items()}
        if w: v *= 1 + ex * (sum(n.values()) / sum(w.values()) - 1)
        w = n; tot[i] += v / h
yr = [b / a - 1 for a, b in zip([1] + tot, tot)]
lost = cnt = 0
for Y in range(y0, y1 + 1):
    if Y + h > max(r['Y'] for r in rows): break
    k = sum(math.prod(1 + ret[c].get(y, 0) for y in range(Y, Y + h)) * (1 - COST) < 1 for c in P[Y])
    lost += k; cnt += len(P[Y])
for Y, x in zip(range(y0, y1 + 1), yr): print(Y, len(P[Y]), f'{x*100:6.1f}%')
print(f'{name} 抱 {h} 年：年化 {(tot[-1] ** (1 / len(tot)) - 1)*100:.1f}%  虧損比例 {lost/cnt*100:.1f}%（{cnt} 檔次）  最差一年 {min(yr)*100:.1f}%')
