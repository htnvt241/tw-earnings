#!/usr/bin/env python3
"""舊財報（fm_hist.json＝FinMind、history.json＝XQ）和共用財報（tw-stock-data）逐筆比對。只讀取，不改資料。
用法：python tools/compare_shared.py <tw-stock-data 資料夾>"""
import collections, glob, json, sys
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "data"
S = Path(sys.argv[1]) / "data" / "financials"
read = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
fm, hi = read(D / "fm_hist.json")["companies"], read(D / "history.json")["companies"]
pos = {f: i for i, f in enumerate(read(S / "index.json")["fields"])}
co = {p.stem: read(p)["q"] for p in (S / "co").glob("*.json")}
raw = {Path(p).stem: read(p) for p in glob.glob(str(S / "raw" / "*.json")) if Path(p).stem >= "2022Q3"}
idx = lambda k: int(k[:4]) * 4 + int(k[5]) - 1
back = lambda k, n: f"{(idx(k) - n) // 4}Q{(idx(k) - n) % 4 + 1}"
new = lambda c, k, f: (co.get(c, {}).get(k) or [None] * len(pos))[pos[f]]


def ytd(c, k, f):                                   # 年初累計
    r = raw.get(k, {}).get("rows", {}).get(c)
    return r[0][raw[k]["flow"].index(f)] if r else None


n, eps, why = collections.defaultdict(collections.Counter), collections.Counter(), collections.Counter()
for c, v in fm.items():
    for k, a in v["q"].items():
        for f, x in zip(("rev", "gp", "op", "eps"), a):
            y = new(c, k, f)
            if x is None or y is None:
                n[f]["都沒有" if x is y else "只有新" if x is None else "只有舊"] += 1
            elif abs(x - y) <= (0.011 if f == "eps" else 1):
                n[f]["相同"] += 1
            else:
                n[f]["不同"] += 1
                if f == "eps":                       # 裁判：歸屬母公司淨利 ÷ 季底股本 × 10
                    ni, cap = new(c, k, "nip"), new(c, k, "cap")
                    ni = new(c, k, "ni") if ni is None else ni
                    r = ni / cap * 10 if ni is not None and cap else None
                    eps["無法判斷" if r is None else "新較接近" if abs(r - y) < abs(r - x) else "舊較接近"] += 1
        if a[0] is not None and new(c, k, "rev") is None and c in co:
            t, h = ytd(c, k, "rev"), ytd(c, back(k, 2), "rev") if k[5] == "4" else 0
            why["舊資料其實是半年合計" if None not in (t, h) and abs(t - h - a[0]) <= 2 else
                "舊資料其實是全年合計" if t is not None and abs(t - a[0]) <= 2 else "其他"] += 1
print("FinMind 對 共用財報"); [print(" ", f, dict(x)) for f, x in n.items()]
print("EPS 不同時，和「淨利÷股本」比：", dict(eps)); print("只有舊資料有的季：", dict(why))

m, third, missing = collections.Counter(), collections.Counter(), collections.defaultdict(int)
for c, h in hi.items():
    for t in range(len(h["g"])):
        k = back(h["l"], t); rev = new(c, k, "rev")
        for f, z, i in (("gp", h["g"][t], 1), ("op", h["o"][t], 2)):
            y = new(c, k, f)
            y = y / rev * 100 if y is not None and rev else None
            if z is None or y is None:
                m["都沒有" if z is y else "只有新" if z is None else "只有舊"] += 1
                missing[c + str(h["n"])] += z is not None and "金融" not in (h["i"] or "")
            elif abs(z - y) <= 0.1:
                m["相同（差 0.1 個百分點內）"] += 1
            else:
                m["不同"] += 1; a = fm.get(c, {}).get("q", {}).get(k)
                q = a[i] / a[0] * 100 if a and a[0] and a[i] is not None else None
                third["FinMind 沒有" if q is None else "FinMind 支持新" if abs(q - y) <= 0.1 else "FinMind 支持 XQ" if abs(q - z) <= 0.1 else "三者不同"] += 1
print("XQ 毛利率、營益率 對 共用財報", dict(m)); print("不同時的第三方：", dict(third)); print("只有 XQ 有（非金融）：", {c: x for c, x in missing.items() if x})
