import unittest
from crawler.us_fin import parse, merge


def ts(k, rows):
    return {"meta": {"type": [k]}, k: [{"asOfDate": d, "reportedValue": {"raw": v}} for d, v in rows]}


class TestUsFin(unittest.TestCase):
    def test_parse(self):
        j = {"timeseries": {"result": [ts("annualOperatingRevenue", [("2025-09-27", 416161e6)]),
                                        ts("annualGrossProfit", [("2025-09-27", 195201e6)]),
                                        ts("annualOperatingIncome", [("2025-09-27", 133050e6)])]}}
        self.assertEqual(parse(j), {"2025-09": [416161, 195201, 133050]})

    def test_merge_only_newer_years(self):
        old = [["2024-12", 100, 40, 10], ["2025-12", 110, 45, 12]]
        new = {"2025-12": [999, 999, 999], "2026-12": [120, 50, 15]}   # 舊年度不覆蓋
        self.assertEqual(merge(old, new), old + [["2026-12", 120, 50, 15]])

    def test_merge_keeps_no_gross_profit(self):
        old = [["2025-12", 2530, None, 535]]                            # 原本沒有毛利（服務業）
        self.assertEqual(merge(old, {"2026-12": [2800, 900, 600]})[-1], ["2026-12", 2800, None, 600])

    def test_merge_new_listing(self):
        self.assertEqual(merge(None, {"2026-06": [50, 20, -5]}), [["2026-06", 50, 20, -5]])


if __name__ == "__main__":
    unittest.main()
