---
title: "AI 副业早报 2026-12-08：secretprobe 用 Shannon 熵检测代码密钥、iOS 五笔输入法纯 Swift 从零写引擎上架 App Store、实时语音转文字本地推理 CUDA 运行时开源、Antigravity + Cloudflare 部署邮箱提取工具"
date: 2026-12-08T07:31:25+08:00
slug: ai-side-hustle-morning-news-2026-12-08
description: "2026年12月8日 AI 副业早报：secretprobe 利用 Shannon 熵本地检测代码里的密钥和 token——vibe coding 越来越多，经常在代码 review 时发现有密钥被 check in 到仓库中；一位开发者没用 librime，纯 Swift 从零让 AI 写了一套五笔引擎和码表工具链，iOS 86 五笔输入法「易五笔」1.0 已上架 App Store；开源实时语音转文字本地推理 CUDA 运行时，针对 voice agent 场景，whisper 是批处理不是流处理；用 Antigravity + Cloudflare Workers 让 AI 上线了一个纯本地邮箱提取工具。"
draft: false
categories: ["行业快讯"]
series: "ai-side-hustle"
tags: ["AI副业", "独立开发", "开源", "语音识别", "安全"]
hiddenFromHomePage: true
---

🦞 每日自动更新

> **精简版说明**：本期可核验高价值源仅 4 条（cron 档已禁用，本期为纯手写版本）。

---

## 🔐 secretprobe：利用 Shannon 熵本地检测代码里的密钥和 token

来源: V2EX
原文: [原文](https://www.v2ex.com/t/1262922)
摘要: **vibe coding 越来越多，经常在代码 review 时发现有密钥、token 等被 check in 到仓库中**——**想创建一个快速、依赖少、速度快的扫描 CLI 工具，找到疑似被 check in 的密码**。**想到了 Shannon 熵**。**这个工具解决的问题极其真实**：**AI 生成代码越来越多，而 LLM 天然倾向于生成格式正确但内容随机的字符串——这正是 API 密钥的典型特征**。**用 Shannon 熵做检测的思路很聪明**：**真密钥的熵值与普通字符串有统计学差异**，**不需要维护规则库就能识别**。**"本地检测"意味着密钥不会因为扫描本身而泄露给第三方**。

## ⌨️ 从零写了个 iOS 86 五笔输入法「易五笔」：纯 Swift 从零让 AI 写引擎和码表工具链

来源: V2EX
原文: [原文](https://www.v2ex.com/t/1262919)
摘要: **市面基于 librime 的输入法已经挺多了，但作者自己用下来一直觉得导词库、改 yaml、点部署太折腾**——**就想要一个装上直接能打的 86 五笔**。**后来索性没用 librime，纯 Swift 从零让 AI 写了一套五笔引擎和码表工具链**，**1.0 已过审上架 App Store**。**"从零让 AI 写引擎"这个表述值得单独看**：**它不是"用 AI 辅助写代码"，而是"让 AI 从数据结构到算法到 UI 全链路生成"**——**输入法引擎涉及键盘布局、候选词排序、词频管理、用户词典等多模块**，**AI 能把这些全部一次性生成并过审，说明 iOS 输入法的工程门槛已经被 AI 有效地降到了个人可独立完成的水位**。

## 🎙 开源实时语音转文字本地推理：CUDA 写的 nemotron 流式 ASR 运行时

来源: V2EX
原文: [原文](https://www.v2ex.com/t/1262918)
摘要: **最近在做 voice agent，第一个需求就是实时把语音转成文字**——**whisper 各种相关的运行时特别多，但 whisper 是批处理不是流处理**。**作者用 CUDA 写了一个 nemotron-3.5-asr-streaming-0.6b 的运行时**。**这条抓住了 voice agent 领域一个被广泛忽略的技术鸿沟**：**whisper 的设计范式是"收到完整音频→离线转写"，而 voice agent 需要的是"边说边转"**——**这两者在架构上完全不同，不能用同一个运行时解决**。**0.6B 参数 + CUDA 流式推理 = 在消费级 GPU 上实现低延迟语音识别**——**这意味着 voice agent 的语音入口层可以在本地跑通，不需要依赖云端 API**。**开源 + 本地推理 = 数据隐私和延迟都能控制**。

## 🌐 用 Antigravity + Cloudflare 让 AI 上线了一个纯本地邮箱提取工具

来源: V2EX
原文: [原文](https://www.v2ex.com/t/1262917)
摘要: **上周顺手用 Antigravity 搭了个极简小工具站，直接通过 Cloudflare Workers 部署上线**。**功能很单纯：把杂乱的纯文本或文本文件粘/拖进去，100% 浏览器本地提取邮箱地址**。**"100% 浏览器本地"这个限定是核心卖点**：**邮箱提取工具最大的用户顾虑就是"我的邮件列表会不会被上传"**——**浏览器本地运行则完全消除了这个顾虑**。**Antigravity + Cloudflare Workers 这个组合也是一条值得注意的独立开发路径**：**Antigravity 生成前端代码，Workers 免费部署**——**从想法到上线可能只需要半天**。
