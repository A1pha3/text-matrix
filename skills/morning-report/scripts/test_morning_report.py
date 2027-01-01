#!/usr/bin/env python3
"""morning-report 脚本离线单元测试（纯 stdlib unittest，不访问网络、不写仓库文件）。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    TZ_CN, norm_url, parse_datetime, parse_frontmatter_dict, quote_yaml, update_frontmatter_date,
)
from discover import cluster_candidates, parse_feed_xml, parse_sitemap, title_tokens  # noqa: E402
from sources import SOURCES  # noqa: E402
from verify_pages import (  # noqa: E402
    extract_x_status, validate_x_part, verify_markdown_file, x_snowflake_cn,
)


def make_md(slug: str, title: str, desc: str, date_str: str, body: str, tags='["OpenAI", "美联储"]') -> str:
    return f"""---
title: {quote_yaml(title)}
date: {quote_yaml(date_str)}
slug: {quote_yaml(slug)}
description: {quote_yaml(desc)}
draft: false
categories: ["行业快讯"]
series: "{slug.rsplit("-", 3)[0]}"
tags: {tags}
hiddenFromHomePage: true
---

{body}
"""


def good_body(part2_kind: str = "v2ex") -> str:
    items_p1 = []
    topics1 = [
        ("OpenAI 发布 GPT-6 企业版模型并公布 API 定价", "TechCrunch", "techcrunch.com", "openai-gpt6"),
        ("Anthropic 宣布 Claude 新增企业级安全审计接口", "机器之心", "jiqizhixin.com", "anthropic-audit"),
        ("英伟达推出面向机器人训练的推理加速平台", "量子位", "qbitai.com", "nvidia-robot"),
        ("欧盟公布生成式 AI 训练数据披露细则草案", "FT中文网", "ftchinese.com", "eu-ai-draft"),
        ("谷歌 DeepMind 开源蛋白质结构预测新基准", "Google DeepMind", "deepmind.google", "dm-bench"),
    ]
    for i, (t, src, dom, slug) in enumerate(topics1):
        items_p1.append(f"""### {t}
