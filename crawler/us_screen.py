"""美股三條件自動換股（每年 4 月底資料，5 月 1 日以後的第一次排程自動跑）。

用法：python -m crawler.us_screen --site site --state state [--mode auto|compare|force]

- auto（每天排程）：
  1. 一週一次從 Yahoo 抓每家公司的年度財報（淨利、股東權益、營收、現金股利、買回庫藏股），
     存進 state/us_fund.json，逐年累積（Yahoo 只給最近 4 年，所以要自己存）。
     第一次跑時，把網站上 SEC 算出的歷年 ROE 存成起始資料（Yahoo 沒有的舊年度用它）。
  2. 每年 5 月 1 日以後的第一次排程：用 4/30 收盤價和上一個會計年度財報重新換股。
     名單從 Nasdaq 的股票清單補進新進前 1,500 大的公司，移除跌出或下市的公司。
     結果存在 state/us_index.json，之後每天複製到網站。換股時間和規則跟以前一樣，一年一次。
  3. 新上市（今年或去年上市、市值 30 億美元以上、美國本土、非金融）每週自動補進「全部股票」，不評估。
  4. 每天更新今年名單「4/30 至今」的報酬（關於頁的回測表）。
- compare：用 Yahoo 重算網站目前那一年的名單，和現有 SEC 數字對照，結果寫到 dev_out/，不改網站。
- force：立刻重新換股（測試用）。

SEC 會擋 GitHub 伺服器（403），所以這裡只用 Yahoo 和 Nasdaq。任何一步失敗都沿用上次的資料。
"""
import json, os, re, sys, time, datetime as dt, urllib.request, urllib.parse, argparse

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
TS = ("https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{}"
      "?type={}&period1={}&period2={}")
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{}?interval=1mo&period1={}&period2={}&events=div,split"
NASDAQ = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25&offset=0&download=true"
NASDAQ_H = dict(UA, Accept="application/json, text/plain, */*", Origin="https://www.nasdaq.com", Referer="https://www.nasdaq.com/")

ANN = ["annualNetIncome", "annualStockholdersEquity", "annualOperatingRevenue", "annualTotalRevenue",
       "annualCashDividendsPaid", "annualCommonStockDividendPaid",
       "annualRepurchaseOfCapitalStock", "annualCommonStockPayments"]
QSH = "quarterlyOrdinarySharesNumber"
CFG = {"roe_min": 12, "roe_years": 5, "shy_min": 4, "rev_min": 5}
COST = 0.002          # 回測的交易成本（和 tools/us/bt.py 相同）
UNIV = 1500           # 選股範圍：市值前 1,500 大
NEW_MIN = 3e9         # 新上市要 30 億美元以上
REFRESH_DAYS = 7
SLEEP = 0.15


