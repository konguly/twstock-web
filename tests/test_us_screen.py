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
