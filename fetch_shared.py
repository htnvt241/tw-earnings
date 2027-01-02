#!/usr/bin/env python3
"""讀共用財報（htnvt241/tw-stock-data 的 data/financials/co/），整理成 data/fin_hist.json，
供網頁的歷史單季毛利率、營益率、EPS，以及 fetch_earnings.py 推算單季 EPS 使用。不連網，要先把 tw-stock-data 下載到資料夾。

用法：
    python fetch_shared.py <tw-stock-data 資料夾>

格式：{"companies": {代號: {"q": {"2026Q3": [營收, 毛利, 營業利益（仟元）, EPS（元）]}}}}，只留最近 KEEP 季；null＝財報沒有，不可當 0。
共用財報還沒收的公司（例如剛上市櫃），沿用 data/fm_hist.json 的 FinMind 數字，標 "src": "FinMind"。
檢查不通過時不更新檔案，並以失敗結束；網頁繼續用舊檔。
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_earnings as fe  # noqa: E402

DATA = fe.OUT.parent
OUT = DATA / "fin_hist.json"
KEEP = 16
FIELDS = ("rev", "gp", "op", "eps")


class DataError(RuntimeError):
    pass


def read(p):
    return json.loads(Path(p).read_text(encoding="utf-8")) if Path(p).exists() else {}


def build(folder, fm, fin):
    """fm：FinMind 舊資料；fin：金融保險業代號（網站不列入，不收）"""
    files = sorted((Path(folder) / "data" / "financials" / "co").glob("*.json"))
    raw = {}
    for p in files:
        j = read(p)
        if j.get("unit") != "千元" or any(f not in j.get("fields", []) for f in FIELDS):
            raise DataError(f"{p.name} 的單位或欄位和預期不同")
        if p.stem not in fin:
            i = [j["fields"].index(f) for f in FIELDS]
            raw[p.stem] = {k: [v[x] for x in i] for k, v in j["q"].items()}
    if not raw:
        raise DataError("找不到共用財報檔案")
    last = max(k for q in raw.values() for k in q)
    n = int(last[:4]) * 4 + int(last[5]) - 1 - (KEEP - 1)
    first = f"{n // 4}Q{n % 4 + 1}"
    out = {}
    for c, q in raw.items():
        q = {k: v for k, v in sorted(q.items()) if k >= first and any(x is not None for x in v)}
        if q:
            out[c] = {"q": q}
    for c, v in fm.items():
        if c not in raw and c not in fin and v.get("q"):
            out[c] = {"q": {k: v["q"][k] for k in sorted(v["q"]) if k >= first}, "src": "FinMind"}
    return dict(sorted(out.items()))


def check(new, old):
    if len(new) < max(1800, len(old) * 0.99):
        raise DataError(f"只有 {len(new)} 家（舊檔 {len(old)} 家）")
    same = total = 0
    for c, v in old.items():
        for k, a in v["q"].items():
            b = new.get(c, {}).get("q", {}).get(k)
            if b is not None:
                total += 1
                same += a == b
    if total and same / total < 0.95:
        raise DataError(f"和舊檔相同的只有 {same / total:.1%}，太少了")


def main():
    if len(sys.argv) != 2:
        print("用法：python fetch_shared.py <tw-stock-data 資料夾>")
        return 1
    comp = read(DATA / "history.json").get("companies", {})
    fin = {c for c, v in comp.items() if "金融" in (v.get("i") or "")}
    old = read(OUT).get("companies", {})
    try:
        new = build(sys.argv[1], read(DATA / "fm_hist.json").get("companies", {}), fin)
        check(new, old)
    except DataError as e:
        print(f"::error::共用財報沒有更新：{e}")
        return 1
    print(f"共用財報 {len(new)} 家，其中沿用 FinMind {[c for c, v in new.items() if v.get('src')]}；{'有變動' if new != old else '沒有變動'}")
    if new != old:
        OUT.write_text(json.dumps({"updated_at": datetime.now(fe.TW).strftime("%Y-%m-%d %H:%M"),
                                   "note": "單季 [營業收入, 營業毛利, 營業利益]（仟元）、EPS（元）；來源 tw-stock-data（公開資訊觀測站）",
                                   "companies": new}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
