"""raw/ 下載資料 -> raw/rows.json：每年 4 月底每檔股票的條件值與持有一年的含息報酬"""
import json, re, datetime as dt, collections
from config import RAW, OTC_FROM
def num(s):
    try: return float(str(s).replace(',', ''))
    except: return None
def roc(s):
    s = s.replace('年', '/').replace('月', '/').replace('日', '')
    a = s.split('/') if '/' in s else [s[:-4], s[-4:-2], s[-2:]]
    return dt.date(int(a[0]) + 1911, int(a[1]), int(a[2]))

# ---- 財務比率（公開資訊觀測站 t51sb02，民國 89 年起）----
I = ['debt','lf','cur','quick','icov','art','ard','invt','invd','ppet','at','roa','roe','ptc','npm','eps','cfr','cfa','cfri']
P = ['debt','lf','cur','quick','icov','art','ard','invt','invd','ppet','at','roa','roe','opc','ptc','npm','eps','cfr','cfa','cfri']
FA = {}
for k, rows in json.load(open(f'{RAW}/fa.json')).items():
    y = int(k.split('_')[0]) + 1911; mk = k.split('_')[1]
    for r in rows:
        names = I if len(r) == 21 else P if len(r) == 22 else None
        if not names: continue
        rec = {n: num(v) for n, v in zip(names, r[2:])}; rec['name'] = r[1]; rec['mk'] = mk
        FA.setdefault(r[0], {}).setdefault(y, rec)
# ---- 營收：2014 年起用營益分析（t163sb06），更早用 12 月累計月營收 ----
OP = {}
for k, rows in json.load(open(f'{RAW}/op.json')).items():
    y = int(k.split('_')[0]) + 1911
    for r in rows: OP.setdefault(r[0], {})[y] = {'rev': num(r[2]), 'gm': num(r[3]), 'om': num(r[4])}
MREV = {}
for k, rows in json.load(open(f'{RAW}/rev.json')).items():
    y = int(k.split('_')[0]) + 1911
    for r in rows:
        a, b = num(r[2]), num(r[3])
        if (r[0], y) not in MREV: MREV[(r[0], y)] = a / b - 1 if a and b and b > 0 else None
# ---- 股價與除權息、減資 ----
TW = json.load(open(f'{RAW}/twse.json')); OT = json.load(open(f'{RAW}/tpex.json'))
EV = collections.defaultdict(list)   # code -> (日期, 還原倍數, 配發金額, 種類)
for r in TW['ex'] + OT['ex']:
    p, q = num(r[3]), num(r[4])
    if p and q: EV[r[1]].append((roc(r[0]), p / q, r[5] or 0, 'ex'))
for r in TW['red'] + TW.get('chg', []) + TW.get('split', []) + OT['red']:   # 減資、面額變更、分割
    p, q = num(r[3]), num(r[4])
    if p and q: EV[r[1].strip()].append((roc(r[0]), p / q, 0, 'red'))
SH = OT.get('sh', {})
uni = json.load(open(f'{RAW}/universe.json'))
FIN = {r['code'] for r in uni if any(w in r['industry'] for w in ('金融', '保險', '證券'))}
dates = sorted(TW['px'])
D = {d: dt.date(int(d[:4]), int(d[4:6]), int(d[6:])) for d in dates}
RED_FROM = dt.date(2014, 5, 1)   # 上櫃減資資料從這之後才完整；之前用股數變化推估
rows = []
for i in range(len(dates) - 1):
    d0, d1 = dates[i], dates[i + 1]; t0, t1 = D[d0], D[d1]; Y = t0.year; FY = Y - 1
    otc_px0 = OT['px'].get(d0, {}) if Y >= OTC_FROM else {}
    for c in set(TW['px'][d0]) | set(otc_px0):
        if not re.match(r'^[1-9]\d{3}$', c): continue
        if c in FIN or c[:2] in ('28', '58', '60'): continue
        f = FA.get(c, {}); cur = f.get(FY)
        if not cur or cur.get('eps') is None: continue
        P0 = TW['px'][d0].get(c) or otc_px0.get(c)
        P1 = TW['px'][d1].get(c) or OT['px'].get(d1, {}).get(c)
        evs = EV.get(c, []); fac = 1.0
        for ed, fx, v, kind in evs:
            if t0 < ed <= t1: fac *= fx
        s0 = SH.get(d0, {}).get(c); s1 = SH.get(d1, {}).get(c)
        hasred = any(t0 < ed <= t1 and kind == 'red' for ed, fx, v, kind in evs)
        if s0 and s1 and not hasred:
            if s1 / s0 >= 1.8 and fac < 3: fac = s1 / s0                       # 分割、大量配股
            elif t1 < RED_FROM and s1 / s0 <= 0.7 and fac < 1.3: fac = s1 / s0  # 早期減資
        divy = sum(v for ed, fx, v, kind in evs if kind == 'ex' and t0 - dt.timedelta(days=365) < ed <= t0)
        ret = None if P1 is None else P1 * fac / P0 - 1
        def h(k, n):
            v = [(f.get(y) or {}).get(k) for y in range(FY - n + 1, FY + 1)]
            return v if all(x is not None for x in v) else None
        rec = {'c': c, 'name': cur.get('name'), 'Y': Y, 'P0': P0, 'ret': ret, 'fac': fac,
               'big': ret is not None and (ret > 9 or ret < -0.95), 'mk': cur['mk'], 'yld': divy / P0 * 100}
        for k in ('debt','cur','quick','icov','roa','roe','npm','eps','cfr','cfa','cfri','at','art','invt'): rec[k] = cur.get(k)
        r3, r5 = h('roe', 3), h('roe', 5)
        rec['roe3min'] = min(r3) if r3 else None; rec['roe5min'] = min(r5) if r5 else None
        rec['roe3avg'] = sum(r3) / 3 if r3 else None
        e2 = h('eps', 2); rec['epsg'] = (e2[1] - e2[0]) / abs(e2[0]) if e2 and e2[0] else None
        e5 = h('eps', 5); rec['eps5pos'] = all(x > 0 for x in e5) if e5 else None
        o = OP.get(c, {}); oc, op_ = o.get(FY), o.get(FY - 1)
        if FY >= 2014 and oc:
            rec['gm'], rec['om'], rec['rev'] = oc['gm'], oc['om'], oc['rev']
            if op_ and op_['rev']: rec['revg'] = oc['rev'] / op_['rev'] - 1
            if op_ and oc['om'] is not None and op_['om'] is not None: rec['omchg'] = oc['om'] - op_['om']
        elif FY < 2014:
            rec['revg'] = MREV.get((c, FY))
        rec['pe'] = P0 / cur['eps'] if cur['eps'] and cur['eps'] > 0 else None
        rec['pb'] = rec['pe'] * cur['roe'] / 100 if rec['pe'] and cur.get('roe') and cur['roe'] > 0 else None
        rows.append(rec)
json.dump(rows, open(f'{RAW}/rows.json', 'w'), ensure_ascii=False)
print(len(rows), sorted(collections.Counter(r['Y'] for r in rows).items()))
print('沒有隔年股價（下市等）', sum(r['ret'] is None for r in rows), '異常報酬', sum(r['big'] for r in rows))
