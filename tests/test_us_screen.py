import unittest
from crawler.us_screen import parse_fund, roe_series, evaluate, merge_fund, fyk, clean_name, base_name


def ts(k, rows):
    return {"meta": {"type": [k]}, k: [{"asOfDate": d, "reportedValue": {"raw": v}} for d, v in rows]}


class TestUsScreen(unittest.TestCase):
    def test_fiscal_year_key(self):
        self.assertEqual(fyk("2026-01-25"), 2025)   # 1-2 月結束算前一年（NVDA、零售業）
        self.assertEqual(fyk("2025-05-31"), 2025)

    def test_parse(self):
        j = {"timeseries": {"result": [ts("annualNetIncome", [("2025-12-31", 10e6)]),
                                        ts("annualStockholdersEquity", [("2025-12-31", 50e6)]),
                                        ts("annualCashDividendsPaid", [("2025-12-31", -2e6)]),
                                        ts("annualRepurchaseOfCapitalStock", [("2025-12-31", -3e6)]),
                                        ts("quarterlyOrdinarySharesNumber", [("2026-03-31", 7e6)])]}}
        F, sh = parse_fund(j)
        self.assertEqual(F["2025"], ["2025-12-31", 10e6, 50e6, None, 2e6, 3e6])
        self.assertEqual(sh, [("2026-03-31", 7e6)])

    def test_roe_uses_average_equity_and_seed(self):
        F = {"2024": ["2024-12-31", 10, 100, 0, 0, 0], "2025": ["2025-12-31", 30, 200, 0, 0, 0]}
        self.assertEqual(roe_series(F, {"2024": 11, "2023": 15}, [2023, 2024, 2025]), [15, 11, 20.0])

    def test_evaluate_flags(self):
        F = {str(y): [f"{y}-12-31", 20e9, 100e9, 100e9 * (1.1 ** (y - 2019)), 1e9, 4e9] for y in range(2019, 2026)}
        ch = {"m": {"2026-04": (50.0, 50.0)}, "sp": []}
        e = evaluate(2026, F, {}, ch, 100e9)
        self.assertEqual(e["f"], "111"); self.assertEqual(e["rm"], 20.0); self.assertEqual(e["shy"], 5.0)
        e = evaluate(2026, {k: v for k, v in F.items() if k >= "2023"}, {}, ch, 100e9)
        self.assertEqual(e["f"][0], "-")             # 不到 5 年 ROE：不評估

    def test_merge_keeps_old_years(self):
        m = merge_fund({"2021": ["2021-12-31", 1, 2, 3, 0, 0]}, {"2025": ["2025-12-31", 5, 6, 7, None, 0]})
        self.assertEqual(sorted(m), ["2021", "2025"])

    def test_names(self):
        self.assertEqual(clean_name("Anthropic PBC Class A Common Stock"), "Anthropic PBC")
        self.assertEqual(base_name("Alphabet Inc. Class C Capital Stock"), base_name("Alphabet Inc."))


if __name__ == "__main__":
    unittest.main()


def test_mcap_at():
    from crawler.us_screen import mcap_at
    ch = {"m": {"2026-04": (76.31, 74.6)}, "p": 68.8, "sp": []}
    sh = [("2026-03-31", 1.223e9), ("2026-06-30", 1.251e9)]
    assert abs(mcap_at(ch, sh, 2026, 174.7e9) / 1e9 - 93.3) < 0.1      # Nasdaq 市值有錯時仍用股數
    assert abs(mcap_at(ch, [("2026-03-31", 1.223e6)], 2026, 80e9) / 1e9 - 88.7) < 0.1   # 股數單位錯才用 Nasdaq
    ch2 = {"m": {"2026-04": (100.0, 100.0)}, "p": 100.0, "sp": [("2026-04-15", 4.0)]}
    assert mcap_at(ch2, [("2026-03-31", 1e9)], 2026, 400e9) == 400e9   # 分割前的股數：乘上分割比例
    assert mcap_at(ch2, [("2026-03-31", 4e9)], 2026, 400e9) == 400e9   # 已調整過的股數


def test_fill_rev():
    from crawler.us_screen import fill_rev
    F = {"2025": ["2025-03-31", 1, 2, None, 0, 0], "2026": ["2026-03-31", 1, 2, 5e9, 0, 0]}
    fill_rev(F, [["2025-03", 4555, 1963, 655], ["2026-03", 4841, 2091, 775]])
    assert F["2025"][3] == 4555e6 and F["2026"][3] == 5e9


def test_seed_exact_min():
    from crawler.us_screen import seed_from_index
    D = {"meta": {"screen_date": "2026-04-30"}, "cols": ["c", "rm", "rh"],
         "rows": [["ATR", 11.895, [13, 12, 13, 16, 15]]]}
    assert seed_from_index(D)["ATR"]["2022"] == 11.895
