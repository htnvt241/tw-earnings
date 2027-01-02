#!/usr/bin/env python3
"""用 FinMind 回補各公司近 12 季的單季數字（營收、營業毛利、營業利益、EPS），存到 data/fm_hist.json，
再重算 data/earnings.json 的單季 EPS（eps_q）。

每次只查一部分公司（預設 300 家），FinMind 額度用完就停，下次接著補：
  (1) 還沒查過的公司優先；
  (2) 已查過、但還沒有自己最新公告那一季、且上次查詢超過 REFRESH_DAYS 天的公司，再查一次（取得正式單季數字）。
金融保險業不查（網站不列入）。需要環境變數 FINMIND_TOKEN（GitHub Secrets）。只用標準函式庫。

用法：
    python fetch_finmind.py                  # 正式執行
    python fetch_finmind.py --budget 50      # 只查 50 家
    python fetch_finmind.py --file x.json    # 測試：所有公司都讀這個本機回應檔
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_earnings as fe  # noqa: E402

API = "https://api.finmindtrade.com/api/v4/data"
HIST = fe.OUT.parent / "history.json"
FM = fe.OUT.parent / "fm_hist.json"
KEEP = 12            # 每家保留最近幾季
REFRESH_DAYS = 20    # 已查過的公司，至少隔幾天才重查
PAUSE = 0.5          # 每次請求間隔（秒）
RUN_LIMIT = 25 * 60  # 單次執行時間上限（秒）
TYPES = {"Revenue": 0, "GrossProfit": 1, "OperatingIncome": 2, "EPS": 3}


class LimitReached(Exception):
    pass


def fetch(code, start, token):
    q = {"dataset": "TaiwanStockFinancialStatements", "data_id": code, "start_date": start}
    if token:
        q["token"] = token
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(q), headers={"user-agent": "tw-earnings/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read(2000).decode("utf-8", errors="replace")
        if e.code == 402 or "limit" in body.lower() or "upper" in body.lower():
            raise LimitReached(body[:200])
        raise RuntimeError(f"HTTP {e.code}")  # 不印網址，避免 token 出現在日誌
    if j.get("status") != 200:
        msg = str(j.get("msg", ""))
        if "limit" in msg.lower() or "upper" in msg.lower():
            raise LimitReached(msg[:200])
        raise RuntimeError(msg[:200])
    return j.get("data") or []


def to_quarters(rows):
    """FinMind 損益表（單季）-> {"2026Q2": [營收, 毛利, 營業利益（仟元）, EPS（元）]}，只留最近 KEEP 季。"""
    out = {}
    for r in rows:
        i = TYPES.get(r.get("type"))
        d = str(r.get("date", ""))
        if i is None or len(d) < 7 or r.get("value") is None:
            continue
        key = f"{d[:4]}Q{int(d[5:7]) // 3}"
        v = float(r["value"])
        out.setdefault(key, [None] * 4)[i] = round(v, 2) if i == 3 else round(v / 1000)  # 金額：元 -> 仟元
    return {k: out[k] for k in sorted(out)[-KEEP:]}


def universe(records):
    """要查的公司：history.json 與 earnings.json 裡的公司，排除金融保險業。
    回傳 {代號: 自己資料裡最新的季別}。"""
    comp = json.loads(HIST.read_text(encoding="utf-8")).get("companies", {}) if HIST.exists() else {}
    fin = {c for c, v in comp.items() if v.get("i") == "金融保險"}
    latest = {c: v.get("l", "") for c, v in comp.items() if c not in fin}
    for r in records.values():
        if r["code"] in fin:
            continue
        k = f"{r['year']}Q{r['quarter']}"
        if k > latest.get(r["code"], ""):
            latest[r["code"]] = k
    return latest


def pick(latest, fm, budget, today):
    todo_new = [c for c in sorted(latest) if c not in fm]
    old = []
    for c in sorted(latest):
        v = fm.get(c)
        if not v:
            continue
        have = max(v.get("q") or {"": 0})
        if have < latest[c] and v.get("t", "") <= (today - timedelta(days=REFRESH_DAYS)).strftime("%Y-%m-%d"):
            old.append(c)
    old.sort(key=lambda c: fm[c].get("t", ""))  # 最久沒查的先查
    return (todo_new + old)[:budget], len(todo_new), len(old)


def check(records, fm):
    """自我檢查：公告的累計 EPS 和 FinMind 單季加總比對，差距大的印出來（不影響資料）。"""
    n = bad = 0
    for r in records.values():
        fq = fm.get(r["code"], {})
        vals = [(fq.get(f"{r['year']}Q{k}") or [None] * 4)[3] for k in range(1, r["quarter"] + 1)]
        if r.get("eps") is None or any(v is None for v in vals):
            continue
        n += 1
        if abs(sum(vals) - r["eps"]) > 0.05 + abs(r["eps"]) * 0.02:
            bad += 1
            if bad <= 10:
                print(f"[比對] {r['code']} {r['year']}Q{r['quarter']} 公告累計 EPS {r['eps']}，FinMind 單季加總 {round(sum(vals), 2)}")
    print(f"比對累計 EPS：{n} 家可比，{bad} 家差距較大")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=int, default=int(os.environ.get("BUDGET") or 300))
    ap.add_argument("--file", help="測試用：所有公司都讀這個本機 FinMind 回應檔")
    args = ap.parse_args()
    token = os.environ.get("FINMIND_TOKEN", "")
    if not token and not args.file:
        print("::warning::沒有設定 FINMIND_TOKEN，改用無 token 額度（較少）。")

    prev = json.loads(fe.OUT.read_text(encoding="utf-8")) if fe.OUT.exists() else {"records": []}
    records = {r["id"]: r for r in prev.get("records", [])}
    store = json.loads(FM.read_text(encoding="utf-8")) if FM.exists() else {}
    fm = store.get("companies", {})

    today = datetime.now(fe.TW)
    start = f"{today.year - 3}-01-01"
    latest = universe(records)
    todo, n_new, n_old = pick(latest, fm, args.budget, today)
    print(f"公司 {len(latest)} 家：未查過 {n_new}，需重查 {n_old}；本次預定查 {len(todo)} 家")

    done = errors = streak = 0
    deadline = time.monotonic() + RUN_LIMIT
    for code in todo:
        if time.monotonic() > deadline:
            print("已達時間上限，其餘留到下一次")
            break
        try:
            if args.file:
                rows = json.loads(Path(args.file).read_text(encoding="utf-8")).get("data", [])
            else:
                rows = fetch(code, start, token)
                time.sleep(PAUSE)
        except LimitReached as e:
            print(f"::notice::FinMind 額度用完（{e}），已查 {done} 家，其餘下次繼續。")
            break
        except Exception as e:
            errors += 1
            streak += 1
            print(f"[錯誤] {code} {e}")
            if streak >= 5:
                print("::warning::連續 5 家失敗，先停止。")
                break
            continue
        streak = 0
        fm[code] = {"t": today.strftime("%Y-%m-%d"), "q": to_quarters(rows)}  # 沒有資料（例如 KY 公司查無）也記錄，避免一直重查
        done += 1

    print(f"本次完成 {done} 家，錯誤 {errors}；fm_hist 共 {len(fm)} 家，其中有資料 {sum(1 for v in fm.values() if v['q'])} 家")
    if not done:
        return  # 沒有新資料就不改檔案（也就不會產生提交）
    FM.write_text(json.dumps({"updated_at": today.strftime("%Y-%m-%d %H:%M"),
                              "note": "FinMind 單季數字：[營業收入, 營業毛利, 營業利益]（仟元）、EPS（元）",
                              "companies": dict(sorted(fm.items()))},
                             ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    fq = {c: v["q"] for c, v in fm.items()}
    check(records, fq)
    if records:  # 重算單季 EPS；資料更新時間（updated_at）不變
        fe.add_single_quarter(records)  # 用 load_fm 的順序：共用財報優先
        prev["records"] = sorted(records.values(), key=lambda r: r["announced"] or "", reverse=True)
        fe.OUT.write_text(json.dumps(prev, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