来源: {src}
原文: [原文](https://{dom}/2026/12/29/{slug}.html)
摘要: 围绕「{t}」这一事项，官方在正文中披露了核心指标与量化数据，并说明适用范围与时间节点。首批合作方已启动试点部署，后续接入条件同步公布。""")

    items_p2 = []
    topics2 = [
        ("独立开发者用 AI 工作流做简历优化工具获付费用户", "V2EX", "v2ex.com", "1268001"),
        ("远程招聘 AI Agent 工程师负责自动化流程搭建", "V2EX", "v2ex.com", "1268002"),
        ("团队开源多模型成本比价脚本支持本地部署", "GitHub", "github.com", "llm-cost-tool"),
        ("设计师分享 AI 出图与线稿转换的接单流程", "即刻", "jike.city", "design-flow"),
    ]
    for i, (t, src, dom, slug) in enumerate(topics2):
        author_line = f"\n发布者: user{i+1}abc" if dom == "v2ex.com" else ""
        items_p2.append(f"""### {t}
来源: {src}{author_line}
原文: [原文](https://{dom}/{slug})
摘要: 帖子围绕「{t}」介绍了具体实现路径与投入时间，并给出首周试用人数或报价区间等数字。作者同时说明了当前限制与下一步计划。""")

    return (
        "今日模型发布与企业落地较为密集，副业端工具类项目活跃度上升。\n\n"
        "## 第一部分：AI 产业与技术要闻\n\n" + "\n\n".join(items_p1) +
        "\n\n## 第二部分：AI 副业与独立开发\n\n" + "\n\n".join(items_p2) + "\n"
    )


class TestCommon(unittest.TestCase):
    def test_parse_datetime_formats(self):
        d1, ass1 = parse_datetime("Mon, 28 Dec 2026 07:32:44 +0000")
        self.assertIsNotNone(d1)
        self.assertFalse(ass1)
        self.assertEqual(d1.astimezone(TZ_CN).hour, 15)

        d2, _ = parse_datetime("2026-12-29T07:19:00.000Z")
        self.assertEqual(d2.astimezone(TZ_CN).strftime("%H:%M"), "15:19")

        d3, ass3 = parse_datetime("2026-12-29T08:30:00", assume_tz=TZ_CN)
        self.assertTrue(ass3)
        self.assertEqual(d3.utcoffset(), timedelta(hours=8))

        d4, _ = parse_datetime("1798528405")
        self.assertIsNotNone(d4)

        d5, _ = parse_datetime("2026年12月29日 08:15")
        self.assertEqual((d5.hour, d5.minute), (8, 15))

    def test_norm_url(self):
        u1 = norm_url("https://www.qbitai.com/2026/12/519945.html?utm_source=rss#top")
        u2 = norm_url("https://qbitai.com/2026/12/519945.html")
        self.assertEqual(u1, u2)
        hn = norm_url("https://news.ycombinator.com/item?id=12345&utm_medium=x")
        self.assertIn("id=12345", hn)
        self.assertNotIn("utm_", hn)
        v2 = norm_url("https://www.v2ex.com/t/1268506#reply0")
        self.assertEqual(v2, "https://v2ex.com/t/1268506")

    def test_quote_yaml_roundtrip(self):
        s = '标题里含 "ASCII 双引号" 和反斜杠 \\ 测试'
        q = quote_yaml(s)
        # 用 frontmatter_lint 同款 yaml.safe_load 验证（若环境有 yaml）
        try:
            import yaml
            parsed = yaml.safe_load(f"title: {q}")
            self.assertEqual(parsed["title"], s)
        except ImportError:
            self.assertTrue(q.startswith('"') and q.endswith('"'))
            self.assertIn('\\"', q)

        fm = 'title: "AI 新闻早报 2026-12-29"\ndate: 2026-12-29T08:00:00+08:00\ntags: ["AI", "GPT"]'
        d = parse_frontmatter_dict(fm)
        self.assertEqual(d["title"], "AI 新闻早报 2026-12-29")
        self.assertEqual(d["tags"], ["AI", "GPT"])


class TestParsersAndCluster(unittest.TestCase):
    def test_rss_and_atom(self):
        rss = b'<?xml version="1.0"?><rss version="2.0"><channel><item><title>T1</title><link>https://a.com/x</link><pubDate>Tue, 29 Dec 2026 01:00:00 GMT</pubDate></item></channel></rss>'
        items = parse_feed_xml(rss, {"kind": "rss"})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://a.com/x")

        atom = '''<?xml version="1.0" encoding="utf-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>招聘：AI 工程师</title>
            <link rel="alternate" type="text/html" href="https://www.v2ex.com/t/1268506#reply0" />
            <published>2026-12-29T01:00:00Z</published>
            <updated>2026-12-29T07:10:11Z</updated>
          </entry>
        </feed>'''.encode("utf-8")
        s = next(s for s in SOURCES["ai_hustle"] if s["key"] == "v2ex-jobs")
        aitems = parse_feed_xml(atom, s)
        self.assertEqual(len(aitems), 1)
        self.assertEqual(aitems[0]["url"], "https://www.v2ex.com/t/1268506")
        # 必须用 published 而非 updated（V2EX updated 是最后回复时间）
        self.assertTrue(aitems[0]["published_raw"].startswith("2026-12-29T01:00:00"))

    def test_cluster(self):
        cands = [
            {"feed_title": "OpenAI 发布 GPT-6 模型，性能提升 40%"},
            {"feed_title": "OpenAI 正式推出 GPT-6 模型，提升 40%"},
            {"feed_title": "巴西央行维持 Selic 利率在 13.75% 不变"},
        ]
        cluster_candidates(cands)
        self.assertEqual(cands[0]["cluster_id"], cands[1]["cluster_id"])
        self.assertNotEqual(cands[0]["cluster_id"], cands[2]["cluster_id"])
        self.assertTrue(len(title_tokens("美联储降息25个基点")) > 0)


class TestVerifyMd(unittest.TestCase):
    def _run_one(self, content: str) -> dict:
        with tempfile.TemporaryDirectory() as td:
            slug = "ai-morning-news-2026-12-29"
            p = Path(td) / f"{slug}.md"
            p.write_text(content, encoding="utf-8")
            return verify_markdown_file(p, target_date="2026-12-29", check_diversity=True)

    def test_valid_passes(self):
        now_s = datetime.now(TZ_CN).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        content = make_md(
            "ai-morning-news-2026-12-29", "AI 新闻早报 2026-12-29",
            "今日 AI 领域多款模型与企业工具更新，涉及推理定价、安全审计与数据披露细则；副业端独立开发者围绕简历、Agent 自动化与图像处理流程推出多款工具。",
            now_s, good_body(),
        )
        r = self._run_one(content)
        self.assertTrue(r["ok"], f"unexpected fatal: {r['fatal']}")

    def test_future_datetime_caught(self):
        # 同一天但未来 2 小时：旧 morning-news-verify.sh 只比 YYYY-MM-DD 会漏检
        fut = (datetime.now(TZ_CN) + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        content = make_md(
            "ai-morning-news-2026-12-29", "AI 新闻早报 2026-12-29",
            "今日 AI 领域多款模型与企业工具更新，涉及推理定价、安全审计与数据披露细则；副业端独立开发者围绕简历、Agent 自动化与图像处理流程推出多款工具。",
            fut, good_body(),
        )
        r = self._run_one(content)
        self.assertFalse(r["ok"])
        self.assertTrue(any("未来时间" in f for f in r["fatal"]))

    def test_privacy_and_bold_and_anchor_blocked(self):
        now_s = datetime.now(TZ_CN).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        body = good_body().replace("首批合作方已启动试点部署", "**首批合作方已启动试点部署**，通过 CDP 9222 抓取并经 CoinGecko API 核对，详见 [目录](#ai)") + "\n\n**数据来源**：量子位\n"
        content = make_md(
            "ai-morning-news-2026-12-29", "AI 新闻早报 2026-12-29",
            "今日 AI 领域多款模型与企业工具更新，涉及推理定价、安全审计与数据披露细则；副业端独立开发者围绕简历、Agent 自动化与图像处理流程推出多款工具。",
            now_s, body,
        )
        r = self._run_one(content)
        self.assertFalse(r["ok"])
        joined = " ".join(r["fatal"])
        self.assertIn("禁词", joined)
        self.assertIn("加粗", joined)
        self.assertIn("锚点", joined)

    def test_title_summary_mismatch_caught(self):
        now_s = datetime.now(TZ_CN).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        body = good_body().replace(
            "摘要: 围绕「OpenAI 发布 GPT-6 企业版模型并公布 API 定价」这一事项，官方在正文中披露了核心指标与量化数据，并说明适用范围与时间节点。首批合作方已启动试点部署，后续接入条件同步公布。",
            "摘要: 昨天傍晚小区花园里的桂花陆续开放了，出门散步的居民明显多了起来，晚风比较凉爽，老人和孩子在步道上活动到很晚才回家休息。",
        )
        content = make_md(
            "ai-morning-news-2026-12-29", "AI 新闻早报 2026-12-29",
            "今日 AI 领域多款模型与企业工具更新，涉及推理定价、安全审计与数据披露细则；副业端独立开发者围绕简历、Agent 自动化与图像处理流程推出多款工具。",
            now_s, body,
        )
        r = self._run_one(content)
        self.assertFalse(r["ok"])
        self.assertTrue(any("标题与摘要" in f for f in r["fatal"]))

    def test_v2ex_requires_author_and_part_count(self):
        now_s = datetime.now(TZ_CN).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        body = good_body().replace("\n发布者: user1abc", "")
        content = make_md(
            "ai-morning-news-2026-12-29", "AI 新闻早报 2026-12-29",
            "今日 AI 领域多款模型与企业工具更新，涉及推理定价、安全审计与数据披露细则；副业端独立开发者围绕简历、Agent 自动化与图像处理流程推出多款工具。",
            now_s, body,
        )
        r = self._run_one(content)
        self.assertFalse(r["ok"])
        self.assertTrue(any("V2EX" in f and "发布者" in f for f in r["fatal"]))


class TestXPartValidation(unittest.TestCase):
    T0 = datetime(2026, 12, 31, 13, 0, 0, tzinfo=TZ_CN)
    TIBO_ID = "2138509638547222619"

    def _tid(self, minutes_after: int) -> str:
        dt = self.T0 + timedelta(minutes=minutes_after)
        return str(((int(dt.timestamp() * 1000) - 1288834974657) << 22))

    def _make(self, views_by_handle=None, n=20, first_handle="thsottiaux"):
        """构造 n 条合法 x 项：第 1 条 Tibo 额度重置，其余 @user1.. 各自独特 ID 并按 views 递减。"""
        views_by_handle = views_by_handle or {}
        items, lookup = [], {}
        for i in range(n):
            if i == 0:
                handle, tid = first_handle, self.TIBO_ID
                title, summary = "赛博义父 Tibo 预告 Codex 额度重置", "Tibo 预告额度重置与配额恢复安排"
                published = "2026-12-31 13:36"
                views = views_by_handle.get(handle, 1_000_000)
            else:
                handle, tid = f"user{i}", self._tid(60 + i)
                title, summary = f"AI 热帖条目 {i} 内容与数据", "摘要说明该帖的具体内容与关键数据"
                published = x_snowflake_cn(tid).strftime("%Y-%m-%d %H:%M")
                views = views_by_handle.get(handle, 1_500_000 - i * 10_000)
            url = f"https://x.com/{handle}/status/{tid}"
            items.append({"index": i + 1, "title": title, "author": "@" + handle, "url": url, "summary": summary})
            lookup[url] = {"ok": True, "published_at": published, "x_views": views}
        return items, lookup

    def test_extract_x_status_and_snowflake(self):
        self.assertEqual(extract_x_status("https://x.com/thsottiaux/status/2138509638547222619")[0], "thsottiaux")
        self.assertEqual(extract_x_status("https://x.com/OpenAI/status/2138509638547222619?s=20")[0], "OpenAI")
        self.assertEqual(extract_x_status("https://x.com/i/trending/2138509638547222619"), (None, None))
        self.assertEqual(extract_x_status("https://www.v2ex.com/t/1269186"), (None, None))
        dt = x_snowflake_cn("2138509638547222619")
        self.assertEqual(dt.strftime("%Y-%m-%d %H:%M"), "2026-12-31 13:36")
        self.assertIsNone(x_snowflake_cn("abc"))

    def test_valid_x_part_passes_with_descending_views(self):
        items, lookup = self._make()
        fatal, warn, rows, floor = validate_x_part(items, evidence_lookup=lookup.get)
        self.assertEqual(fatal, [], fatal)
        self.assertEqual(len(rows), 20)

    def test_short_x_part_allowed_with_pinnei_shuoming(self):
        items, lookup = self._make(n=11)
        fatal, warn, rows, floor = validate_x_part(items, evidence_lookup=lookup.get)
        self.assertEqual([f for f in fatal if "低于" in f or "浏览（" in f], [], fatal)
        self.assertEqual(len(rows), 11)

    def test_order_violation_caught(self):
        items, lookup = self._make()
        # 让第 4 条（index 3）浏览量高于第 2 条 → 违反降序
        u = items[3]["url"]
        lookup[u]["x_views"] = 1_500_000
        fatal, _, _, _ = validate_x_part(items, evidence_lookup=lookup.get)
        self.assertTrue(any("未按热度降序" in f for f in fatal), fatal)

    def test_author_mismatch_caught(self):
        items, lookup = self._make()
        items[2]["author"] = "@someoneelse"
        fatal, _, _, _ = validate_x_part(items, evidence_lookup=lookup.get)
        self.assertTrue(any("不一致" in f for f in fatal), fatal)

    def test_missing_views_and_evidence_caught(self):
        items, lookup = self._make()
        bad_url = items[1]["url"]
        lookup2 = dict(lookup)
        lookup2.pop(bad_url)
        fatal, _, _, _ = validate_x_part(items, evidence_lookup=lookup2.get)
        self.assertTrue(any("未找到该帖的核验证据" in f for f in fatal), fatal)
        lookup3 = {u: {k: v for k, v in d.items() if k != "x_views"} for u, d in lookup.items()}
        fatal2, _, _, _ = validate_x_part(items, evidence_lookup=lookup3.get)
        self.assertTrue(any("缺少浏览量" in f for f in fatal2), fatal2)

    def test_pinned_first_must_be_tibo_reset(self):
        items, lookup = self._make()
        bad = [dict(x) for x in items]
        bad[0].update({"title": "普通 AI 热帖", "author": "@someone",
                       "url": f"https://x.com/someone/status/{self.TIBO_ID}"})
        lookup_bad = dict(lookup)
        lookup_bad[bad[0]["url"]] = lookup[items[0]["url"]]
        fatal, _, _, _ = validate_x_part(bad, evidence_lookup=lookup_bad.get)
        self.assertTrue(any("赛博义父 Tibo" in f for f in fatal), fatal)
        off = [dict(x) for x in items]
        off[0].update({"title": "Tibo 谈某产品", "summary": "这条摘要讨论模型发布与基准测试结果"})
        fatal2, _, _, _ = validate_x_part(off, evidence_lookup=lookup.get)
        self.assertTrue(any("额度重置" in f for f in fatal2), fatal2)

    def test_account_diversity_and_low_views_warn(self):
        # 全部指向同一账号（不同 ID），账号数=1
        items = []
        lookup = {}
        for i in range(20):
            tid = self.TIBO_ID if i == 0 else self._tid(60 + i)
            url = f"https://x.com/thsottiaux/status/{tid}"
            items.append({"index": i + 1, "title": "Tibo 额度重置与模型发布讨论" if i == 0 else f"AI 热帖条目 {i}",
                          "author": "@thsottiaux", "url": url,
                          "summary": "额度重置与配额恢复安排" if i == 0 else "摘要说明该帖内容与数据"})
            lookup[url] = {"ok": True, "published_at": x_snowflake_cn(tid).strftime("%Y-%m-%d %H:%M"), "x_views": 500_000}
        fatal, _, _, _ = validate_x_part(items, evidence_lookup=lookup.get)
        self.assertTrue(any("5 个不同 X 账号" in f for f in fatal), fatal)
        # 自适应阈值：1 条 950K → 阈值降到 90 万，20 条全过，无 FATAL
        normal, look = self._make(views_by_handle={"user19": 950_000})
        fatal2, warn2, _, floor2 = validate_x_part(normal, evidence_lookup=look.get)
        self.assertEqual(fatal2, [], fatal2)
        self.assertEqual(floor2, 900_000, floor2)
        # 1 条 250K → 阈值降到 30 万（20 条全过 30 万），该条 FATAL
        low, look3 = self._make(views_by_handle={"user19": 250_000})
        fatal3, _, _, floor3 = validate_x_part(low, evidence_lookup=look3.get)
        self.assertEqual(floor3, 300_000, floor3)
        self.assertTrue(any("低于本档 300000" in f for f in fatal3), fatal3)
        # 全部 ≥100 万 → 阈值保持 100 万
        ok_items, ok_look = self._make(views_by_handle={"user19": 1_000_000})
        fatal4, _, _, floor4 = validate_x_part(ok_items, evidence_lookup=ok_look.get)
        self.assertEqual(fatal4, [], fatal4)
        self.assertEqual(floor4, 1_000_000, floor4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
