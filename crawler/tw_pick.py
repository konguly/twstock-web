"""台股名單固定：每年 4/30 選一次，之後到隔年 4 月底都不變。

- 4 月的每次排程，把收盤價和殖利率記到 state/tw_apr.json（留到最後一個 4 月交易日的數字）。
- 5 月 1 日以後的第一次排程，用 4 月最後收盤價和上一年度年報重新選股，存到 state/tw_pick.json。
  資料不齊（4 月價格或年報不到 8 成）就沿用上次名單，下次排程再試。
- state 沒有名單時，用 data_ref/tw_pick_2026.json（2026/4/30，公開資訊觀測站年報＋證交所、櫃買收盤價）。

每檔存數值 [股價, 近5年最低ROE, PB, 殖利率, 營收成長]，通過與否依 config.json 的門檻計算。
"""
import os

from . import scoring

COLS = ("p0", "roe", "pb", "yld", "rev")
KEYS = ("roe", "pb", "yld", "rev")
MIN_OK = 0.8


def _april(px):
    """股價日期（MM/DD）是不是 4 月。"""
    try:
        return int(str(px.get("date") or "").split("/")[-2]) == 4
    except (ValueError, IndexError):
        return False


def snapshot(apr, facts, today):
    """把 4 月的收盤價記下來（5 月初若股價還停在 4 月底，也會記到）。"""
    if today.month not in (4, 5):
        return apr
    if not apr or apr.get("y") != today.year:
        if today.month != 4:
            return apr
        apr = {"y": today.year, "q": {}}
    for c, f in facts.items():
        px = (f or {}).get("px") or {}
        if _april(px) and px.get("price"):
            apr["q"][c] = [px["price"], px.get("yield_pct")]
    return apr


def _first(d, *keys):
    v = scoring._get(d, *keys) or []
    return v[0] if v else None


def values(f, price, yld, fy, n=5):
    """用 fy 年度的年報算一檔的數值；年報還沒出來回傳 None。"""
    fr, ia = f.get("frA") or {}, f.get("isA") or {}
    if str(_first(fr, "per")) != str(fy) or not price:
        return None
    roe = [scoring._num(v) for v in (fr.get("roe") or [])[:n]]
    rm = min(roe) if len(roe) == n and None not in roe else None
    bv = scoring._num(_first(fr, "bv"))
    rev = [scoring._num(v) for v in (ia.get("rev") or [])[:2]] if str(_first(ia, "per")) == str(fy) else []
    rg = (rev[0] / rev[1] - 1) * 100 if len(rev) == 2 and None not in rev and rev[1] > 0 else None
    return [price, rm, price / bv if bv and bv > 0 else None, scoring._num(yld), rg]


def screen(facts, apr, year):
    """回傳新名單；資料不齊回傳 None。"""
    q = (apr or {}).get("q") or {}
    if (apr or {}).get("y") != year:
        return None
    live = {c: f for c, f in facts.items() if f and f.get("status") == "ok"}
    rows = {}
    for c, f in live.items():
        if c in q:
            v = values(f, q[c][0], q[c][1], year - 1)
            if v:
                rows[c] = v
    if len(rows) < 100 or len(rows) < len(live) * MIN_OK:
        print(f"台股換股：資料還不齊（{len(rows)}/{len(live)} 檔），先沿用上次名單")
        return None
    return {"year": year, "date": f"{year}-04-30", "rows": rows}


def get_pick(state, facts, today, load, save, test=False):
    ap, pp = os.path.join(state, "tw_apr.json"), os.path.join(state, "tw_pick.json")
    pick = load(pp) or load("data_ref/tw_pick_2026.json")
    if test:
        return pick
    apr0 = load(ap)
    apr = snapshot(apr0, facts, today)
    if apr:
        save(ap, apr)
    if today.month >= 5 and pick["year"] < today.year:
        new = screen(facts, apr, today.year)
        if new:
            print(f"台股換股：{today.year} 年名單已更新")
            pick = new
    save(pp, pick)
    return pick


def judge(pick, code, is_fin, cfg):
    """這檔在固定名單裡的結果。f：1 通過 / 0 未過 / - 資料不足。"""
    v = pick["rows"].get(code)
    out = {"year": pick["year"], "date": pick["date"], "f": "----", "k": 0, "ok": False}
    if v:
        out.update(zip(COLS, v))
        lim = {"roe": (1, cfg["roe_min"]), "pb": (-1, cfg["pb_max"]),
               "yld": (1, cfg["yield_min"]), "rev": (1, cfg["rev_growth_min"])}
        out["f"] = "".join("-" if out[k] is None else "1" if (out[k] - lim[k][1]) * lim[k][0] >= 0 else "0" for k in KEYS)
        out["k"] = out["f"].count("1")
        out["ok"] = out["f"] == "1111"
    y = pick["year"]
    if is_fin:
        out["ok"], out["verdict"] = None, "金融保險業不適用本選股法"
    elif not v:
        out["verdict"] = f"{y}/4/30 時資料不足或尚未上市，沒有評估"
    elif out["ok"]:
        out["verdict"] = f"四項全過，列入 {y} 年名單"
    else:
        t = {c[0]: c[1] for c in scoring.CHECKS}
        bad = [t[k] for k, x in zip(KEYS, out["f"]) if x == "0"]
        na = [t[k] for k, x in zip(KEYS, out["f"]) if x == "-"]
        out["verdict"] = f"未入選 {y} 年名單（" + "；".join(
            ([("未通過：" + "、".join(bad))] if bad else []) + ([("資料不足：" + "、".join(na))] if na else [])) + "）"
    return out
