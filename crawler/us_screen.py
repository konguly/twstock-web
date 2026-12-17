"""美股三條件（ROE、股東回報率、營收成長）每年 4 月底自動換股。

用法：python -m crawler.us_screen --site site --state state [--mode auto|probe|compare]
（開發中：目前只有 probe，用來確認 GitHub 伺服器抓得到哪些 Yahoo 欄位）
"""
import json, sys, time, datetime as dt, urllib.request, urllib.parse, argparse

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
TS = ("https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{}"
      "?type={}&period1={}&period2={}")


def get(url, hdr=None):
    req = urllib.request.Request(url, headers=hdr or UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def probe():
    types = ["annualNetIncome", "annualNetIncomeCommonStockholders", "annualNetIncomeFromContinuingOperationNetMinorityInterest",
             "annualStockholdersEquity", "annualCommonStockEquity", "annualTotalEquityGrossMinorityInterest",
             "annualOperatingRevenue", "annualTotalRevenue",
             "annualCashDividendsPaid", "annualCommonStockDividendPaid",
             "annualRepurchaseOfCapitalStock", "annualCommonStockPayments",
             "annualOrdinarySharesNumber", "annualShareIssued", "quarterlyOrdinarySharesNumber",
             "trailingMarketCap", "quarterlyMarketCap", "annualMarketCap"]
    p1 = int(dt.datetime(2012, 1, 1).timestamp()); p2 = int(time.time())
    for s in ["AAPL", "GOOGL", "ORCL", "WMT", "KO", "MOG-A", "V", "NVDA"]:
        try:
            j = json.loads(get(TS.format(s, ",".join(types), p1, p2)))
        except Exception as e:
            print("TS", s, repr(e)[:200]); continue
        print("==", s)
        for x in (j.get("timeseries") or {}).get("result") or []:
            k = (x.get("meta") or {}).get("type", [None])[0]
            vals = [(v.get("asOfDate"), round((v.get("reportedValue") or {}).get("raw", 0) / 1e6)) for v in (x.get(k) or []) if v]
            print("  ", k, vals[-7:])
        time.sleep(0.5)
    try:
        j = json.loads(get("https://query1.finance.yahoo.com/v8/finance/chart/AAPL?interval=1mo&period1=%d&period2=%d&events=div,split" % (
            int(dt.datetime(2025, 3, 1).timestamp()), p2)))
        r = j["chart"]["result"][0]
        print("chart AAPL", list(zip(r["timestamp"], r["indicators"]["quote"][0]["close"]))[:3], len(r["timestamp"]))
    except Exception as e:
        print("chart", repr(e)[:200])
    for u, h in [("https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25&offset=0&download=true",
                  dict(UA, Accept="application/json, text/plain, */*", Origin="https://www.nasdaq.com", Referer="https://www.nasdaq.com/")),
                 ("https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt", UA)]:
        try:
            b = get(u, h)
            print("OK", u[:60], len(b), b[:600])
            if b[:1] == b"{":
                rows = json.loads(b)["data"]["rows"]
                print("nasdaq rows", len(rows), rows[0], [r for r in rows if r["symbol"] in ("AAPL", "ORCL", "ANT", "SNDK")])
        except Exception as e:
            print("FAIL", u[:60], repr(e)[:200])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="site"); ap.add_argument("--state", default="state")
    ap.add_argument("--mode", default="auto")
    a = ap.parse_args()
    if a.mode == "probe":
        probe(); return 0
    print("美股換股：尚未啟用自動換股，沿用網站上的名單")
    return 0


if __name__ == "__main__":
    sys.exit(main())