# ---------- 小工具 ----------
def get(url, hdr=None, timeout=40):
    req = urllib.request.Request(url, headers=hdr or UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def getj(url, hdr=None, tries=2):
    err = None
    for k in range(tries):
        try:
            return json.loads(get(url, hdr))
        except Exception as e:
            err = e
            time.sleep(2)
    raise err


def ysym(t):
    return t.replace(".", "-").replace("/", "-")


def fyk(end):
    """會計年度結束日 -> 會計年度（3 月以後結束算當年，1-2 月結束算前一年；和 tools/us/build.py 相同）"""
    y, m = int(end[:4]), int(end[5:7])
    return y if m >= 3 else y - 1


def load(p, default=None):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def dump(o, p):
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


def row_get(D, r, k):
    i = D["cols"].index(k)
    return r[i] if r is not None and i < len(r) else None


def to_row(D, o):
    r = [o.get(c) for c in D["cols"]]
    while r and r[-1] is None: r.pop()
    return r


# ---------- Yahoo 年度財報 ----------
def parse_fund(j):
    """Yahoo 回應 -> ({會計年度: [結束日, 淨利, 權益, 營收, 股利, 買回]}, [(日期, 股數)])，金額單位：美元"""
    by, sh = {}, []
    for s in (j.get("timeseries") or {}).get("result") or []:
        k = (s.get("meta") or {}).get("type", [None])[0]
        for v in s.get(k) or []:
            if not v or not v.get("asOfDate"): continue
            raw = (v.get("reportedValue") or {}).get("raw")
            if raw is None: continue
            if k == QSH: sh.append((v["asOfDate"], raw)); continue
            by.setdefault(v["asOfDate"], {})[k] = raw
    out = {}
    for end, m in by.items():
        div = m.get("annualCashDividendsPaid", m.get("annualCommonStockDividendPaid"))
        bb = m.get("annualRepurchaseOfCapitalStock", m.get("annualCommonStockPayments"))
        rec = [end, m.get("annualNetIncome"), m.get("annualStockholdersEquity"), m.get("annualOperatingRevenue", m.get("annualTotalRevenue")),
               abs(div) if div is not None else None, abs(bb) if bb is not None else None]
        if all(x is None for x in rec[1:4]): continue
        y = str(fyk(end))
        if y not in out or end > out[y][0]: out[y] = rec
    return out, sorted(sh)


def fetch_fund(t, year0, shares=False):
    types = ANN + ([QSH] if shares else [])
    p1 = int(dt.datetime(year0, 1, 1).timestamp()); p2 = int(time.time())
    return parse_fund(getj(TS.format(urllib.parse.quote(ysym(t)), ",".join(types), p1, p2)))


def fill_rev(Ft, fin_t):
    """Yahoo 少數公司缺營收：用成長力道（us_fin，單位百萬美元）同一會計年度的營收補上"""
    rv = {}
    for r in fin_t or []:
        try: y, m = int(r[0][:4]), int(r[0][5:7])
        except (ValueError, TypeError, IndexError): continue
        if r[1] is not None: rv[str(y if m >= 3 else y - 1)] = r[1] * 1e6
    for y, rec in Ft.items():
        if rec[3] is None and y in rv: rec[3] = rv[y]


def merge_fund(old, new):
    """同一會計年度用新的覆蓋（公司可能重編；新的缺欄位就留舊的），舊年度保留"""
    m = dict(old or {})
    for y, r in new.items():
        o = m.get(y)
        m[y] = [r[i] if r[i] is not None or not o else o[i] for i in range(len(r))]
    return m


# ---------- 股價 ----------
def fetch_chart(t, y0):
    p1 = int(dt.datetime(y0, 1, 1).timestamp()); p2 = int(time.time())
    j = getj(CHART.format(urllib.parse.quote(ysym(t)), p1, p2))
    r = (j.get("chart") or {}).get("result") or []
    if not r: return None
    r = r[0]; ts = r.get("timestamp") or []
    ind = r.get("indicators") or {}
    close = ((ind.get("quote") or [{}])[0].get("close")) or [None] * len(ts)
    adj = ((ind.get("adjclose") or [{}])[0].get("adjclose")) or [None] * len(ts)
    m = {}
    for i, x in enumerate(ts):
        d = dt.datetime.fromtimestamp(x, dt.timezone.utc).date()
        if close[i]: m[f"{d.year}-{d.month:02d}"] = (close[i], adj[i] or close[i])
    sp = [(dt.datetime.fromtimestamp(int(v["date"]), dt.timezone.utc).date().isoformat(), v["numerator"] / v["denominator"])
          for v in ((r.get("events") or {}).get("splits") or {}).values()]
    meta = r.get("meta") or {}
    last = meta.get("regularMarketTime") or 0
    first = meta.get("firstTradeDate")
    return {"m": m, "sp": sp, "p": meta.get("regularMarketPrice"),
            "last": dt.datetime.fromtimestamp(last, dt.timezone.utc).date().isoformat() if last else None,
            "first": dt.datetime.fromtimestamp(first, dt.timezone.utc).date().isoformat() if first else None}


def split_after(ch, d):
    s = 1.0
    for sd, r in ch["sp"]:
        if sd > d: s *= r
    return s


# ---------- 計算 ----------
def roe_series(F, seed, years):
    """F: {會計年度: rec}；seed: {會計年度: SEC ROE}。每年 ROE＝淨利÷平均股東權益；
    缺前一年權益時優先用 SEC 的數字。找不到為 None，權益 ≤0 為 -999。"""
    out = []
    for y in years:
        q, p = F.get(str(y)), F.get(str(y - 1))
        v = None
        if q and q[1] is not None and q[2] is not None:
            if p and p[2] is not None and p[2] > 0:
                eq = (q[2] + p[2]) / 2
                v = q[1] / eq * 100 if eq > 0 else -999.0
            elif str(y) in seed: v = seed[str(y)]
            else: v = q[1] / q[2] * 100 if q[2] > 0 else -999.0
        elif str(y) in seed:
            v = seed[str(y)]
        out.append(v)
    return out


def mcap_at(ch, shares, Y, nq_mc=None):
    """4/30 市值＝4/30 前最近一季的股數 × 4/30 股價。
    股數日之後有股票分割時，Yahoo 的股數有的已回溯調整、有的沒有，兩種都算，
    挑和「Nasdaq 目前市值 × 4/30 股價 ÷ 目前股價」最接近的。
    沒有分割就直接用股數 × 股價（Nasdaq 的市值偶爾有錯，也可能是之後合併增資的股數），
    除非差到 4 倍以上（股數單位有誤），才改用 Nasdaq 換算的。"""
    apr = ch["m"].get(f"{Y}-04") if ch else None
    if not apr: return None
    ref = nq_mc * apr[0] / ch["p"] if nq_mc and ch.get("p") else None
    sh = [s for s in (shares or []) if s[0] <= f"{Y}-04-30" and s[1]]
    if not sh: return ref
    d, n = sh[-1]
    sp = split_after(ch, d)
    if abs(sp - 1) < 1e-6:
        m = apr[0] * n
        return m if not ref or 0.25 < m / ref < 4 else ref
    opts = [apr[0] * n, apr[0] * n * sp]
    if not ref: return min(opts)
    best = min(opts, key=lambda m: abs(m / ref - 1))
    return best if 0.6 < best / ref < 1.6 else ref


def evaluate(Y, F, seed, ch, mcap):
    """這檔股票 Y 年換股的各欄位。F：年度財報；seed：SEC ROE；ch：月股價；mcap：4/30 市值（美元）"""
    lo, hi = f"{Y-1}-03-01", f"{Y}-02-15"
    cur, prev = F.get(str(Y - 1)), F.get(str(Y - 2))
    if cur and not (lo <= cur[0] <= hi): cur = None
    apr = ch["m"].get(f"{Y}-04") if ch else None
    o = {"fy_end": cur[0] if cur else None, "p0": round(apr[0], 2) if apr else None,
         "mcap": round(mcap / 1e9, 1) if mcap else None}
    roes = roe_series(F, seed, range(Y - 5, Y))
    o["rh"] = [None if v is None else (v if v < -900 else round(v)) for v in roes]
    o["n_roe"] = n = sum(v is not None for v in roes)
    rm = min(roes) if n == 5 else None
    o["rm"] = round(rm, 3) if rm is not None else None
    shy = ((cur[4] or 0) + (cur[5] or 0)) / mcap * 100 if cur and mcap else None
    rg = (cur[3] / prev[3] - 1) * 100 if cur and prev and cur[3] and prev[3] and prev[3] > 0 else None
    o["shy"] = round(shy, 4) if shy is not None else None
    o["rg"] = round(rg, 3) if rg is not None else None
    if cur:
        o["div"], o["bb"] = round((cur[4] or 0) / 1e6), round((cur[5] or 0) / 1e6)
        o["rev"] = round(cur[3] / 1e6) if cur[3] else None
        o["rev0"] = round(prev[3] / 1e6) if prev and prev[3] else None
    if rm is not None: f0 = "1" if rm >= CFG["roe_min"] else "0"
    else: f0 = "0" if any(v is not None and v < CFG["roe_min"] for v in roes) else "-"   # 已有一年不到 12% 就不用等滿 5 年
    f1 = "0" if shy is None else ("1" if shy >= CFG["shy_min"] else "0")
    f2 = "0" if rg is None else ("1" if rg >= CFG["rev_min"] else "0")
    o["f"] = f0 + f1 + f2
    return o


# ---------- Nasdaq 股票清單 ----------
BAD_NAME = re.compile(r"warrant|\bunits?\b|preferred|depositary|\bnotes?\b|\brights?\b|debenture|\btrust\b|\bfund\b|\betf\b|\bacquisition\b", re.I)


def clean_name(n):
    n = re.sub(r"\s+(Class [A-Z]\s+)?(Common Stock|Ordinary Shares|Common Shares|Capital Stock).*$", "", n or "", flags=re.I)
    return n.strip()


def base_name(n):
    n = clean_name(n).lower()
    n = re.sub(r"[.,()]|\b(inc|corp|corporation|co|company|ltd|plc|holdings?|group|class [a-z]|the)\b", " ", n)
    return " ".join(n.split())


def fetch_nasdaq():
    j = getj(NASDAQ, NASDAQ_H, tries=3)
    out = {}
    for r in j["data"]["rows"]:
        s = (r.get("symbol") or "").strip()
        if not s or "^" in s: continue
        s = s.replace("/", "-")
        try: mc = float(r.get("marketCap") or 0)
        except ValueError: mc = 0
        out[s] = {"n": r.get("name") or "", "mc": mc, "country": r.get("country") or "", "sector": r.get("sector") or "",
                  "ind": r.get("industry") or "", "ipo": (r.get("ipoyear") or "").strip()}
    if len(out) < 3000: raise RuntimeError(f"Nasdaq 清單只有 {len(out)} 檔")
    return out


IND_MAP = [("Semiconductor", "半導體"), ("Prepackaged Software", "軟體"), ("Computer Software", "軟體"), ("EDP Services", "資訊服務"),
           ("Computer Communications", "網通設備"), ("Telecommunications Equipment", "網通設備"), ("Computer Manufacturing", "電腦硬體"),
           ("Computer peripheral", "電腦硬體"), ("Biotechnology", "生技"), ("Pharmaceutical", "製藥"), ("Medical/Dental Instruments", "醫材"),
           ("Medical Specialities", "醫材"), ("Hospital", "醫療服務"), ("Medical/Nursing", "醫療服務"),
           ("Oil & Gas Production", "石油天然氣"), ("Integrated oil", "石油天然氣"), ("Oil Refining", "石油煉製"),
           ("Oil/Gas Transmission", "管線運輸"), ("Natural Gas Distribution", "天然氣"), ("Electric Utilities", "電力"),
           ("Power Generation", "電力"), ("Water Supply", "公用事業"), ("Aerospace", "航太國防"), ("Military", "航太國防"),
           ("Auto Manufacturing", "汽車"), ("Auto Parts", "汽車零件"), ("Restaurants", "餐飲"), ("Catalog/Specialty Distribution", "電商零售"),
           ("Homebuilding", "營建"), ("Engineering & Construction", "工程營造"), ("Industrial Machinery", "機械設備"),
           ("Major Chemicals", "化學"), ("Industrial Specialties", "化學"), ("Agricultural Chemicals", "化學肥料"),
           ("Package Goods/Cosmetics", "日用品"), ("Beverages", "食品飲料"), ("Food", "食品飲料"), ("Meat/Poultry", "食品飲料"),
           ("Steel", "鋼鐵金屬"), ("Metal Fabrications", "金屬製品"), ("Mining", "金屬礦業"), ("Precious Metals", "金屬礦業"),
           ("Telecommunications", "電信媒體"), ("Cable", "電信媒體"), ("Broadcasting", "電信媒體"), ("Movies", "影視娛樂"),
           ("Hotels", "旅館"), ("Trucking", "貨運倉儲"), ("Air Freight", "貨運倉儲"), ("Railroads", "鐵路運輸"), ("Marine", "航運"),
           ("Airlines", "航空"), ("Electrical Products", "電子電機"), ("Electronic Components", "電子電機"),
           ("Business Services", "商業服務軟體"), ("Professional Services", "商業服務軟體"), ("Advertising", "商業服務軟體"),
           ("Department", "百貨零售"), ("Clothing", "服飾零售"), ("Apparel", "成衣"), ("Retail", "其他零售"),
           ("Containers/Packaging", "造紙包裝"), ("Paper", "造紙包裝"), ("Building", "營建"), ("Education", "教育"),
           ("Recreational", "休閒娛樂"), ("Amusement", "休閒娛樂")]


def ind_zh(s):
    for k, v in IND_MAP:
        if k.lower() in (s or "").lower(): return v
    return "其他"


def is_fin(x):
    return x["sector"] in ("Finance", "Real Estate") or "Real Estate Investment Trust" in x["ind"]


def candidates(NQ, have):
    """Nasdaq 清單裡、目前名單沒有的美國本土非金融普通股。同一家公司多種股票只留市值大的。"""
    hb = {base_name(v) for v in have.values()}
    best = {}
    for s, x in NQ.items():
        if s in have or x["country"] != "United States" or is_fin(x) or BAD_NAME.search(x["n"]) or x["mc"] <= 0: continue
        b = base_name(x["n"])
        if b in hb: continue
        if b not in best or x["mc"] > NQ[best[b]]["mc"]: best[b] = s
    return set(best.values())


def cutoff_mcap(NQ, rows_syms):
    """前 1,500 大的市值門檻（含金融股：和 SEC 版一樣先排名、再排除金融）"""
    v = sorted((x["mc"] for s, x in NQ.items() if (x["country"] == "United States" or s in rows_syms)
                and not BAD_NAME.search(x["n"]) and x["mc"] > 0), reverse=True)
    return v[UNIV - 1] if len(v) >= UNIV else (v[-1] if v else 0)


def is_recent_ipo(x, Y):
    return bool(x) and x["ipo"].isdigit() and int(x["ipo"]) >= Y - 4


# ---------- 狀態 ----------
def seed_from_index(D):
    """網站上 SEC 算的 ROE（四捨五入到整數）當作 Yahoo 沒有的舊年度"""
    Y = int(D["meta"]["screen_date"][:4]); out = {}
    for r in D["rows"]:
        rh, rm = row_get(D, r, "rh"), row_get(D, r, "rm")
        if not rh: continue
        o = {str(Y - 5 + i): v for i, v in enumerate(rh) if v is not None}
        if rm is not None and rm > -900:            # 最低那一年用沒四捨五入的數字，免得 11.6% 被當成 12%
            for y, v in o.items():
                if v > -900 and round(v) == round(rm): o[y] = round(rm, 3)
        out[r[0]] = o
    return out


def refresh_fund(FS, syms, force=False, FIN=None):
    """一週一次更新 state 的年度財報。回傳 True 表示這次有抓。"""
    last = FS.get("updated")
    if last and not force and (dt.date.today() - dt.date.fromisoformat(last)).days < REFRESH_DAYS:
        return False
    F = FS.setdefault("f", {}); ok = fails = 0; y0 = dt.date.today().year - 8
    for i, t in enumerate(syms):
        try:
            new, _ = fetch_fund(t, y0); ok += 1
            if new: F[t] = merge_fund(F.get(t), new)
            if t in F and FIN: fill_rev(F[t], FIN.get(t))
        except Exception as e:
            fails += 1
            if fails <= 3: print("Yahoo 財報:", t, repr(e)[:120], flush=True)
            if i >= 20 and ok == 0:
                print("Yahoo 連不上，停止"); break
        time.sleep(SLEEP)
    if ok >= len(syms) * 0.8: FS["updated"] = dt.date.today().isoformat()
    print(f"美股年度財報更新：抓到 {ok}/{len(syms)} 檔" + ("" if ok >= len(syms) * 0.8 else "（不到 8 成，下次再試）"))
    return True


# ---------- 換股 ----------
def screen(Y, D, FS, NQ=None, limit=None, FIN=None):
    """用 Yahoo 財報重新換股。D：目前的網站名單；回傳新的網站名單（同格式）和明細。"""
    seed = FS.get("seed", {}); F = FS.setdefault("f", {}); skip = FS.setdefault("skip", {})
    old = {r[0]: r for r in D["rows"]}
    cut = cutoff_mcap(NQ, set(old)) if NQ else 0
    adds = []
    if NQ:
        for s in candidates(NQ, {t: row_get(D, r, "n") or "" for t, r in old.items()}):
            x = NQ[s]
            if s in skip: continue
            if (is_recent_ipo(x, Y) and x["mc"] >= NEW_MIN * 0.8) or x["mc"] >= cut * 0.8: adds.append(s)
        print(f"Nasdaq 清單 {len(NQ)} 檔；前 {UNIV} 大門檻約 {cut/1e9:.1f}B 美元；候選新公司 {len(adds)} 檔")
    todo = list(old) + sorted(adds)
    if limit: todo = todo[:limit]
    out, info, ok, alive_cut = [], {}, 0, (dt.date.today() - dt.timedelta(days=30)).isoformat()
    for i, t in enumerate(todo):
        r0 = old.get(t)
        try:
            new, shares = fetch_fund(t, Y - 8, shares=True)
            if new: F[t] = merge_fund(F.get(t), new)
            if t in F and FIN: fill_rev(F[t], FIN.get(t))
            time.sleep(SLEEP)
            ch = fetch_chart(t, Y - 1)
            ok += 1
        except Exception as e:
            if i < 5 or ok == 0: print("Yahoo:", t, repr(e)[:120], flush=True)
            if i >= 20 and ok == 0: raise RuntimeError("Yahoo 連不上")
            time.sleep(SLEEP)
            if r0 is not None:                      # 抓不到就原樣保留，不要因為一時連不上就刪掉
                out.append({c: row_get(D, r0, c) for c in D["cols"]})
            continue
        time.sleep(SLEEP)
        nq = (NQ or {}).get(t)
        ipo = row_get(D, r0, "ipo") if r0 is not None else (((ch or {}).get("first") or nq["ipo"]) if is_recent_ipo(nq, Y) else None)
        if (ch is None or not ch.get("last") or ch["last"] < alive_cut) and Y == dt.date.today().year:
            print("移除（查不到最近股價，可能已下市或被併購）:", t); continue
        mcap = mcap_at(ch, shares, Y, nq["mc"] if nq else None)
        e = evaluate(Y, F.get(t, {}), seed.get(t, {}), ch, mcap)
        info[t] = e
        mc = mcap or 0
        if ipo and e["n_roe"] >= 5: ipo = None          # 滿 5 年財報：開始評估
        if r0 is None:
            if ipo and mc < NEW_MIN: continue
            if not ipo:
                if mc < cut: continue
                pa = ch["m"].get(f"{Y-1}-04") if ch else None
                if not pa or not ch["m"].get(f"{Y}-04") or mc * pa[0] / ch["m"][f"{Y}-04"][0] >= cut:
                    skip[t] = Y; continue
        elif NQ and not ipo and mc and mc < cut * 0.8:
            print(f"移除（市值 {mc/1e9:.1f}B，跌出前 {UNIV} 大）:", t); continue
        row = {c: row_get(D, r0, c) for c in D["cols"]} if r0 is not None else {c: None for c in D["cols"]}
        if r0 is None: row.update(c=t, n=clean_name(nq["n"]), i=ind_zh(nq["ind"]))
        row.update(p0=e["p0"], rm=e["rm"], shy=e["shy"], rg=e["rg"], mcap=e["mcap"], f=e["f"], fy_end=e["fy_end"],
                   rh=e["rh"] if any(v is not None for v in e["rh"]) else None, ipo=ipo)
        if ch and ch.get("p"): row["p"] = round(ch["p"], 2)
        for k in ("div", "bb", "rev", "rev0"): row[k] = e.get(k) if e["f"] == "111" and not ipo else None
        if ipo: row["rm"] = None
        out.append(row)
    if ok < len(todo) * 0.8:
        raise RuntimeError(f"Yahoo 只抓到 {ok}/{len(todo)} 檔，不換股")
    rows = [to_row(D, o) for o in out]
    meta = dict(D["meta"]); meta.update(screen_date=f"{Y}-04-30", n=len(rows), config=CFG,
                                       n_ok=sum(1 for o in out if o["f"] == "111" and not o.get("ipo")),
                                       n_new=sum(1 for o in out if o.get("ipo")), source="yahoo")
    print(f"美股換股 {Y}：{len(rows)} 檔，入選 {meta['n_ok']} 檔，新上市 {meta['n_new']} 檔（Yahoo 抓到 {ok}/{len(todo)}）")
    return {"meta": meta, "cols": D["cols"], "rows": rows}, info


# ---------- 回測表 ----------
def picks(D):
    return [r[0] for r in D["rows"] if row_get(D, r, "f") == "111" and not row_get(D, r, "ipo")]


def period_ret(syms, y0, y1m):
    """等權重報酬（含股利，扣成本；不到 10 檔時空的部分放現金）：y0 年 4 月 → y1m（YYYY-MM）。回傳 [本方法, SPY, 檔數]（%）"""
    rets, spy = [], None
    for t in syms + ["SPY"]:
        try: ch = fetch_chart(t, y0)
        except Exception: ch = None
        time.sleep(SLEEP)
        if not ch: continue
        a0 = ch["m"].get(f"{y0}-04")
        ks = sorted(k for k in ch["m"] if f"{y0}-04" < k <= y1m)
        if not a0 or not ks: continue
        r = ch["m"][ks[-1]][1] / a0[1] - 1
        if t == "SPY": spy = r
        else: rets.append(r)
    if not rets or spy is None: return None
    w = min(1, len(syms) / 10)
    return [round((w * sum(rets) / len(rets) - COST * w) * 100, 1), round(spy * 100, 1), len(syms)]


def update_backtest(D, prevD=None):
    """新的換股年：補上前一年的完整報酬；每天更新今年 4/30 至今的報酬。"""
    Y = int(D["meta"]["screen_date"][:4])
    yrs = dict(D["meta"].get("backtest", {}).get("years", {}))
    now = dt.date.today()
    if prevD is not None:
        r = period_ret(picks(prevD), Y - 1, f"{Y}-04")
        if r: yrs[str(Y - 1)] = r
    r = period_ret(picks(D), Y, f"{now.year}-{now.month:02d}")
    yrs[str(Y)] = r or yrs.get(str(Y)) or [0.0, 0.0, len(picks(D))]
    D["meta"].setdefault("backtest", {})["years"] = yrs


# ---------- 新上市（每週） ----------
def add_new_listings(D, NQ, skip=None):
    have = {r[0]: (row_get(D, r, "n") or "") for r in D["rows"]}
    have.update({s: "" for s in (skip or {})})
    yr = dt.date.today().year; added = []
    for s in sorted(candidates(NQ, have)):
        x = NQ[s]
        if not (x["ipo"].isdigit() and int(x["ipo"]) >= yr - 1 and x["mc"] >= NEW_MIN): continue
        try: ch = fetch_chart(s, yr - 1)                 # 上市日和目前股價
        except Exception: ch = None
        time.sleep(SLEEP)
        if ch and ch.get("first") and ch["first"][:4] < str(yr - 1): continue   # 早就上市（例如轉板），不算新上市
        row = {c: None for c in D["cols"]}
        row.update(c=s, n=clean_name(x["n"]), i=ind_zh(x["ind"]), mcap=round(x["mc"] / 1e9, 1), f="---",
                   ipo=(ch or {}).get("first") or x["ipo"], p=round(ch["p"], 2) if ch and ch.get("p") else None)
        D["rows"].append(to_row(D, row)); added.append(s)
    if added:
        D["meta"]["n"] = len(D["rows"]); D["meta"]["n_new"] = (D["meta"].get("n_new") or 0) + len(added)
    print("新上市補進：" + (", ".join(added) if added else "沒有"))
    return added


# ---------- 對照（開發用） ----------
def compare(D, new, info, FS):
    old = {r[0]: r for r in D["rows"]}; nw = {r[0]: r for r in new["rows"]}
    L = {"same_f": 0, "diff_f": [], "rm": [], "shy": [], "rg": [], "mcap": [], "roe_year": [], "missing": [], "dropped": [], "added": []}
    seed = FS.get("seed", {}); F = FS.get("f", {})
    for t, r in old.items():
        if t not in nw: L["dropped"].append(t); continue
        q = nw[t]
        if row_get(D, r, "ipo"): continue
        fo, fn = row_get(D, r, "f"), row_get(new, q, "f")
        if fo == fn: L["same_f"] += 1
        else: L["diff_f"].append([t, fo, fn])
        for k in ("rm", "shy", "rg", "mcap"):
            a, b = row_get(D, r, k), row_get(new, q, k)
            if a is None or b is None:
                if a is not None: L["missing"].append([t, k])
                continue
            d = (b - a) if k != "mcap" else ((b / a - 1) * 100 if a else 0)
            L[k].append([t, a, b, round(d, 2)])
        for y, v in seed.get(t, {}).items():                   # 每一年的 ROE：只比 Yahoo 自己算得出來的年度
            q1, p1 = F.get(t, {}).get(y), F.get(t, {}).get(str(int(y) - 1))
            if v is None or v < -900 or not q1 or not p1 or q1[1] is None or not q1[2] or not p1[2] or q1[2] <= 0 or p1[2] <= 0: continue
            yv = q1[1] / ((q1[2] + p1[2]) / 2) * 100
            L["roe_year"].append([t, y, v, round(yv, 1), round(yv - v, 1)])
    L["added"] = [t for t in nw if t not in old]
    po, pn = set(picks(D)), set(picks(new))
    print(f"三項結果相同 {L['same_f']} 檔、不同 {len(L['diff_f'])} 檔；入選：SEC {len(po)}、Yahoo {len(pn)}、兩邊都有 {len(po & pn)}")
    print("只在 SEC 入選：", sorted(po - pn)); print("只在 Yahoo 入選：", sorted(pn - po))
    ks = ("f", "rm", "shy", "rg", "mcap", "fy_end")
    for t in sorted(po ^ pn) + [x[0] for x in L["diff_f"] if x[0] not in po ^ pn][:60]:
        a = [row_get(D, old[t], k) for k in ks] if t in old else None
        b = [row_get(new, nw[t], k) for k in ks] if t in nw else None
        print("  ", t, "SEC", a, "Yahoo", b, "SEC ROE", seed.get(t), "Yahoo ROE", (info.get(t) or {}).get("rh"))
    for k, tol in (("rm", 1), ("shy", 0.5), ("rg", 1), ("mcap", 15), ("roe_year", 1)):
        v = L[k]; big = sorted([x for x in v if abs(x[-1]) > tol], key=lambda x: -abs(x[-1]))
        print(f"{k}: {len(v)} 筆可比，差距超過 {tol} 的 {len(big)} 筆；例：{big[:15]}")
    print("缺資料：", len(L["missing"]), L["missing"][:20])
    print("會被移除：", len(L["dropped"]), L["dropped"][:60]); print("會加入：", len(L["added"]), L["added"][:80])
    L["po_only"], L["pn_only"] = sorted(po - pn), sorted(pn - po)
    dump(L, "dev_out/compare.json"); dump(new, "dev_out/index_yahoo.json"); dump(info, "dev_out/info.json")


# ---------- 主程式 ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="site"); ap.add_argument("--state", default="state")
    ap.add_argument("--mode", default="auto"); ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    ip = os.path.join(a.site, "us", "index.json")
    sp_i, sp_f = os.path.join(a.state, "us_index.json"), os.path.join(a.state, "us_fund.json")
    docs = load(ip); st = load(sp_i)
    use_state = bool(st) and st["meta"]["screen_date"] >= docs["meta"]["screen_date"]
    D = st if use_state else docs
    FS = load(sp_f, {})
    FIN = (load(os.path.join(a.state, "us_fin.json"), {}) or {}).get("fin") or load(os.path.join(a.site, "us", "fin.json"), {})
    if "seed" not in FS: FS["seed"] = seed_from_index(docs)
    today = dt.date.today()
    target = today.year if today >= dt.date(today.year, 5, 1) else today.year - 1
    mode = a.mode or "auto"

    if mode.startswith("probe:"):                 # 開發用：印出幾檔的原始資料
        NQ = fetch_nasdaq(); Y = int(docs["meta"]["screen_date"][:4])
        for t in mode[6:].split(","):
            new, shares = fetch_fund(t, Y - 8, shares=True); ch = fetch_chart(t, Y - 1)
            if ch: print(t, "monthly", sorted(ch["m"].items())[-10:], "last", ch["last"])
            print(t, "Nasdaq", NQ.get(t), "\n  shares", shares[-6:] if shares else None,
                  "\n  apr", ch["m"].get(f"{Y}-04") if ch else None, "now", ch and ch["p"], "splits", ch and ch["sp"],
                  "\n  fund", {k: new[k] for k in sorted(new)[-3:]},
                  "\n  mcap", mcap_at(ch, shares, Y, (NQ.get(t) or {}).get("mc")))
        return 0

    if mode == "compare":
        Y = int(docs["meta"]["screen_date"][:4])
        try: NQ = fetch_nasdaq()
        except Exception as e: print("Nasdaq 清單抓不到：", repr(e)[:150]); NQ = None
        new, info = screen(Y, docs, FS, NQ, limit=a.limit or None, FIN=FIN)
        compare(docs, new, info, FS)
        return 0

    changed = False
    if mode == "force" or int(D["meta"]["screen_date"][:4]) < target:
        Y = target if mode != "force" else max(target, int(D["meta"]["screen_date"][:4]))
        print(f"美股換股：{D['meta']['screen_date']} → {Y}-04-30")
        new, _ = screen(Y, D, FS, fetch_nasdaq(), FIN=FIN)
        prev = D if int(D["meta"]["screen_date"][:4]) < Y else None
        update_backtest(new, prev)
        D, changed = new, True
    else:
        if refresh_fund(FS, [r[0] for r in D["rows"]], FIN=FIN):
            try:
                if add_new_listings(D, fetch_nasdaq(), FS.get("skip")): changed = True
            except Exception as e:
                print("Nasdaq 清單抓不到，新上市下週再補：", repr(e)[:150])
        try: update_backtest(D)
        except Exception as e: print("今年報酬更新失敗：", repr(e)[:150])
        print(f"美股換股：沿用 {D['meta']['screen_date']} 的名單，{target + 1}-05-01 之後的第一次排程自動換股")
    dump(FS, sp_f)
    if changed or use_state: dump(D, sp_i)
    dump(D, ip)
    return 0


if __name__ == "__main__":
    sys.exit(main())
