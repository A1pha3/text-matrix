#!/usr/bin/env python3
"""publish_wool.py 离线单元测试（纯 stdlib，不联网、不改仓库文件）。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.publish_wool import (
    build_description, clean_h2_heading, compact_table_cell_urls, convert_report,
)


SAMPLE_REPORT = """# 云主机羊毛日报 · 2026-12-29
**一句话结论**：今日最值得薅 **华为云 Flexus L 2核2G2M 36元/年** 与 **阿里云 ECS 经济型 e 99元/年（续费同价）**；零成本选 **Oracle Always Free**。
## 今日清单（按性价比排序；✅=官方页面已核实，2026-12-29 08:12–08:25 抓取）
| 厂商/产品 | 配置 | 价格 | 来源链接 |
|---|---|---|---|
| 阿里云 经济型 e | 2核2G 3M | ¥99/年 | https://www.aliyun.com/a ; https://www.aliyun.com/b |
| Oracle Always Free | 2核12G | 免费 | https://www.oracle.com/cloud/free/ |
## 避坑提示
- 注意续费落差。
"""


class TestPublishWoolConvert(unittest.TestCase):
    def test_table_urls_become_clickable_links(self):
        line = "| a | b | https://a.com/x ; https://b.com/y |"
        out = compact_table_cell_urls(line)
        self.assertIn("[来源1](https://a.com/x)", out)
        self.assertIn("[来源2](https://b.com/y)", out)
        self.assertNotIn(" ; ", out)

        single = "| a | https://www.oracle.com/cloud/free/ |"
        out2 = compact_table_cell_urls(single)
        self.assertIn("[查看来源](https://www.oracle.com/cloud/free/)", out2)

    def test_h2_short_title_and_keeps_note(self):
        h, extra = clean_h2_heading("## 今日清单（按性价比排序；✅=官方页面已核实，08:12 抓取）")
        self.assertEqual(h, "## 今日清单")
        self.assertIn("官方页面已核实", extra)
        self.assertIn("核对", extra)
        self.assertNotIn("抓取", extra)

    def test_description_length_and_plain(self):
        desc = build_description(SAMPLE_REPORT)
        self.assertGreaterEqual(len(desc), 45)
        self.assertLessEqual(len(desc), 105)
        self.assertNotIn("**", desc)

    def test_convert_deterministic_and_frontmatter(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "2026-12-29.md"
            src.write_text(SAMPLE_REPORT, encoding="utf-8")
            import os
            ts = 1798500000  # 固定 mtime
            os.utime(src, (ts, ts))

            slug1, md1, _ = convert_report(src, "2026-12-29")
            slug2, md2, _ = convert_report(src, "2026-12-29")
            self.assertEqual(slug1, "cloud-deals-2026-12-29")
            self.assertEqual(md1, md2, "同一源文件两次转换必须字节一致（幂等基础）")

            self.assertIn('categories: ["羊毛战记"]', md1)
            self.assertIn("draft: false", md1)
            self.assertIn('slug: "cloud-deals-2026-12-29"', md1)
            self.assertNotIn("\n# ", "\n" + md1.split("---", 2)[2])  # 正文无 H1

            import json as _json
            import yaml  # type: ignore[import-not-found]
            fm = md1.split("---", 2)[1]
            parsed = yaml.safe_load(fm)
            self.assertEqual(parsed["categories"], ["羊毛战记"])
            self.assertEqual(parsed["draft"], False)

    def test_description_truncation_keeps_clauses(self):
        long_text = "**一句话结论**：" + "；".join([f"第{i}项优惠配置为2核{i+1}G带宽{5+i}M年付{i*10}元" for i in range(1, 15)])
        desc = build_description(long_text)
        self.assertLessEqual(len(desc), 100)
        self.assertGreaterEqual(len(desc), 45)
        self.assertTrue(desc.endswith("。"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
