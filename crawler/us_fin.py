"""美股成長力道（營收、毛利、營業利益）每週更新。

用法：python -m crawler.us_fin --site site --state state [--force]

資料來源：Yahoo Finance 年度財報（fundamentals-timeseries）。
- 美國證管會（SEC）會擋 GitHub 伺服器（403「Undeclared Automated Tool」，換 User-Agent 也一樣），
  所以排程裡不能抓 SEC；SEC 的資料只在每年換股時用瀏覽器抓（tools/us/）。
- 做法：保留既有的資料列（來自 SEC），只把 Yahoo 上「比最後一列更新」的會計年度接上去，
  避免兩個來源的定義差異讓舊年份跳動。舊資料沒有毛利的公司（服務業等），新年度也不放毛利。
- 一週內更新過就沿用（結果存在 state/us_fin.json）；某家抓不到就沿用舊資料；
  成功不到 8 成不更新日期，下次排程再試。失敗不影響台股（workflow 用 || 接住）。
"""
import json, os, sys, time, datetime as dt, urllib.request, urllib.parse, argparse

UA = {"User-Agent": "Mozilla/5.0 (compatible; twstock-web)"}
URL = ("https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{}"
       "?type=annualOperatingRevenue,annualGrossProfit,annualOperatingIncome&period1={}&period2={}")
REFRESH_DAYS = 7
KEEP = 8          # 圖上最多幾個年度


def fetch(sym):
    p1 = int(dt.datetime(dt.date.today().year - 6, 1, 1).timestamp())
    p2 = int(time.time())
    req = urllib.request.Request(URL.format(urllib.parse.quote(sym), p1, p2), headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def parse(j):
    """Yahoo 回應 -> {年月: [營收, 毛利, 營業利益]}（百萬美元）"""
    col = {"annualOperatingRevenue": 0, "annualGrossProfit": 1, "annualOperatingIncome": 2}
    out = {}
    for s in (j.get("timeseries") or {}).get("result") or []:
        k = (s.get("meta") or {}).get("type", [None])[0]
        if k not in col: continue
        for v in s.get(k) or []:
            if not v or not v.get("asOfDate"): continue
            raw = ((v.get("reportedValue") or {}).get("raw"))
            if raw is None: continue
            out.setdefault(v["asOfDate"][:7], [None, None, None])[col[k]] = round(raw / 1e6)
    return out


def merge(old, new):
    """old: [[年月, 營收, 毛利, 營業利益], ...]（SEC）；new: parse() 的結果。只接上比 old 更新的年度。"""
    old = [list(r) for r in (old or [])]
    last = old[-1][0] if old else ""
    no_gp = bool(old) and all(r[2] is None for r in old)
    for ym in sorted(new):
        if ym <= last: continue
        rev, gp, op = new[ym]
        if rev is None and op is None: continue
        old.append([ym, rev, None if no_gp else gp, op])
    return old[-KEEP:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="site"); ap.add_argument("--state", default="state")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    sp, fp = os.path.join(a.state, "us_fin.json"), os.path.join(a.site, "us", "fin.json")
    base = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {}
    st = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {}
    fin = st.get("fin") or base
    last = st.get("updated")
    if last and not a.force and (dt.date.today() - dt.date.fromisoformat(last)).days < REFRESH_DAYS:
        json.dump(fin, open(fp, "w", encoding="utf-8"), separators=(",", ":"))
        print(f"美股成長力道：{last} 更新過，沿用（{len(fin)} 檔）"); return 0
    D = json.load(open(os.path.join(a.site, "us", "index.json"), encoding="utf-8"))
    syms = [r[0] for r in D["rows"]]
    new, ok, added, fails = dict(fin), 0, 0, 0
    for i, t in enumerate(syms):
        y = None
        for k in range(2):
            try:
                y = parse(fetch(t.replace(".", "-"))); break
            except Exception as e:
                if fails < 3: print("Yahoo:", t, repr(e)[:120], flush=True)
                time.sleep(2)
        if y is None:
            fails += 1
            if i >= 20 and ok == 0:
                print("Yahoo 連不上，停止"); break
            continue
        ok += 1
        m = merge(fin.get(t), y)
        if m and m != fin.get(t):
            new[t] = m; added += 1
        time.sleep(0.15)
    json.dump(new, open(fp, "w", encoding="utf-8"), separators=(",", ":"))
    good = ok >= len(syms) * 0.8
    os.makedirs(a.state, exist_ok=True)
    json.dump({"updated": dt.date.today().isoformat() if good else last, "fin": new},
              open(sp, "w", encoding="utf-8"), separators=(",", ":"))
    print(f"美股成長力道更新：抓到 {ok}/{len(syms)} 檔，其中 {added} 檔有新年度"
          + ("" if good else "（不到 8 成，下次再試）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
