#!/usr/bin/env python3
"""github-article-writer 离线单元测试（纯 stdlib unittest，不访问外网、不碰真实 git 提交）。

运行：
  python3 skills/github-article-writer/scripts/test_github_writer.py
或：
  python3 -m unittest discover -s skills/github-article-writer/scripts -p "test_*.py"
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
REAL_ROOT = SCRIPTS_DIR.parent.parent.parent

import common  # noqa: E402
import contract  # noqa: E402
import dedup  # noqa: E402
import discover  # noqa: E402
import publish  # noqa: E402
import run_daily  # noqa: E402


def make_tmp_dir(prefix: str) -> Path:
    base = REAL_ROOT / ".workbuddy" / "tmp" / "ghw-tests"
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"{prefix}-", dir=str(base)))


class EnvGuard:
    """测试环境变量隔离守卫（把 state 目录指向临时目录，退出后恢复）。"""

    def __init__(self, state_dir: Path, root: Path | None = None):
        self.state_dir = state_dir
        self.root = root
        self.old_state = os.environ.get("GH_WRITER_STATE_DIR")
        self.old_root = os.environ.get("TEXT_MATRIX_ROOT")

    def __enter__(self):
        os.environ["GH_WRITER_STATE_DIR"] = str(self.state_dir)
        if self.root is not None:
            os.environ["TEXT_MATRIX_ROOT"] = str(self.root)
        common.state_dir()  # 预建子目录

    def __exit__(self, *exc):
        if self.old_state is None:
            os.environ.pop("GH_WRITER_STATE_DIR", None)
        else:
            os.environ["GH_WRITER_STATE_DIR"] = self.old_state
        if self.old_root is None:
            os.environ.pop("TEXT_MATRIX_ROOT", None)
        else:
            os.environ["TEXT_MATRIX_ROOT"] = self.old_root


# ---------------------------------------------------------------------------
# 1. Trending HTML 解析器
# ---------------------------------------------------------------------------

class TestTrendingParser(unittest.TestCase):
    def test_dom_parse_without_box_row_class(self):
        # 外层 class 故意不叫 Box-row，验证解析不依赖易变样式类名
        html = """
        <html><body>
        <article class="new-2026-card redesigned">
          <div><a href="/login?return_to=x">Star</a></div>
          <h2 class="h3"><a href="/Acme-Corp/Deep-Kit"><svg></svg> Acme-Corp / Deep-Kit </a></h2>
          <p>GPU 加速的分布式仿真框架</p>
          <span itemprop="programmingLanguage">Rust</span>
          <a href="/Acme-Corp/Deep-Kit/stargazers">12,345</a>
          <a href="/Acme-Corp/Deep-Kit/forks">1,234</a>
          <span>1,234 stars today</span>
        </article>
        <article class="promo-banner"><h3>Ad banner</h3><p>Sponsored</p></article>
        </body></html>
        """
        cards = discover.parse_trending_html(html, "daily")
        self.assertEqual(len(cards), 1)
        c = cards[0]
        self.assertEqual(c["full"], "acme-corp/deep-kit")
        self.assertEqual(c["rank"], 1)
        self.assertEqual(c["stars"], 12345)
        self.assertEqual(c["forks"], 1234)
        self.assertEqual(c["language"], "Rust")
        self.assertEqual(c["period_stars"], 1234)
        self.assertEqual(c["period_label"], "today")
        self.assertEqual(c["description"], "GPU 加速的分布式仿真框架")

    def test_fallback_when_article_tag_absent(self):
        html = '<div><h2><a href="/fooorg/barrepo">fooorg/barrepo</a></h2></div><div><h2><a href="/bazorg/quxrepo">bazorg/quxrepo</a></h2></div>'
        cards = discover.parse_trending_html(html, "weekly")
        self.assertEqual([c["full"] for c in cards], ["fooorg/barrepo", "bazorg/quxrepo"])

    def test_h2_text_fallback_when_href_unusual(self):
        html = '<article><h2><a href="/redirect?u=abc">org-name / repo_name</a></h2><p>desc of project here</p></article>'
        cards = discover.parse_trending_html(html, "daily")
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["full"], "org-name/repo_name")

    def test_score_candidate_handles_empty_dims(self):
        cand = {"repo": "a/b", "dims": {}, "stars": 5000, "forks": 500, "pushed_at": common.iso_cn(), "topics": [], "description": "tool"}
        sc, br = discover.score_candidate(cand)
        self.assertGreater(sc, 0)
        self.assertEqual(br["最佳名次"], "0")


# ---------------------------------------------------------------------------
# 2. 多锚点去重索引
# ---------------------------------------------------------------------------

class TestDedupIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = make_tmp_dir("dedup")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state = self.tmp / "state"
        self.root = self.tmp / "repo"
        (self.root / "content" / "posts" / "tech").mkdir(parents=True)
        (self.root / "content" / "posts" / "ai-coding").mkdir(parents=True)
        (self.root / "static").mkdir(parents=True)
        self.root.joinpath("hugo.toml").write_text("baseURL='https://txtmix.com/'\n")
        self.root.joinpath("content", "posts", "tech", "first.md").write_text(
            '---\ntitle: "First Tool"\ngithub_repo: "Acme/First"\nsource_key: "gh:Acme/First"\nslug: "first-tool"\ndraft: false\n---\n正文\n'
        )
        self.root.joinpath("content", "posts", "ai-coding", "second.md").write_text(
            '---\ntitle: "Second"\ngithub_repo: "OtherOrg/second-tool"\ncategories: ["技术笔记"]\nslug: "second-tool"\n---\n'
        )
        self.root.joinpath("content", "posts", "tech", "empty-fm-single-body.md").write_text(
            '---\ntitle: "Only-Repo：单仓库机制解析"\ngithub_repo: ""\nslug: "body-only"\n---\n来看看 https://github.com/SoloOrg/only-repo 和代码片段。\n'
        )
        self.root.joinpath("content", "posts", "tech", "draft-reserve.md").write_text(
            '---\ntitle: "Draft"\ngithub_repo: "Reserve/draft-repo"\nslug: "draft-reserve"\ndraft: true\n---\n'
        )
        self.root.joinpath("static", "_redirects").write_text(
            "/posts/tech/old-redirect-slug/  /posts/tech/first-tool/  301\n"
        )

    def _index(self, ledger=None):
        with EnvGuard(self.state, self.root):
            return dedup.WrittenIndex(self.root, ledger=ledger or {})

    def test_scans_beyond_tech_dir_and_body_fallback_and_draft(self):
        idx = self._index()
        self.assertIn("acme/first", idx.by_repo_lower)
        self.assertIn("otherorg/second-tool", idx.by_repo_lower)  # 目录外文章
        self.assertIn("soloorg/only-repo", idx.by_repo_lower)     # github_repo 空但正文唯一链接兜底
        self.assertIn("reserve/draft-repo", idx.by_repo_lower)    # draft:true 也占用
        self.assertIn("first-tool", idx.used_slugs)
        self.assertIn("old-redirect-slug", idx.used_slugs)         # 301 源 slug 不复用

    def test_exact_case_and_owner_matching(self):
        idx = self._index()
        r = idx.lookup("Acme/First", "acme/first", "")
        self.assertTrue(r["written"])
        # bitchat 与 bitchat-android 精确区分
        r2 = idx.lookup("Acme/First-Android", "acme/first-android", "")
        self.assertFalse(r2["written"])

    def test_node_id_match_wins_over_rename(self):
        self.root.joinpath("content", "posts", "tech", "withnid.md").write_text(
            '---\ngithub_repo: "oldowner/proj-x"\ngithub_repo_id: "R_kgDONODE1"\nslug: "proj-x-old"\n---\n'
        )
        idx = self._index()
        # 候选是改名后 newowner/proj-x，字符串完全不同，但 node_id 相同
        r = idx.lookup("newowner/proj-x", "newowner/proj-x", "R_kgDONODE1")
        self.assertTrue(r["written"])
        self.assertEqual(r["reason"], "node_id")

    def test_rename_via_resolved_existing_names(self):
        # 存量旧名字段无 node_id：旧 facebook/astryx 与新 meta/astryx 同 repo 名段
        self.root.joinpath("content", "posts", "tech", "astryx.md").write_text(
            '---\ngithub_repo: "facebook/astryx"\nslug: "astryx-guide"\n---\n'
        )
        idx = self._index()
        resolved = {"facebook/astryx": {"nameWithOwner": "meta/astryx", "id": "R_kgDOQ2zHeg"}}
        r = idx.lookup("meta/astryx", "meta/astryx", "R_kgDOQ2zHeg", resolved)
        self.assertTrue(r["written"])
        self.assertEqual(r["reason"], "renamed_or_transferred")

    def test_make_slug_avoids_index_and_collision(self):
        used = {"index", "foo-bar", "foo-bar-owner"}
        self.assertNotEqual(dedup.make_slug("index", used), "index")
        s1 = dedup.make_slug("foo-bar", used, "owner")
        self.assertNotIn(s1, used)
        self.assertEqual(dedup.make_slug("Hello World!!", set()), "hello-world")


# ---------------------------------------------------------------------------
# 3. Markdown 清洗、TOC、空格与 HTML 锚点修复
# ---------------------------------------------------------------------------

class TestMarkdownHelpers(unittest.TestCase):
    def test_clean_body_strips_frontmatter_h1_and_handwritten_toc(self):
        raw = (
            "---\ntitle: bad\ndraft: false\n---\n\n# 超大标题\n\n"
            "## 📋 目录\n\n- [a](#a)\n\n## 真正的第一节\n\n正文内容。\n\n"
            "| A | B |\n|---|---|\n| 1 | 2 |\n\n```\npip install foo\n```\n\n"
            "```\nplain text sample output line one\nplain line two\n```\n"
        )
        out = publish.clean_body_markdown(raw)
        self.assertNotIn("title: bad", out)
        self.assertNotIn("# 超大标题", out)
        self.assertNotIn("[a](#a)", out)
        self.assertIn("## 真正的第一节", out)
        self.assertIn("```bash\npip install foo", out)
        self.assertIn("```text\nplain text sample", out)

    def test_spacing_does_not_corrupt_urls_or_inline_code(self):
        s = "使用Python调用`pip install requests`安装后访问[文档](https://docs.example.com/aB)即可。"
        out = publish.cjk_spacing_on_prose(s)
        self.assertIn("`pip install requests`", out)
        self.assertIn("(https://docs.example.com/aB)", out)
        self.assertIn("使用 Python 调用", out)

    def test_prose_only_respects_tilde_and_mixed_fences(self):
        s = "段落前\n\n~~~python\n值得注意的是 # 不应被误判\n~~~\n\n段落后"
        p = publish.prose_only(s)
        self.assertNotIn("不应被误判", p)
        self.assertIn("段落后", p)

    def test_hugo_slug_verified_algorithm(self):
        self.assertEqual(publish.hugo_slug("12-Factor Agents：把 LLM 应用从 Demo 拉进生产线的工程原则"),
                         "12-factor-agents把-llm-应用从-demo-拉进生产线的工程原则")
        self.assertEqual(publish.hugo_slug("Factor 1：自然语言 → 工具调用"), "factor-1自然语言--工具调用")

    def test_repair_toc_against_minified_html(self):
        md = "## 目录\n\n- [记忆衰减为什么按类型分 λ](#错误的锚点)\n\n## 记忆衰减为什么按类型分 λ\n正文\n"
        html = '<div><h2 id=目录>目录</h2><h2 id=记忆衰减为什么按类型分-λ>记忆衰减为什么按类型分 λ</h2></div>'
        # 构造 ids 集合里包含真实 id
        html += '<h2 id=记忆衰减为什么按类型分-λ>记忆衰减为什么按类型分 λ</h2>'
        # 真实标题 id 与计算 slug 不同（例如标点差异）
        html2 = '<h2 id="真实-id-abc">记忆衰减为什么按类型分 λ</h2>'
        fixed, did = publish.repair_toc_against_html(md, html2)
        # title 文本提取为「记忆衰减为什么按类型分 λ」，h2_map 能找到
        self.assertTrue(did)
        self.assertIn("(#真实-id-abc)", fixed)


# ---------------------------------------------------------------------------
# 4. Draft 质量门禁（正反例 + 100 分评分器 + AI 味门禁）
# ---------------------------------------------------------------------------

class TestQualityGate(unittest.TestCase):
    def setUp(self):
        self.tmp = make_tmp_dir("gate")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state = self.tmp / "state"
        self.ev_dir = self.tmp / "ev"
        self.ev_dir.mkdir(parents=True)
        self.cand = {
            "repo": "acme/toolkit", "url": "https://github.com/acme/toolkit", "stars": 12800, "forks": 1600,
            "language": "Python", "license": "MIT", "license_name": "MIT License",
            "latest_release": "v1.2.3", "latest_release_date": "2026-12-01T00:00:00Z",
            "commit_date": "2026-12-28T12:00:00Z", "pushed_at": "2026-12-28T12:00:00Z",
            "branch": "main", "description": "A deterministic task runner with local sandboxing.",
            "dims": {"daily": {"rank": 2, "period_stars": 500, "period_label": "today"}}, "topics_auto": [],
        }
        common.write_json(self.ev_dir / "meta.json", self.cand)
        (self.ev_dir / "readme.md").write_text(
            "# toolkit\n\nInstall with `pip install toolkit-cli` or clone:\n"
            "```bash\ngit clone https://github.com/acme/toolkit\ncd toolkit\npip install -e .\n```\n"
            "Latest stable release v1.2.3.\nOfficial docs: https://docs.example.com/quickstart\n"
            "See https://github.com/acme/toolkit/releases/tag/v1.2.3 for notes.\n"
        )

    def _good_payload(self):
        # 构造满足全部契约且非 AI 套话的优质样例正文
        body_sections = [
            ("核心设计目标与为什么需要本地沙箱", [
                "很多自动化脚本在开发机上直接执行命令，最大的风险不是跑不起来，而是把环境改坏。`toolkit` 的设计目标是让每一步任务都在可预期的边界里运行，下面看看它为什么这样设计。",
                "它把执行环境分成三层：声明层负责描述依赖，隔离层负责限制文件与网络访问，结果层负责收集退出码和产物。这样分层的好处是排错时能一眼判断问题出在哪一层。",
            ]),
            ("架构分层与模块边界", [
                "从目录结构看，核心逻辑集中在 `src/toolkit` 下，入口与策略解析分开存放，避免把 CLI 参数解析混进执行器。",
                "| 层级 | 职责 | 关键边界 |\n| --- | --- | --- |\n| 声明层 | 读取任务清单 | 只做静态校验，不执行命令 |\n| 隔离层 | 启动沙箱子进程 | 限制工作目录与权限 |\n| 结果层 | 汇总产物与日志 | 统一结构化输出 |",
            ]),
            ("安装与最小上手示例", [
                "官方 README 给出了标准的可编辑安装方式，建议在虚拟环境中操作：",
                "```bash\npython -m venv .venv\nsource .venv/bin/activate\ngit clone https://github.com/acme/toolkit\ncd toolkit\npip install -e .\n```\n",
                "下面是一个最小配置示例，声明一个只跑测试的任务：",
                "```yaml\nname: unit-check\ncommand: python -m pytest tests/\nworkdir: ./workspace\n```\n",
            ]),
            ("一条任务的完整执行流程", [
                "当你运行 `toolkit run unit-check` 时，执行器先读取配置并检查 `workdir` 是否存在。如果目录不存在，它在创建目录前会先确认路径没有指向系统敏感位置。",
                "接着隔离层 fork 出子进程并切换当前目录，父进程只保留日志句柄。子进程退出后，结果层把退出码与耗时写进汇总对象，主流程据此决定返回码。",
            ]),
            ("常见坑与错误排查", [
                "常见问题是把相对路径写成了宿主机绝对路径，导致沙箱内找不到工作目录。遇到路径错误时，先用 `toolkit doctor` 检查解析后的配置路径，再确认虚拟环境已激活。",
                "另一个容易忽视的细节是环境变量透传：默认情况下沙箱只透传白名单变量，因此脚本里依赖的自定义变量需要在配置中显式声明。",
            ]),
            ("适用边界与不推荐的使用场景", [
                "它适合本地开发和 CI 中的中小规模任务编排，但不适合替代完整的分布式调度系统。若你需要跨上百台机器的排队与资源配额，应该考虑专门的集群调度器。",
            ]),
            ("自测与动手练习", [
                "自测 1：如果把 `workdir` 改成不存在的嵌套目录，观察报错信息属于哪一层。练习：写一个包含两个依赖步骤的清单，并验证第二步只在第一步退出码为 0 时启动。",
            ]),
            ("深入源码的下一步", [
                "想继续进阶的读者，下一步可以先读执行器的入口函数，对照上面的三层模型追踪一次配置解析到子进程回收的完整调用链。",
            ]),
            ("参考资料", [
                f"- [项目仓库]({self.cand['url']})\n- [官方快速上手文档](https://docs.example.com/quickstart)",
            ]),
        ]
        body = ""
        for h, paras in body_sections:
            body += f"\n## {h}\n\n" + "\n\n".join(paras) + "\n"
        # 多补两段真实机制说明，确保正文中文字符数远超 1200
        extra_h2 = [
            ("配置解析顺序与显式声明原则", [
                "配置加载分三步：先读项目根目录的默认清单，再叠加用户传入的文件路径，最后用命令行参数覆盖少量开关。覆盖顺序明确之后，团队协作时就不容易因为本地配置差异产生争议。",
                "默认值只在用户没有显式给出对应键时才生效。比如超时时间未填写时使用内置默认秒数，但一旦用户写了 0，脚本尊重用户的显式设置而不是悄悄改回默认值。这种区分「未设置」与「设置为零」的做法很值得借鉴。",
                "很多脚本工具出问题都源于隐式行为：在当前目录找到了配置文件就直接用，在父进程读到了环境变量就直接继承给子进程。这个工具把隐式依赖显式化：清单里没写的变量不透传，工作目录必须落在声明的根目录之下。",
            ]),
            ("日志与退出码如何设计", [
                "执行器把标准输出和标准错误分开收集，但对人类读者展示时合并成带时间顺序的事件流。这样做既方便机器解析，也不会丢失错误发生的先后顺序。",
                "退出码约定也很朴素：0 表示全部成功，非零表示具体失败类别。脚本作者可以据此写后续分支，而不必用正则去匹配日志文本里的英文短语。",
                "对于需要长时间运行的任务，主进程会定期刷新状态文件。即使外部监控每隔几秒读一次，也不会阻塞正在执行的子进程。",
            ]),
        ]
        for h, paras in extra_h2:
            body += f"\n## {h}\n\n" + "\n\n".join(paras) + "\n"
        body += "\n## 参考资料\n\n" + "\n".join(body_sections[-1][1]) + "\n"
        return {
            "title": "toolkit：把本地命令执行变成有边界的三层任务管线",
            "description": "toolkit 把本地命令执行拆成声明、隔离与结果收集三层，明确定义配置覆盖顺序与沙箱目录边界。本文拆解它的执行链路、最小用法与常见路径错误排查，适合需要在开发机或 CI 里安全编排脚本的工程师。",
            "tags": ["Python", "任务编排", "沙箱"],
            "topics": [],
            "shape": "原理拆解",
            "lead": (
                "让脚本跑起来很容易，难的是让它在半年后的另一台机器上依然按同样方式跑，并且出错时不把环境搞乱。`toolkit` 走的是一条朴素但实用的路：不追求大而全的调度平台，而是把本地任务执行的边界、覆盖顺序和退出语义先定义清楚。\n\n"
                "读完下面的拆解，你会理解它为什么要把声明、隔离和结果收集拆开，以及它的最小用法、常见路径坑和适用边界。"
            ),
            "body": body,
        }

    def test_good_payload_passes_static_and_assembles_to_100(self):
        payload = self._good_payload()
        with EnvGuard(self.state, REAL_ROOT):
            clean, errs = publish.validate_payload(payload, self.cand, self.ev_dir)
            self.assertEqual(errs, [], f"good payload should pass, got: {errs}")
            full = publish.assemble_markdown(self.cand, clean, "toolkit-sandbox-runner")
            dims, score = publish.score_article_full(REAL_ROOT, full)
            self.assertEqual(score, 100, f"expected 100 score, got {score} {dims}")
            # 检查 frontmatter 字段顺序与 lint 关键约束
            sp = common.split_frontmatter(full)
            self.assertIsNotNone(sp)
            self.assertIn('categories: ["技术笔记"]', sp[1])
            self.assertIn('github_repo: "acme/toolkit"', sp[1])
            self.assertIn('source_key: "gh:acme/toolkit"', sp[1])
            self.assertNotIn("weight:", sp[1])
            self.assertNotIn("hiddenFromHomePage", sp[1])
            tmp_md = self.tmp / "check-full.md"
            tmp_md.write_text(full, encoding="utf-8")
            ok_ai, ai_errs = publish.check_ai_tone_gate(REAL_ROOT, tmp_md)
            self.assertTrue(ok_ai, f"ai tone gate failed: {ai_errs}")

    def test_negative_cases_caught(self):
        cases = [
            ("AI 套话", lambda p: p.update(body=p["body"] + "\n值得注意的是，这一点很重要。\n"), "AI 套话"),
            ("内部流程泄漏", lambda p: p.update(lead=p["lead"] + " 本稿经 github-article-writer 处理。"), "内部流程词"),
            ("本机路径", lambda p: p.update(body=p["body"] + "\n```bash\ncd /Users/matrix/project\n```\n"), "路径"),
            ("幻觉链接", lambda p: p.update(body=p["body"].replace("https://docs.example.com/quickstart", "https://docs.example.com/never-exist")) , "不在证据白名单内"),
            ("幻觉版本", lambda p: p.update(body=p["body"] + "\n版本 `v99.88.77` 引入了特性。\n"), "版本号"),
            ("错误 clone", lambda p: p.update(body=p["body"] + "\n```bash\ngit clone https://github.com/stranger/other-repo\n```\n"), "git clone"),
            ("短 description", lambda p: p.update(description="太短了。"), "50~100"),
            ("空泛标签", lambda p: p.update(tags=["开源", "Python"]), "空泛"),
            ("非法 topic", lambda p: p.update(topics=["not-a-topic"]), "未登记"),
            ("缺排查词", lambda p: p.update(body=p["body"].replace("排查", "处理").replace("错误", "状况")), "主题词"),
            ("两个模板标题", lambda p: p.update(body=p["body"] + "\n## 学习目标\n\n甲。\n\n## 自测问题\n\n乙。\n"), "模板化标题"),
            ("超短正文", lambda p: p.update(body="## 一\n\n短。\n\n## 二\n\n短。\n\n## 三\n\n短。\n\n## 四\n\n短。\n\n## 五\n\n短。\n"), "中文字符数不足"),
        ]
        for name, mut, expect_kw in cases:
            p = self._good_payload()
            mut(p)
            with EnvGuard(self.state, REAL_ROOT):
                _, errs = publish.validate_payload(p, self.cand, self.ev_dir)
            joined = "\n".join(errs)
            self.assertTrue(any(expect_kw in e for e in errs), f"[{name}] expected '{expect_kw}' in {joined}")


# ---------------------------------------------------------------------------
# 5. 锁与幂等状态机（隔离 state 目录）
# ---------------------------------------------------------------------------

class TestLockAndStateMachine(unittest.TestCase):
    def setUp(self):
        self.tmp = make_tmp_dir("state")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state = self.tmp / "state"

    def test_atomic_lock_and_stale_reclaim(self):
        with EnvGuard(self.state, REAL_ROOT):
            ok1, _ = run_daily.acquire_lock("2026-12-29", "daily")
            self.assertTrue(ok1)
            ok2, info2 = run_daily.acquire_lock("2026-12-29", "daily")
            self.assertFalse(ok2)
            # 伪造已死 PID 的陈旧锁
            lock_p = run_daily._lock_path()
            common.write_json(lock_p, {"pid": 99999999, "host": __import__("socket").gethostname(), "heartbeat_epoch": time.time() - 100000})
            ok3, _ = run_daily.acquire_lock("2026-12-29", "daily")
            self.assertTrue(ok3)
            run_daily.release_lock()
            self.assertFalse(run_daily._lock_path().exists())

    def test_lease_survives_dead_creator_pid_and_expires_cleanly(self):
        with EnvGuard(self.state, REAL_ROOT):
            ok1, payload = run_daily.acquire_lock("2026-12-29", "daily")
            self.assertTrue(ok1)
            # prepare 退出后 pid 变成死 pid，但只要租约未到期锁仍有效
            lock_p = run_daily._lock_path()
            data = common.read_json(lock_p)
            data["pid"] = 99999999
            common.write_json(lock_p, data)
            self.assertTrue(run_daily.lock_is_live(run_daily.read_lock()))
            ok2, _ = run_daily.acquire_lock("2026-12-29", "daily")
            self.assertFalse(ok2, "租约未过期时不允许其它 prepare 抢占覆盖 plan")
            # 过期租约可被接管
            data["expires_epoch"] = time.time() - 1
            common.write_json(lock_p, data)
            self.assertFalse(run_daily.lock_is_live(run_daily.read_lock()))
            ok3, _ = run_daily.acquire_lock("2026-12-29", "daily")
            self.assertTrue(ok3)
            run_daily.release_lock()

    def test_finish_mutex_blocks_second_caller_and_recovers_after_release(self):
        with EnvGuard(self.state, REAL_ROOT):
            with run_daily.finish_mutex(timeout_s=2):
                with self.assertRaises(common.PipelineError) as ctx:
                    with run_daily.finish_mutex(timeout_s=1.5):
                        pass
                self.assertEqual(ctx.exception.stage, "finish_mutex")
            # 释放后可立即重新获取（进程/上下文退出不残留死锁）
            with run_daily.finish_mutex(timeout_s=2):
                pass

    def test_prepare_skips_already_published_day_without_network(self):
        with EnvGuard(self.state, REAL_ROOT):
            ledger = dedup.load_ledger()
            today = common.now_cn().strftime("%Y-%m-%d")
            ledger["days"][today] = {"status": "published", "slugs": ["already-live-slug"]}
            dedup.save_ledger(ledger)
            # monkeypatch verify_online 不访问外网
            orig = run_daily.verify_online
            run_daily.verify_online = lambda slugs, repos, timeout_s=60, poll_interval=15: {
                "articles": {s: {"ok": True, "http_code": 200} for s in slugs},
                "category": {"tech_ascii": {"ok": True}}, "all_ok": True,
            }
            try:
                args = run_daily.main  # 直接构造 Namespace
                ns = __import__("argparse").Namespace(
                    count=2, date=today, force=False, repo="", allow_update=False,
                    min_stars=1000, active_days=60, offline_html="", no_git_sync=True, online_timeout=5,
                )
                res = run_daily.cmd_prepare(ns)
            finally:
                run_daily.verify_online = orig
            self.assertEqual(res["status"], "skipped_already_published")
            self.assertEqual(res["next_action"], "done")
            self.assertFalse(run_daily._lock_path().exists())


# ---------------------------------------------------------------------------
# 6. 临时 Git 仓库上的安全提交（脏文件保护 / 幂等 / 跨机去重 / 范围闸）
# ---------------------------------------------------------------------------

class TestGitSafety(unittest.TestCase):
    def setUp(self):
        self.tmp = make_tmp_dir("git")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bare = self.tmp / "origin.git"
        self.repo = self.tmp / "work"
        self.repo2 = self.tmp / "other-clone"

        common.run(["git", "init", "--bare", "-b", "main", str(self.bare)], cwd=self.tmp, check=True)
        common.run(["git", "init", "-b", "main", str(self.repo)], cwd=self.tmp, check=True)
        common.run(["git", "config", "user.name", "Test User"], cwd=self.repo, check=True)
        common.run(["git", "config", "user.email", "test@example.com"], cwd=self.repo, check=True)
        (self.repo / "content" / "posts" / "tech").mkdir(parents=True)
        (self.repo / "content" / "posts" / "tech" / "existing.md").write_text(
            '---\ntitle: "Existing"\ngithub_repo: "acme/existing"\nslug: "existing"\n---\nold body\n'
        )
        (self.repo / "prompts").mkdir(parents=True)
        (self.repo / "prompts" / "01-cover.md").write_text("original cover prompt\n")
        common.run(["git", "add", "--", "content/posts/tech/existing.md", "prompts/01-cover.md"], cwd=self.repo, check=True)
        common.run(["git", "commit", "-m", "init"], cwd=self.repo, check=True)
        common.run(["git", "remote", "add", "origin", str(self.bare)], cwd=self.repo, check=True)
        common.run(["git", "push", "-u", "origin", "main"], cwd=self.repo, check=True)
        # 第二个克隆模拟另一台机器并发推送
        common.run(["git", "clone", str(self.bare), str(self.repo2)], cwd=self.tmp, check=True)
        common.run(["git", "config", "user.name", "Other Bot"], cwd=self.repo2, check=True)
        common.run(["git", "config", "user.email", "other@example.com"], cwd=self.repo2, check=True)

        # 模拟 02:00 公众号自动化留下的未提交脏文件
        (self.repo / "content" / "posts" / "tech" / "existing.md").write_text(
            '---\ntitle: "Existing"\ngithub_repo: "acme/existing"\nslug: "existing"\n---\nUSER DIRTY EDIT\n'
        )
        (self.repo / "prompts" / "01-cover.md").write_text("USER DIRTY COVER\n")

    def _validated_item(self, slug: str, repo: str, nid: str = "R_test1"):
        return {
            "slug": slug, "rel": f"content/posts/tech/{slug}.md", "title": f"{repo} 测试标题",
            "repo": repo, "node_id": nid, "score": 100, "dims": {},
        }

    def test_explicit_commit_preserves_dirty_and_is_idempotent(self):
        item = self._validated_item("brand-new-slug", "acme/newtool")
        rel = item["rel"]
        (self.repo / rel).write_text(
            f'---\ntitle: "New"\ngithub_repo: "{item["repo"]}"\nslug: "{rel.split("/")[-1][:-3]}"\n---\nhello new\n'
        )
        with EnvGuard(self.repo / "state-test", self.repo):
            r1 = publish.commit_and_push_if_changed(self.repo, [rel], [item], push=True, verify_online_flag=False)
            self.assertTrue(r1["committed"], r1)
            self.assertTrue(r1["pushed"], r1)
            names = common.git(self.repo, "show", "--name-only", "--format=", "HEAD", check=True).stdout.split()
            self.assertEqual(names, [rel], f"commit must only include target file, got {names}")
            # 用户脏文件仍未提交且内容原样保留
            status = common.git(self.repo, "status", "--porcelain").stdout
            self.assertIn("content/posts/tech/existing.md", status)
            self.assertIn("prompts/01-cover.md", status)
            self.assertIn("USER DIRTY EDIT", (self.repo / "content/posts/tech/existing.md").read_text())
            head_after_1 = common.git(self.repo, "rev-parse", "HEAD", check=True).stdout.strip()

            # 第二次完全幂等：不 commit 不 push，HEAD 不变
            r2 = publish.commit_and_push_if_changed(self.repo, [rel], [item], push=True, verify_online_flag=False)
            self.assertFalse(r2["committed"])
            self.assertFalse(r2["pushed"])
            self.assertTrue(r2["skipped"])
            head_after_2 = common.git(self.repo, "rev-parse", "HEAD", check=True).stdout.strip()
            self.assertEqual(head_after_1, head_after_2)

    def test_remote_cross_machine_duplicate_is_blocked_and_local_file_rolled_back(self):
        # 另一台机器先在 origin/main 上提交了同仓库的另一文件名文章
        other_md = self.repo2 / "content" / "posts" / "tech" / "other-name-for-same-repo.md"
        other_md.write_text('---\ntitle: "Remote"\ngithub_repo: "acme/duprepo"\nslug: "other-name-for-same-repo"\n---\nremote\n')
        common.run(["git", "add", "--", "content/posts/tech/other-name-for-same-repo.md"], cwd=self.repo2, check=True)
        common.run(["git", "commit", "-m", "other machine writes repo"], cwd=self.repo2, check=True)
        common.run(["git", "push", "origin", "main"], cwd=self.repo2, check=True)

        item = self._validated_item("local-slug-for-same", "acme/duprepo", nid="R_other_nid")
        rel = item["rel"]
        (self.repo / rel).write_text(
            f'---\ntitle: "Local"\ngithub_repo: "{item["repo"]}"\nslug: "local-slug-for-same"\n---\nlocal\n'
        )
        with EnvGuard(self.repo / "state-test", self.repo):
            r = publish.commit_and_push_if_changed(self.repo, [rel], [item], push=True, verify_online_flag=False)
        self.assertTrue(r.get("remote_dedup_skipped"), r)
        self.assertFalse(r["committed"])
        self.assertFalse((self.repo / rel).exists(), "本地被拦下的冗余文件应已回滚删除")
        # 用户脏文件没受影响
        self.assertIn("USER DIRTY EDIT", (self.repo / "content/posts/tech/existing.md").read_text())


# ---------------------------------------------------------------------------
# 7. 对抗性回归测试（复现 PoC 与边界攻击场景）
# ---------------------------------------------------------------------------

def make_valid_payload_for(repo: str, docs_url: str = "https://docs.example.com/quickstart") -> dict:
    rn = repo.split("/", 1)[1]
    body = (
        "## 设计目标与为什么这样分层\n\n"
        f"{rn} 的设计目标是把复杂的本地操作收敛为可预期的状态机，下面解释为什么这样取舍。\n\n"
        "## 模块边界与数据流\n\n| 模块 | 职责 |\n| --- | --- |\n| 入口 | 解析参数 |\n| 执行 | 运行任务 |\n\n"
        "## 最小上手示例\n\n```bash\ngit clone https://github.com/" + repo + "\ncd " + rn + "\n```\n\n"
        "```python\nprint('hello world')\n```\n\n"
        "## 常见坑与错误排查\n\n常见问题集中在路径与权限，遇到报错先看退出码与错误输出定位原因。\n\n"
        "## 适用边界\n\n适合本地任务编排，不适合替代分布式集群调度。\n\n"
        "## 自测与动手练习\n\n自测：检查退出码。练习：修改配置观察差异。\n\n"
        "## 深入源码的下一步\n\n下一步可以进阶阅读执行器的核心实现文件。\n\n"
        "## 参考资料\n\n- [仓库](https://github.com/" + repo + ")\n- [文档](" + docs_url + ")\n"
    )
    extra_chunk = (
        "\n\n补充机制说明：缓存失效策略按 key 的命名空间做隔离，避免不同租户之间互相污染本地状态与磁盘文件。"
        "解析器先校验 schema 再进入执行阶段，任何字段类型错误或缺失字段都在提交事务之前提前返回明确提示。"
        "日志按级别写入标准错误流，便于外部 CI 系统直接采集、过滤与归档，同时不会污染标准输出的结构化结果。"
        "默认超时为三十秒，调用方可以在配置文件中覆盖该数值而不需要修改任何源代码文件，这也是可维护性的关键。"
        "另外在异常恢复路径上，执行器会把已经写入临时目录的中间产物登记在清理列表里，无论哪一步抛出异常都会逆序回收。"
    )
    body += extra_chunk * 6
    return {
        "title": f"{rn}：把本地命令执行收敛为可验证状态机的设计",
        "description": f"{rn} 将本地命令执行拆分为参数解析与受控执行两层，明确错误退出码与超时语义。本文拆解其模块边界、最小用法与常见问题排查路径，适合需要稳定编排本地脚本的开发者参考。",
        "tags": ["Python", "任务编排", "可靠性"],
        "topics": [],
        "shape": "快速上手",
        "lead": (
            "写一个本地自动化脚本不难，难的是出错时留下清晰的现场而不是半改状态。这个项目把参数校验与真实执行分开，"
            "让每一步失败都能对应到明确的退出码和错误上下文。"
            "\n\n下面从模块划分、最小示例和常见报错三个角度把它拆开看。"
        ),
        "body": body,
    }


class TestAdversarialRegressions(unittest.TestCase):
    def setUp(self):
        self.tmp = make_tmp_dir("adv")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state = self.tmp / "state"

    def _mk_git_repo(self, name: str, with_remote: bool = False):
        r = self.tmp / name
        (r / "content" / "posts" / "tech").mkdir(parents=True)
        (r / "scripts").mkdir(parents=True)
        shutil.copy(REAL_ROOT / "scripts" / "optimize-article-to-100.py", r / "scripts" / "optimize-article-to-100.py")
        (r / "hugo.toml").write_text("baseURL='https://txtmix.com/'\n")
        (r / "content" / "posts" / "tech" / "base.md").write_text('---\ntitle: "Base"\ndraft: false\n---\nbase\n')
        (r / "shared.txt").write_text("shared base\n")
        common.git(r, "init", "-b", "main", check=True)
        common.git(r, "config", "user.name", "T")
        common.git(r, "config", "user.email", "t@t")
        common.git(r, "add", ".")
        common.git(r, "commit", "-m", "init")
        bare = None
        if with_remote:
            bare = self.tmp / f"{name}-origin.git"
            common.run(["git", "init", "--bare", "-b", "main", str(bare)], cwd=self.tmp, check=True)
            common.git(r, "remote", "add", "origin", str(bare))
            common.git(r, "push", "-u", "origin", "main", check=True)
        return r, bare

    def _ev_dir(self, root: Path, cand: dict, extra_urls: str = "") -> Path:
        d = self.tmp / f"ev-{cand['repo'].replace('/', '_')}"
        d.mkdir(parents=True, exist_ok=True)
        common.write_json(d / "meta.json", cand)
        common.write_json(d / "paths.json", ["src/real.py", "src/core/engine.py", "docs/guide.md"])
        (d / "readme.md").write_text(
            f"# {cand['repo']}\nInstall `pip install demo` and see https://docs.example.com/quickstart {extra_urls}\n```bash\ngit clone https://github.com/{cand['repo']}\n```\n"
        )
        return d

    def test_timeout_run_returns_124_not_exception(self):
        import time as _t
        t0 = _t.time()
        p = common.run(["python3", "-c", "import time; time.sleep(5)"], timeout=1)
        self.assertEqual(p.returncode, 124)
        self.assertLess(_t.time() - t0, 3.0)

    def test_mixed_fences_and_eof_closing_fence(self):
        text = "外层\n\n````markdown\n```bash\n中文English不加空格\n```\n末尾仍在外层代码块\n````"
        blocks, closed = publish.extract_code_blocks(text)
        self.assertTrue(closed, "以闭合围栏结尾（无尾换行）不能误判为未闭合")
        self.assertEqual(len(blocks), 1)
        self.assertIn("```bash", blocks[0]["content"])
        p = publish.prose_only(text)
        self.assertNotIn("不加空格", p)
        self.assertIn("外层", p)
        sp = publish.cjk_spacing_on_prose("中文English\n~~~\n中文English\n```\n~~~\n后段中文abc")
        self.assertIn("中文English\n```", sp, "~~~ 块内的 ``` 不能提前关闭围栏导致代码被改空格")

    def test_link_whitelist_repo_subpath_strict(self):
        repo = "acme/toolkit"
        urls = {"https://github.com/acme/toolkit", "https://docs.example.com/quickstart"}
        files = {"src/real.py", "src/core/engine.py", "docs/guide.md"}
        self.assertTrue(publish._url_allowed("https://github.com/acme/toolkit/blob/main/src/real.py", urls, repo, files))
        self.assertTrue(publish._url_allowed("https://github.com/acme/toolkit/tree/main/src/core", urls, repo, files))
        self.assertFalse(publish._url_allowed("https://github.com/acme/toolkit/blob/main/docs/nonexistent.md", urls, repo, files), "仓库内不存在的文件路径必须拦截")

    def test_lead_inline_pipe_not_rejected(self):
        cand = {"repo": "acme/toolkit", "url": "https://github.com/acme/toolkit"}
        ev = self._ev_dir(self.tmp, cand)
        p = make_valid_payload_for("acme/toolkit")
        p["lead"] = p["lead"] + " 日常查看进程可用 `ps aux | grep python` 过滤。"
        with EnvGuard(self.state, REAL_ROOT):
            _, errs = publish.validate_payload(p, cand, ev)
        self.assertFalse(any("lead 导语保持纯段落" in e for e in errs), f"误伤行内管道符: {errs}")

    def test_news_bulletin_single_link_does_not_mark_repo_written(self):
        root = self.tmp / "news-repo"
        (root / "content" / "posts" / "news").mkdir(parents=True)
        (root / "content" / "posts" / "news" / "morning.md").write_text(
            '---\ntitle: "AI新闻早报 2026-12-29"\ncategories: ["行业快讯"]\ndraft: false\n---\n今天只有一条开源动态提到 https://github.com/anthropics/some-tool 值得关注。\n'
        )
        (root / "hugo.toml").write_text("x=1")
        with EnvGuard(self.state, root):
            idx = dedup.WrittenIndex(root, ledger={})
        self.assertNotIn("anthropics/some-tool", idx.by_repo_lower)

    def test_uncommitted_orphan_file_does_not_block_repo_but_reserves_slug(self):
        root, _ = self._mk_git_repo("uncommitted")
        # 放一个未 git add 的孤儿草稿文件（模拟历史遗留）
        (root / "content" / "posts" / "tech" / "orphan-slug.md").write_text(
            '---\ntitle: "Ghost Tool"\ngithub_repo: "GhostOrg/ghost-tool"\nslug: "orphan-slug"\n---\n未提交孤儿\n'
        )
        with EnvGuard(self.state, root):
            idx = dedup.WrittenIndex(root, ledger={})
        self.assertNotIn("ghostorg/ghost-tool", idx.by_repo_lower, "未提交孤儿文件不得把仓库永久锁死")
        self.assertIn("orphan-slug", idx.used_slugs, "孤儿文件占用的 slug 仍需避让防覆盖")

    def test_commit_rejected_rolls_back_real_files_and_index(self):
        root, _ = self._mk_git_repo("commitfail")
        hooks = root / "hooks"
        hooks.mkdir()
        hk = hooks / "pre-commit"
        hk.write_text("#!/bin/sh\necho 'hook reject reason' >&2\nexit 1\n")
        hk.chmod(0o755)
        common.git(root, "config", "core.hooksPath", "hooks")

        cand = {"repo": "acme/newpkg", "node_id": "R_new1", "url": "https://github.com/acme/newpkg", "latest_release": "v1.0.0", "stars": 500, "forks": 50, "branch": "main"}
        ev = self._ev_dir(self.tmp, cand)
        payload = make_valid_payload_for("acme/newpkg")
        before_head = common.git(root, "rev-parse", "HEAD").stdout.strip()
        with EnvGuard(self.state, root):
            res = publish.prepare_and_publish(
                [(cand, payload, ev, "newpkg-state-machine", None)],
                root=root, commit=True, push=False, build_check=False, strict_dedup=False,
            )
        self.assertEqual(res.get("status"), "rejected_git_commit", res)
        self.assertFalse((root / "content" / "posts" / "tech" / "newpkg-state-machine.md").exists(), "commit 失败绝不能留孤儿文件在 content/")
        self.assertEqual(common.git(root, "diff", "--cached", "--name-only").stdout.strip(), "", "index 不得残留暂存")
        self.assertEqual(common.git(root, "rev-parse", "HEAD").stdout.strip(), before_head)

    def test_push_failure_keeps_local_commit_and_resume_pushes_same_commit(self):
        root, bare = self._mk_git_repo("pushfail", with_remote=True)
        cand = {"repo": "acme/pushpkg", "node_id": "R_push1", "url": "https://github.com/acme/pushpkg", "latest_release": "v1.0.0", "stars": 500, "forks": 50, "branch": "main"}
        ev = self._ev_dir(self.tmp, cand)
        payload = make_valid_payload_for("acme/pushpkg")

        # 用远端 bare 仓库的 pre-receive 钩子拒绝 push（fetch 仍可用，精确模拟「本地 commit 成功、远端拒收 push」）
        good_url = str(bare)
        pr = bare / "hooks" / "pre-receive"
        pr.write_text("#!/bin/sh\necho 'remote pre-receive reject' >&2\nexit 1\n")
        pr.chmod(0o755)
        with EnvGuard(self.state, root):
            # monkeypatch verify_online 避免任何外网请求
            orig_v = publish.verify_online
            publish.verify_online = lambda *a, **k: {"articles": {}, "category": {"tech_ascii": {"ok": True}}, "all_ok": True}
            try:
                res1 = publish.prepare_and_publish(
                    [(cand, payload, ev, "pushpkg-recovery", None)],
                    root=root, commit=True, push=True, verify_online_flag=True, build_check=False, strict_dedup=False,
                    day_key_override="2026-12-29",
                )
            finally:
                publish.verify_online = orig_v
            self.assertEqual(res1.get("status"), "committed_not_pushed", res1)
            self.assertTrue(res1.get("committed"))
            local_head = common.git(root, "rev-parse", "HEAD").stdout.strip()
            ledger = dedup.load_ledger()
            self.assertEqual(ledger["days"]["2026-12-29"]["status"], "committed_not_pushed")
            self.assertNotIn("acme/pushpkg", ledger.get("by_repo_lower", {}), "未推成功时不得写入已发布身份集合导致下次跳过补推")

            # 移除远端拒绝钩子，执行续推恢复（不重造新提交！）
            pr.unlink()
            publish.verify_online = lambda *a, **k: {"articles": {"pushpkg-recovery": {"ok": True, "http_code": 200}}, "category": {"tech_ascii": {"ok": True}}, "all_ok": True}
            try:
                rel = "content/posts/tech/pushpkg-recovery.md"
                r2 = publish.ensure_pushed_and_verify(root, ["pushpkg-recovery"], [rel], {"pushpkg-recovery": "acme/pushpkg"}, online_timeout=10)
            finally:
                publish.verify_online = orig_v
            self.assertTrue(r2["pushed"], r2)
            self.assertTrue(r2["online_confirmed"])
            self.assertEqual(common.git(root, "rev-parse", "HEAD").stdout.strip(), local_head, "续推绝不能产生第二个新 commit")
            remote_head = common.git(root, "ls-remote", "origin", "refs/heads/main").stdout.split()[0]
            self.assertEqual(remote_head, local_head, "远端 main 必须包含同一提交")

    def test_dirty_overlap_guard_blocks_rebase_and_preserves_user_file(self):
        work, bare = self._mk_git_repo("overlap", with_remote=True)
        w2 = self.tmp / "overlap-w2"
        common.run(["git", "clone", str(bare), str(w2)], cwd=self.tmp, check=True)
        common.git(w2, "config", "user.name", "R")
        common.git(w2, "config", "user.email", "r@r")
        (w2 / "shared.txt").write_text("remote edit\n")
        common.git(w2, "add", "shared.txt")
        common.git(w2, "commit", "-m", "remote touch shared")
        common.git(w2, "push", "origin", "main", check=True)

        # 本地未提交脏文件正是 shared.txt（外加另一个不冲突的 local.txt）
        (work / "shared.txt").write_text("LOCAL USER UNCOMMITTED EDIT\n")
        (work / "local.txt").write_text("keep me\n")
        with self.assertRaises(common.PipelineError) as ctx:
            publish.sync_remote_and_rebase_if_needed(work)
        self.assertEqual(ctx.exception.stage, "git_dirty_overlap")
        self.assertEqual((work / "shared.txt").read_text(), "LOCAL USER UNCOMMITTED EDIT\n", "用户未提交文件不得出现冲突标记或被改写")
        self.assertEqual(common.git(work, "status", "--porcelain").stdout.count("UU"), 0)
        self.assertEqual(common.git(work, "stash", "list").stdout.strip(), "", "不得产生 autostash 残留")

    def test_non_overlapping_dirty_file_survives_safe_rebase(self):
        work, bare = self._mk_git_repo("nonoverlap", with_remote=True)
        (work / "local-only.md").write_text("base local\n")
        common.git(work, "add", "local-only.md")
        common.git(work, "commit", "-m", "add local-only")
        common.git(work, "push", "origin", "main", check=True)

        w2 = self.tmp / "nonoverlap-w2"
        common.run(["git", "clone", str(bare), str(w2)], cwd=self.tmp, check=True)
        common.git(w2, "config", "user.name", "R")
        common.git(w2, "config", "user.email", "r@r")
        (w2 / "remote-only.md").write_text("remote file\n")
        common.git(w2, "add", "remote-only.md")
        common.git(w2, "commit", "-m", "remote add")
        common.git(w2, "push", "origin", "main", check=True)

        (work / "local-only.md").write_text("USER UNCOMMITTED CHANGE ON LOCAL FILE\n")
        info = publish.sync_remote_and_rebase_if_needed(work)
        self.assertTrue(info["rebased"])
        self.assertEqual((work / "local-only.md").read_text(), "USER UNCOMMITTED CHANGE ON LOCAL FILE\n")
        self.assertTrue((work / "remote-only.md").is_file())
        self.assertEqual(common.git(work, "stash", "list").stdout.strip(), "")

    def test_temporary_worktree_isolates_dirty_main_worktree_and_cleans_up(self):
        root, _ = self._mk_git_repo("worktree")
        (root / "content" / "posts" / "tech" / "base.md").write_text("DIRTY WORKING TREE CONTENT\n")
        st = self.state
        with EnvGuard(st, root):
            wt_path = None
            with publish.temporary_worktree(root, base_ref="HEAD") as wt:
                wt_path = wt
                self.assertEqual((wt / "content" / "posts" / "tech" / "base.md").read_text(), '---\ntitle: "Base"\ndraft: false\n---\nbase\n')
                (wt / "content" / "posts" / "tech" / "in-wt.md").write_text("only in worktree\n")
                # 主工作区完全看不到 worktree 内的实验文件
                self.assertFalse((root / "content" / "posts" / "tech" / "in-wt.md").exists())
            self.assertFalse(wt_path.exists(), "退出上下文后临时 worktree 必须删除")
        self.assertIn("DIRTY WORKING TREE CONTENT", (root / "content" / "posts" / "tech" / "base.md").read_text())




class TestOrchestratorResumeStateMachine(unittest.TestCase):
    def setUp(self):
        self.tmp = make_tmp_dir("orch")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state = self.tmp / "state"

    def test_prepare_on_committed_not_pushed_resumes_push_without_discovery(self):
        with EnvGuard(self.state, REAL_ROOT):
            today = common.now_cn().strftime("%Y-%m-%d")
            ledger = dedup.load_ledger()
            ledger["days"][today] = {"status": "committed_not_pushed", "slugs": ["s1", "s2"], "last_commit_sha": "abc123"}
            dedup.save_ledger(ledger)
            run_dir = run_daily._run_dir(today)
            cand_item = lambda slug, repo: {
                "repo": repo, "slug": slug, "draft_json": str(run_dir / f"{slug}.json"),
                "context_md": str(run_dir / f"{slug}.md"), "evidence_dir": str(run_dir),
                "shape_hint": "项目导读", "rel_override": None, "evidence_usable": True,
                "candidate": {"repo": repo, "node_id": f"N_{slug}"},
            }
            common.write_json(run_dir / "plan.json", {
                "run_date": today, "mode": "daily", "target_count": 2,
                "candidates": [cand_item("s1", "a/s1"), cand_item("s2", "b/s2")], "published": [], "pending_push": [],
            })

            orig_ens, orig_disc = run_daily.ensure_pushed_and_verify, run_daily.discover_candidates
            run_daily.ensure_pushed_and_verify = lambda root, slugs, rels, repos_map, online_timeout=10: {
                "pushed": True, "status": "published", "online_confirmed": True, "commit_sha": "abc123",
                "online": {"all_ok": True, "articles": {}, "category": {"tech_ascii": {"ok": True}}},
            }
            def _boom(*a, **k):
                raise AssertionError("断点恢复阶段绝不能重新跑选题 discovery")
            run_daily.discover_candidates = _boom
            try:
                ns = __import__("argparse").Namespace(
                    count=2, date=today, force=False, repo="", allow_update=False,
                    min_stars=1000, active_days=60, offline_html="", no_git_sync=False, online_timeout=10,
                )
                res = run_daily.cmd_prepare(ns)
            finally:
                run_daily.ensure_pushed_and_verify, run_daily.discover_candidates = orig_ens, orig_disc
            self.assertEqual(res["next_action"], "done")
            self.assertEqual(res["status"], "resumed_published")
            new_ledger = dedup.load_ledger()
            self.assertIn("a/s1", new_ledger["by_repo_lower"], "补推成功后必须把身份写入去重库")
            self.assertIn("b/s2", new_ledger["by_repo_lower"])

    def test_finish_on_deployment_pending_never_calls_publish_until_confirmed(self):
        with EnvGuard(self.state, REAL_ROOT):
            today = common.now_cn().strftime("%Y-%m-%d")
            ledger = dedup.load_ledger()
            ledger["days"][today] = {"status": "deployment_pending", "slugs": ["s1"], "last_commit_sha": "abc123"}
            dedup.save_ledger(ledger)
            orig_ens, orig_pp = run_daily.ensure_pushed_and_verify, run_daily.prepare_and_publish
            run_daily.ensure_pushed_and_verify = lambda root, slugs, rels, repos_map, online_timeout=10: {
                "pushed": True, "status": "deployment_pending", "online_confirmed": False, "commit_sha": "abc123",
                "online": {"all_ok": False, "articles": {"s1": {"http_code": 404, "ok": False}}, "category": {"tech_ascii": {"ok": False}}},
            }
            def _boom(*a, **k):
                raise AssertionError("deployment_pending 未确认前绝不能调用 prepare_and_publish 写新文章")
            run_daily.prepare_and_publish = _boom
            try:
                ns = __import__("argparse").Namespace(
                    date=today, force=False, no_commit=False, no_push=False,
                    no_online_check=False, online_timeout=10,
                )
                res = run_daily.cmd_finish(ns)
            finally:
                run_daily.ensure_pushed_and_verify, run_daily.prepare_and_publish = orig_ens, orig_pp
            self.assertEqual(res["next_action"], "wait_and_rerun_verify")
            self.assertEqual(res["status"], "published_pending_deploy")
            # 且报告已落盘
            self.assertTrue((run_daily._run_dir(today) / "report.md").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
