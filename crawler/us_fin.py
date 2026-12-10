"""美股成長力道（營收、毛利、營業利益）每週更新：到美國證管會（SEC）抓年報數字。
用 SEC frames（每個科目、每個日曆年一個檔），約 90 次請求、1~2 分鐘。
（不要改成逐家抓 companyfacts：1,100 多家、每家數 MB，排程會跑超過半小時。）

用法：python -m crawler.us_fin --site site --state state [--force]
- 一週內更新過就直接沿用上次的結果（存在 state/us_fin.json），不重抓。
- 某家公司沒資料就沿用它上次的資料；抓到的檔太少或公司不到 8 成時不更新日期，下次排程再試。
- 失敗不影響台股更新（workflow 用 || 接住）。
"""
import gzip, zlib, json, os, re, sys, time, datetime as dt, urllib.request, argparse

# SEC 規定要有「名稱＋聯絡 email」的 User-Agent；被拒時依序換下一個試
UAS = ["konguly twstock-web konguly@users.noreply.github.com",
       "twstock-web/1.0 (https://github.com/konguly/twstock-web; konguly@users.noreply.github.com)",
       "Mozilla/5.0 (compatible; twstock-web; konguly@users.noreply.github.com)"]
UA = {"User-Agent": UAS[0], "Accept-Encoding": "gzip, deflate", "Host": "data.sec.gov"}
URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{:010d}.json"
FRAME = "https://data.sec.gov/api/xbrl/frames/us-gaap/{}/USD/CY{}.json"
REV = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet")
OTHER = ("GrossProfit", "CostOfRevenue", "CostOfGoodsAndServicesSold", "OperatingIncomeLoss", "CostsAndExpenses", "NetIncomeLoss")
REFRESH_DAYS = 7


def fyk(end):
    """會計年度：3 月以後結束算當年，1~2 月結束算前一年（例如零售業 1 月底結帳）"""
    y, m = int(end[:4]), int(end[5:7])
    return y if m >= 3 else y - 1


def annual(facts, concept):
    """某科目的年度數字 {期末日: 數值}：期間約一年、年報（10-K），同一期末日取最後申報的那筆"""
    units = ((facts.get("facts", {}).get("us-gaap", {}).get(concept) or {}).get("units") or {}).get("USD") or []
    best = {}
    for x in units:
        if not x.get("start") or not str(x.get("form", "")).startswith("10-K"):
            continue
        days = (dt.date.fromisoformat(x["end"]) - dt.date.fromisoformat(x["start"])).days
        if not 340 <= days <= 390:
            continue
        old = best.get(x["end"])
        if old is None or x.get("filed", "") > old[1]:
            best[x["end"]] = (x["val"], x.get("filed", ""))
    return {e: v for e, (v, f) in best.items()}


def rows_from_facts(facts, today=None):
    """單一公司的 companyfacts 檔 -> 成長力道資料列（目前只用在測試）"""
    return rows_from_series({c: annual(facts, c) for c in REV + OTHER}, today)


def rows_from_series(S, today=None):
    """S: {科目: {期末日: 數值}} -> [[年月, 營收, 毛利, 營業利益], ...]（百萬美元）"""
    today = today or dt.date.today()
    S = {c: S.get(c) or {} for c in REV + OTHER}
    ends = set()
    for c in REV + ("OperatingIncomeLoss", "NetIncomeLoss"):
        ends |= set(S[c])
    byfy = {}
    for e in ends:
        if e > today.isoformat():
            continue
        k = fyk(e)
        if k not in byfy or e > byfy[k]:
            byfy[k] = e
    out = []
    for k in sorted(byfy):
        if k < today.year - 7:
            continue
        e = byfy[k]
        rv = [S[c][e] for c in REV if S[c].get(e)]
        rev = max(rv) if rv else None
        gp = S["GrossProfit"].get(e)
        if gp is None and rev:
            for c in ("CostOfRevenue", "CostOfGoodsAndServicesSold"):
                if e in S[c]:
                    gp = rev - S[c][e]; break
        op = S["OperatingIncomeLoss"].get(e)
        if op is None and rev and e in S["CostsAndExpenses"]:
            op = rev - S["CostsAndExpenses"][e]
        if rev is None and op is None:
            continue
        r = lambda v: None if v is None else round(v / 1e6)
        out.append([e[:7], r(rev), r(gp), r(op)])
    return out


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip": b = gzip.decompress(b)
        elif r.headers.get("Content-Encoding") == "deflate": b = zlib.decompress(b)
        return json.loads(b)


LAST_ERR = ""


def note(msg):
    global LAST_ERR
    if True:
        print("SEC:", msg, "| UA:", UA["User-Agent"], flush=True)
    LAST_ERR = msg


def next_ua():
    i = UAS.index(UA["User-Agent"])
    if i + 1 < len(UAS):
        UA["User-Agent"] = UAS[i + 1]


def fetch_frames(years):
    """用 SEC frames（每個科目、每個日曆年一個檔，全部公司都在裡面）抓資料：約 90 次請求、1 分鐘內。
    回傳 {cik: {科目: {期末日: 數值}}} 與成功的檔數"""
    out, ok, tried = {}, 0, 0
    for c in REV + OTHER:
        for y in years:
            tried += 1
            for k in range(3):
                try:
                    j = get(FRAME.format(c, y)); break
                except urllib.error.HTTPError as e:
                    j = None
                    if e.code == 404: break          # 這一年還沒有資料
                    note(f"HTTP {e.code} {e.reason} " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", e.read().decode("utf-8", "replace")))[:90])
                    if e.code == 403 and ok == 0: next_ua()
                    time.sleep(3)
                except Exception as e:
                    j = None; note(repr(e)[:200]); time.sleep(3)
            if j is None:
                if ok == 0 and tried >= 5:
                    raise RuntimeError("SEC 連不上：" + LAST_ERR)
                continue
            ok += 1
            if ok == 1: print("SEC 連線成功，UA:", UA["User-Agent"], flush=True)
            for x in j.get("data", []):
                out.setdefault(str(x["cik"]), {}).setdefault(c, {})[x["end"]] = x["val"]
            time.sleep(0.15)                         # SEC 限制每秒 10 次
    return out, ok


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
    ci = {c: i for i, c in enumerate(D["cols"])}
    todo = [(r[0], str(r[ci["cik"]])) for r in D["rows"] if len(r) > ci["cik"] and r[ci["cik"]]]
    today = dt.date.today()
    data, nframes = fetch_frames(range(today.year - 9, today.year + 1))
    ok = 0; new = dict(fin)
    for t, cik in todo:
        rows = rows_from_series(data.get(cik, {}), today)
        if rows:
            new[t] = rows; ok += 1
    json.dump(new, open(fp, "w", encoding="utf-8"), separators=(",", ":"))
    good = nframes >= 40 and ok >= sum(1 for t, _ in todo if t in fin) * 0.8
    os.makedirs(a.state, exist_ok=True)
    json.dump({"updated": dt.date.today().isoformat() if good else last, "fin": new},
              open(sp, "w", encoding="utf-8"), separators=(",", ":"))
    print(f"美股成長力道更新 {ok}/{len(todo)} 檔（SEC frames {nframes} 個檔）" + ("" if good else "（資料不足，下次再試）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
