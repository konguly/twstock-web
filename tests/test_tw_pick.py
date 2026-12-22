import datetime as dt
import os
import tempfile
import unittest

from crawler import build, scoring, tw_pick

CFG = scoring.merged_cfg({})


def fact(price=20.0, date="04/30", per="2026", roe=8.0, yld=5.0):
    return {"status": "ok", "frA": {"per": [per], "roe": [roe] * 5, "bv": [20.0]},
            "isA": {"per": [per], "rev": [95.0, 100.0]}, "px": {"price": price, "date": date, "yield_pct": yld}}


class T(unittest.TestCase):
    def run_pick(self, st, facts, day):
        return tw_pick.get_pick(st, facts, day, build.load_json, build.save_json)

    def test_seed(self):
        with tempfile.TemporaryDirectory() as st:
            p = self.run_pick(st, {}, dt.date(2026, 12, 23))
            self.assertEqual(p["year"], 2026)
            n = sum(tw_pick.judge(p, c, False, CFG)["ok"] for c in p["rows"])
            self.assertEqual(n, 47)

    def test_yearly_switch(self):
        with tempfile.TemporaryDirectory() as st:
            F = {str(1000 + i): fact() for i in range(200)}
            self.assertEqual(self.run_pick(st, F, dt.date(2027, 4, 30))["year"], 2026)   # 4 月還不換
            for f in F.values():
                f["px"] = {"price": 40.0, "date": "05/03", "yield_pct": 2.5}            # 5 月股價漲一倍
            p = self.run_pick(st, F, dt.date(2027, 5, 3))
            self.assertEqual(p["year"], 2027)
            j = tw_pick.judge(p, "1000", False, CFG)
            self.assertTrue(j["ok"]); self.assertEqual(j["p0"], 20.0)                    # 仍用 4/30 的價格
            self.assertAlmostEqual(j["rev"], -5.0)
            self.assertEqual(self.run_pick(st, F, dt.date(2027, 12, 1))["rows"]["1000"][0], 20.0)   # 之後不再變

    def test_price_still_april_on_first_may_run(self):
        with tempfile.TemporaryDirectory() as st:
            F = {str(1000 + i): fact(price=19, date="04/29") for i in range(200)}
            self.run_pick(st, F, dt.date(2027, 4, 29))
            for f in F.values(): f["px"].update(price=21, date="04/30")                  # 排程延遲到 5/1 才跑
            self.assertEqual(self.run_pick(st, F, dt.date(2027, 5, 1))["rows"]["1000"][0], 21)

    def test_incomplete_keeps_old(self):
        with tempfile.TemporaryDirectory() as st:
            F = {str(1000 + i): fact(per="2025") for i in range(200)}                    # 年報還沒出來
            self.run_pick(st, F, dt.date(2027, 4, 30))
            self.assertEqual(self.run_pick(st, F, dt.date(2027, 5, 3))["year"], 2026)

    def test_fin_and_missing(self):
        p = {"year": 2026, "date": "2026-04-30", "rows": {}}
        self.assertIsNone(tw_pick.judge(p, "2881", True, CFG)["ok"])
        self.assertIn("沒有評估", tw_pick.judge(p, "9999", False, CFG)["verdict"])


if __name__ == "__main__":
    unittest.main()
