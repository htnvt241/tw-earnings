import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fetch_earnings as fe
import fetch_shared as fs


def rec(**k):
    r = {"id": "1|2026|3", "code": "1", "name": "測", "year": 2026, "quarter": 3, "rev": 1000, "gp": 200, "op": 50, "eps": 1.0}
    return {r["id"]: {**r, **k}}


class Revenue(unittest.TestCase):
    def fix(self, r, off=None, fm=None, fin=()):
        fe.fix_revenue(r, off or {}, fm or {}, fin)
        return r["1|2026|3"]

    def test_ok_untouched(self):
        r = self.fix(rec(), {"1|2026|3": 1005})
        self.assertEqual((r["rev"], "rev_raw" in r), (1000, False))

    def test_negative_gross_profit_is_normal(self):
        self.assertEqual(self.fix(rec(gp=-5000))["rev"], 1000)

    def test_decimal_uses_official(self):
        r = self.fix(rec(rev=1.59489), {"1|2026|3": 1594890})
        self.assertEqual((r["rev"], r["rev_raw"]), (1594890, 1.59489))

    def test_decimal_uses_history_sum(self):
        q = {"1": {f"2026Q{i}": [300, None, None, None] for i in (1, 2, 3)}}
        self.assertEqual(self.fix(rec(rev=1.5), fm=q)["rev"], 900)

    def test_unknown_blank_then_recovers(self):
        r = rec(rev=1.5)
        self.assertIsNone(self.fix(r)["rev"])
        self.assertEqual(self.fix(r, {"1|2026|3": 900})["rev"], 900)
        self.assertEqual(r["1|2026|3"]["rev_raw"], 1.5)

    def test_differs_from_official(self):
        self.assertEqual(self.fix(rec(rev=970), {"1|2026|3": 1000})["rev"], 1000)

    def test_finance_skipped(self):
        self.assertEqual(self.fix(rec(gp=5000), {"1|2026|3": 7}, fin={"1"})["rev"], 1000)


class Shared(unittest.TestCase):
    def test_check(self):
        old = {str(i): {"q": {"2026Q3": [1, 1, 1, 1]}} for i in range(2000)}
        fs.check(old, old)
        for bad in ({k: old[k] for k in list(old)[:1900]}, {k: {"q": {"2026Q3": [2, 1, 1, 1]}} for k in old}):
            with self.assertRaises(fs.DataError):
                fs.check(bad, old)


if __name__ == "__main__":
    unittest.main()
