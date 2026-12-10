import unittest, datetime as dt
from crawler.us_fin import rows_from_facts, fyk


def fact(start, end, val, form="10-K", filed="2025-01-01"):
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed}


class TestUsFin(unittest.TestCase):
    def test_fiscal_year_key(self):
        self.assertEqual(fyk("2025-01-31"), 2024)   # 1 月底結帳算前一年
        self.assertEqual(fyk("2025-06-30"), 2025)

    def test_rows(self):
        facts = {"facts": {"us-gaap": {
            "Revenues": {"units": {"USD": [fact("2024-01-01", "2024-12-31", 1000e6),
                                           fact("2024-10-01", "2024-12-31", 300e6)]}},   # 季資料要排除
            "CostOfRevenue": {"units": {"USD": [fact("2024-01-01", "2024-12-31", 600e6)]}},
            "OperatingIncomeLoss": {"units": {"USD": [fact("2024-01-01", "2024-12-31", 150e6, filed="2025-01-01"),
                                                      fact("2024-01-01", "2024-12-31", 160e6, form="10-K/A", filed="2025-03-01")]}},
        }}}
        rows = rows_from_facts(facts, dt.date(2026, 1, 1))
        self.assertEqual(rows, [["2024-12", 1000, 400, 160]])   # 毛利＝營收−成本；更正後的年報優先


if __name__ == "__main__":
    unittest.main()
