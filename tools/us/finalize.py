"""us_site.json -> 網站用的 docs/us/index.json：名稱改成首字大寫、只保留入選股的股利/買回/營收明細（縮小檔案）"""
import json, sys
from config import RAW, OUT
src = sys.argv[1] if len(sys.argv) > 1 else f'{RAW}/us_site.json'
dst = sys.argv[2] if len(sys.argv) > 2 else f'{OUT}/index.json'
D = json.load(open(src)); C = {c: i for i, c in enumerate(D['cols'])}
def tc(s):
    return s.title() if s and s.upper() == s else s
rows = []
for r in D['rows']:
    r = list(r) + [None] * (len(D['cols']) - len(r))
    r[C['n']] = tc(r[C['n']])
    if r[C['f']] != '111':
        for k in ('div', 'bb', 'rev', 'rev0'): r[C[k]] = None
    while r and r[-1] is None: r.pop()
    rows.append(r)
D['rows'] = rows
json.dump(D, open(dst, 'w'), ensure_ascii=False, separators=(',', ':'))
print(dst, len(rows))
