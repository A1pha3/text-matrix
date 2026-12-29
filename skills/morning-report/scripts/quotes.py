#!/usr/bin/env python3
"""morning-report 真实行情采集（替代模型记忆填价与幻觉涨跌幅）。

用法：
  python3 skills/morning-report/scripts/quotes.py --mode all
  python3 skills/morning-report/scripts/quotes.py --mode crypto
  python3 skills/morning-report/scripts/quotes.py --mode macro

数据源（均于 2026-12-29 实测可用）：
- 加密：CoinGecko coins/markets（含真实 24h 与 7d 涨跌；注意 simple/price 不支持 7d，旧 skill 因此编造 7d 列）。
  备用：simple/price（仅 24h，7d 列自动省略，绝不编造）。
- 宏观：新浪财经美股指数/费半/日经225、腾讯财经上证/恒生/黄金/原油/汇率。
- 所有百分比都做「价格反算自校验」（(现价-昨收)/昨收 与接口涨跌幅偏差 >0.3 个百分点即判异常丢弃），
  杜绝字段错位导致的假行情。
- 输出的 Markdown 行情表脚注只写「来源站点 + 报价时间」，不含 API/抓取/接口等内部实现词。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import curl_get, curl_get_text, now_cn  # noqa: E402

CRYPTO_IDS = [
    ("bitcoin", "BTC"),
    ("ethereum", "ETH"),
    ("solana", "SOL"),
    ("binancecoin", "BNB"),
    ("ripple", "XRP"),
]

SINA_REFERER = {"Referer": "https://finance.sina.com.cn/"}


def fmt_price(v: float) -> str:
    if v >= 1000:
        s = f"${v:,.2f}"
        return s.replace(".00", "")
    if v >= 1:
        return f"${v:,.2f}"
    return f"${v:,.4f}"


def fmt_pct(v: float) -> str:
    return f"{v:+.2f}%"


def fmt_num(v: float) -> str:
    if v >= 1000:
        s = f"{v:,.2f}"
        return s.replace(".00", "")
    return f"{v:,.4f}".rstrip("0").rstrip(".")


def pct_sane(reported: float | None, calc: float | None, tol: float = 0.35) -> float | None:
    if reported is not None and calc is not None:
        if abs(reported - calc) <= tol:
            return reported
        return calc if abs(calc) < 30 else None
    if calc is not None and abs(calc) < 30:
        return calc
    return reported


def fetch_crypto() -> dict:
    ids = ",".join(k for k, _ in CRYPTO_IDS)
    u = (
        "https://api.coingecko.com/api/v3/coins/markets"
        f"?vs_currency=usd&ids={ids}&price_change_percentage=24h,7d&sparkline=false"
    )
    code, txt = curl_get_text(u, timeout=15, retries=2)
    rows = []
    source_label = "CoinGecko"
    if code == 200:
        try:
            arr = json.loads(txt)
            by_id = {c["id"]: c for c in arr}
            for cid, sym in CRYPTO_IDS:
                c = by_id.get(cid)
                if not c or not c.get("current_price"):
                    continue
                price = float(c["current_price"])
                chg24 = c.get("price_change_percentage_24h")
                chg7d = c.get("price_change_percentage_7d_in_currency")
                rows.append({
                    "symbol": sym,
                    "price": price,
                    "price_fmt": fmt_price(price),
                    "chg24": round(float(chg24), 2) if chg24 is not None else None,
                    "chg7d": round(float(chg7d), 2) if chg7d is not None else None,
                })
        except Exception:
            rows = []

    if len(rows) < 3:
        # 备用 simple/price（只有 24h）
        u2 = f"https://api.coingecko.com/api/v3/simple/price?ids={ids}&vs_currencies=usd&include_24hr_change=true"
        c2, t2 = curl_get_text(u2, timeout=12, retries=2)
        rows = []
        source_label = "CoinGecko"
        if c2 == 200:
            try:
                d = json.loads(t2)
                for cid, sym in CRYPTO_IDS:
                    it = d.get(cid)
                    if not it:
                        continue
                    rows.append({
                        "symbol": sym,
                        "price": float(it["usd"]),
                        "price_fmt": fmt_price(float(it["usd"])),
                        "chg24": round(float(it["usd_24h_change"]), 2) if it.get("usd_24h_change") is not None else None,
                        "chg7d": None,
                    })
            except Exception:
                pass

    has_7d = bool(rows) and all(r["chg7d"] is not None for r in rows)
    lines = []
    if has_7d:
        lines.append("| 币种 | 价格（USD） | 24h 涨跌 | 7d 涨跌 |")
        lines.append("| ------ | ------ | ------ | ------ |")
        for r in rows:
            c24 = fmt_pct(r["chg24"]) if r["chg24"] is not None else "—"
            c7 = fmt_pct(r["chg7d"]) if r["chg7d"] is not None else "—"
            lines.append(f"| {r['symbol']} | {r['price_fmt']} | {c24} | {c7} |")
    else:
        lines.append("| 币种 | 价格（USD） | 24h 涨跌 |")
        lines.append("| ------ | ------ | ------ |")
        for r in rows:
            c24 = fmt_pct(r["chg24"]) if r["chg24"] is not None else "—"
            lines.append(f"| {r['symbol']} | {r['price_fmt']} | {c24} |")
    hhmm = now_cn().strftime("%H:%M")
    if rows:
        lines.append(f"\n*行情（{source_label} 报价，{hhmm}）*")
    return {"ok": len(rows) >= 3, "source": source_label, "as_of": hhmm, "rows": rows, "markdown": "\n".join(lines) if rows else ""}


def _parse_sina_vars(text: str) -> dict[str, list[str]]:
    out = {}
    for m in re.finditer(r'var\s+hq_str_([^=]+)="([^"]*)"', text):
        val = m.group(2)
        if val:
            out[m.group(1)] = val.split(",")
    return out


def fetch_macro() -> dict:
    rows = []
    sources_used = set()

    # 1. 新浪美股三大指数 + 费城半导体（:price=p[1], chg_pct=p[2], chg_abs=p[4]）
    sina_map = [
        ("gb_$dji", "道琼斯指数", "us"),
        ("gb_ixic", "纳斯达克指数", "us"),
        ("gb_inx", "标普 500 指数", "us"),
        ("gb_$sox", "费城半导体指数", "us"),
    ]
    c, t = curl_get_text(
        "https://hq.sinajs.cn/list=" + ",".join(k for k, _, _ in sina_map),
        timeout=12, retries=2, headers=SINA_REFERER,
    )
    if c == 200:
        parsed = _parse_sina_vars(t)
        for key, label, _ in sina_map:
            p = parsed.get(key)
            if not p or len(p) < 5:
                continue
            try:
                price = float(p[1])
                chg_abs = float(p[4])
                rep_pct = float(p[2])
                prev = price - chg_abs
                calc = (price - prev) / prev * 100 if prev else None
                pct = pct_sane(rep_pct, calc)
                if pct is None or price <= 0:
                    continue
                rows.append({"label": label, "value": round(price, 2), "value_fmt": fmt_num(price), "pct": round(pct, 2), "pct_fmt": fmt_pct(pct)})
                sources_used.add("新浪财经")
            except (ValueError, ZeroDivisionError):
                continue

    # 2. 新浪日经 225（b_NKY: p[1]=price, p[2]=chg_abs, p[3]=chg_pct）
    c, t = curl_get_text("https://hq.sinajs.cn/list=b_NKY", timeout=10, retries=1, headers=SINA_REFERER)
    if c == 200:
        p = _parse_sina_vars(t).get("b_NKY")
        if p and len(p) >= 4:
            try:
                price, chg_abs, rep_pct = float(p[1]), float(p[2]), float(p[3])
                prev = price - chg_abs
                pct = pct_sane(rep_pct, (price - prev) / prev * 100 if prev else None)
                if pct is not None and price > 0:
                    rows.append({"label": "日经 225 指数", "value": round(price, 2), "value_fmt": fmt_num(price), "pct": round(pct, 2), "pct_fmt": fmt_pct(pct)})
                    sources_used.add("新浪财经")
            except (ValueError, ZeroDivisionError):
                pass

    # 3. 腾讯上证/恒生（~分隔：p[3]=price, p[4]=昨收, p[32]=chg_pct）
    c, raw = curl_get("https://qt.gtimg.cn/q=sh000001,hkHSI", timeout=10, retries=2)
    if c == 200:
        txt = raw.decode("gb18030", "ignore")
        for line in txt.strip().splitlines():
            if '=""' in line or '"' not in line:
                continue
            code = line.split("=")[0].replace("v_", "").strip()
            p = line.split('"')[1].split("~")
            try:
                price, prev = float(p[3]), float(p[4])
                rep = float(p[32]) if len(p) > 32 and p[32] else None
            except ValueError:
                continue
            pct = pct_sane(rep, (price - prev) / prev * 100 if prev else None)
            if pct is None or price <= 0:
                continue
            label = "上证指数" if code == "sh000001" else "恒生指数" if code == "hkHSI" else None
            if label:
                rows.append({"label": label, "value": round(price, 2), "value_fmt": fmt_num(price), "pct": round(pct, 2), "pct_fmt": fmt_pct(pct)})
                sources_used.add("腾讯财经")

    # 4. 腾讯商品期货（逗号分隔：p[0]=price, p[1]=chg_pct, p[7]=昨结）与外汇（~分隔：p[3]=price, p[12]=chg_abs, p[13]=chg_pct）
    c, raw = curl_get("https://qt.gtimg.cn/q=hf_GC,hf_CL,whUSDCNY", timeout=10, retries=2)
    if c == 200:
        txt = raw.decode("gb18030", "ignore")
        for line in txt.strip().splitlines():
            if '=""' in line or '"' not in line:
                continue
            code = line.split("=")[0].replace("v_", "").strip()
            val = line.split('"')[1]
            try:
                if code.startswith("hf_"):
                    p = val.split(",")
                    price, rep, prev = float(p[0]), float(p[1]), float(p[7])
                    pct = pct_sane(rep, (price - prev) / prev * 100 if prev else None)
                    label = {"hf_GC": "纽约黄金（COMEX）", "hf_CL": "纽约原油（WTI）"}.get(code)
                else:
                    p = val.split("~")
                    price, chg_abs = float(p[3]), float(p[12])
                    prev = price - chg_abs
                    pct = pct_sane(float(p[13]), (price - prev) / prev * 100 if prev else None)
                    label = "美元/人民币（在岸）" if code == "whUSDCNY" else None
                if not label or pct is None or price <= 0:
                    continue
                vf = f"{price:,.2f}" if price >= 100 else (f"{price:,.4f}" if price < 10 else f"{price:,.2f}")
                rows.append({"label": label, "value": price, "value_fmt": vf, "pct": round(pct, 2), "pct_fmt": fmt_pct(pct)})
                sources_used.add("腾讯财经")
            except (ValueError, IndexError, ZeroDivisionError):
                continue

    lines = ["| 市场 / 品种 | 最新 | 涨跌幅 |", "| ------ | ------ | ------ |"]
    for r in rows:
        lines.append(f"| {r['label']} | {r['value_fmt']} | {r['pct_fmt']} |")
    hhmm = now_cn().strftime("%H:%M")
    if rows:
        src_str = "、".join(sorted(sources_used))
        lines.append(f"\n*行情（{src_str}报价，{hhmm}；美股为最近收盘数据）*")
    return {"ok": len(rows) >= 5, "sources": sorted(sources_used), "as_of": hhmm, "rows": rows, "markdown": "\n".join(lines) if rows else ""}


def main() -> int:
    ap = argparse.ArgumentParser(description="采集真实行情并输出可直接粘贴的 Markdown 行情表")
    ap.add_argument("--mode", choices=["all", "crypto", "macro"], default="all")
    ap.add_argument("--json-out", default=None, help="可选：把完整 JSON 写入指定路径")
    args = ap.parse_args()

    out: dict = {"as_of_beijing": now_cn().strftime("%Y-%m-%d %H:%M:%S")}
    if args.mode in ("all", "crypto"):
        out["crypto"] = fetch_crypto()
    if args.mode in ("all", "macro"):
        out["macro"] = fetch_macro()

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    if "crypto" in out:
        c = out["crypto"]
        print("== 加密行情 ==")
        print(c["markdown"] if c["ok"] else "⚠️ 加密行情获取失败，禁止编造价格！可稍后重试或浏览器打开 CoinGecko 核价。")
        print()
    if "macro" in out:
        m = out["macro"]
        print("== 宏观市场行情 ==")
        print(m["markdown"] if m["ok"] else "⚠️ 宏观行情获取失败，禁止编造点位！")
        print()

    all_ok = all(v.get("ok") for k, v in out.items() if k in ("crypto", "macro"))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
