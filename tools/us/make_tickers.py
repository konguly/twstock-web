"""SEC company_tickers_exchange.json + data/alias.json -> raw/us_tickers.json
alias.json: {新CIK: 舊CIK}。公司重組換了 CIK（例如 Exxon），財報還掛在舊 CIK 底下，
所以把舊 CIK 也對應到同一個代號，放在最前面優先使用。"""
import json
from config import RAW, DATA
t = json.load(open(f'{RAW}/company_tickers_exchange.json'))
al = json.load(open(f'{DATA}/alias.json'))
extra = [[int(al[str(r[0])])] + r[1:] for r in t['data'] if str(r[0]) in al]
t['data'] = extra + t['data']
json.dump(t, open(f'{RAW}/us_tickers.json', 'w'))
print('tickers', len(t['data']), 'alias rows', len(extra))
