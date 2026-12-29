# 更新日志

| 版本 | 日期 | 作者 | 变更说明 |
| ------ | ------ | ------ | ---------- |
| v2.0.0 | 2026-12-29 | WorkBuddy | **全量重构为自包含可执行管线**。新增 `scripts/{common,contract,dedup,discover,evidence,publish,run_daily,test_github_writer}.py`（20 个离线单测），脱离 OpenClaw / 飞书 / `mcp__zread`。实现：三榜 HTMLParser 解析 + 语言榜/Search API 防枯竭 + GraphQL 批量元数据与改名 node_id 去重；全库多目录与空字段兜底去重（修复存量 152 个仓库重复发文根因）；反幻觉/AI 味/五维评分门禁；frontmatter 与 TOC 脚本生成并用构建 HTML id 校准；单篇失败精确回滚的隔离构建；显式文件提交与 `diff-tree` 范围闸保护脏工作区；线上文章页 + 分类页双核验与 `deployment_pending` 续验状态机。删除飞书 `publish-index-template.md`，新增 `state-and-reporting.md`，重写 `SKILL.md` / `README.md` / `trending-iron-laws.md` / `frontmatter-template.md` 并修复 `article-shapes.md` 错误相对路径。 |
| v1.2.0 | 2026-05-17 | GitHub Copilot | **Enhance 优化**。新增 `references/article-shapes.md`，把“仓库证据 → 文章形态”路由沉淀为独立参考；在 `SKILL.md` 中加入文章形态判断、形态一致性检查，以及架构分析 / benchmark 解读场景下对 `../cn-doc-writer/references/blog-deep-dive.md` 的按需加载；补齐 `README.md`、`skill.json`、`CHANGELOG.md`，使仓库版与已安装版的 skill 包结构收敛。 |
| v1.1.0 | 2026-05-17 | GitHub Copilot | 建立 GitHub 仓库取证、选题定位、中文技术写作、Hugo Frontmatter 生成与发布模式的基础工作流。 |
