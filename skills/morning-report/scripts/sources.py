#!/usr/bin/env python3
"""morning-report 候选源目录（2026-12-29 逐源实测可达后才收录）。

每个源标注 kind：
- rss     : RSS 2.0 <item>
- atom    : Atom <entry>（V2EX / Product Hunt）
- sitemap : XML sitemap（含 lastmod，部分含 Google News news:title / publication_date）
- wscn    : 华尔街见闻文章 JSON API（只产出 wallstreetcn.com/articles/<id> 文章页 URL）
- hn      : Hacker News 官方 Firebase API（产出外部原文 URL，self-post 用 HN item 页）

所有源只用于「发现候选 URL」，绝不直接当正文事实来源；事实与发布时间一律以
verify_pages.py 打开原文页核验的结果为准。
"""

AI_KEYWORDS = (
    r"(AI\b|AIGC|LLM|GPT|Claude|Gemini|OpenAI|Anthropic|DeepSeek|Qwen|通义|千问|豆包|Kimi|"
    r"大模型|语言模型|多模态|智能体|Agent\b|Agents|具身智能|机器人|算力|推理芯片|AI芯片|GPU|"
    r"机器学习|深度学习|神经网络|生成式|文生图|文生视频|语音模型|Sora|Veo|Copilot|Cursor|"
    r"Coze|RAG\b|MCP\b|微调|推理模型|世界模型|开源模型|Hugging ?Face|Mistral|Llama|xAI|Grok|"
    r"Perplexity|Midjourney|可灵|即梦|智谱|MiniMax|月之暗面|百川|零一万物|阶跃星辰|商汤|"
    r"地平线|寒武纪|算力中心|数据中心.*电力|Transformer|强化学习|蒸馏|上下文)"
)

AI_NEGATIVE_NOISE = (
    r"(手机壳|钢化膜|充电器|充电宝|鼠标垫|耳机促销|限时秒杀|优惠券|国补.*(手机|电视|空调)|"
    r" Porsche |保时捷.*(纯电|燃油)|汽车召回|轮胎)"
)

HUSTLE_HIGH_SIGNAL = (
    r"(AI|大模型|LLM|Agent|智能体|AIGC|副业|兼职|外包|远程|remote|Freelance|接单|变现|收入|"
    r"MRR|ARR|订阅|独立开发|独立开发|出海|Indie|SaaS|工具站|小工具|插件|MCP|工作流|自动化|"
    r"ComfyUI|RAG|Prompt|提示词|数字人|短视频.*批量|小程序.*上线|做了.*(工具|网站|产品|App))"
)

HUSTLE_JOB_BONUS = r"(AI|LLM|大模型|AIGC|智能体|Agent|算法|机器学习|深度学习|远程|remote|外包|兼职|实习)"

FINANCE_KEYWORDS = (
    r"(美联储|FOMC|降息|加息|利率|点阵图|CPI|PCE|非农|GDP|PMI|通胀|通缩|关税|财政|国债|美债|"
    r"收益率|美元指数|美元|人民币|日元|欧元|汇率|央行|人民银行|LPR|降准|逆回购|黄金|白银|原油|"
    r"布伦特|WTI|OPEC|铜|大宗商品|美股|标普|纳斯达克|道琼斯|道指|纳指|A股|上证|深证|创业板|"
    r"港股|恒生|日经|亚太|欧股|财报|营收|净利润|EPS|IPO|并购|回购|分红|市值|高盛|摩根|"
    r"ETF|资金流|对冲基金|地缘|俄乌|中东|伊朗|红海|制裁|关税|出口管制|稀土|芯片法案|"
    r"Powell|Fed\b|FOMC|rate cut|rate hike|treasury|yield|inflation|tariff|stocks|Wall Street|"
    r"S&P|Nasdaq|Dow\b|oil|gold|crude|OPEC|bonds|dollar|yen|euro|GDP|CPI|payrolls|recession|earnings)"
)

# Web3 噪音过滤：纯空投喊单/赞助软文尽量降权（不做硬杀，由评分排序靠后）
WEB3_LOW_QUALITY_HINT = r"(sponsored|press release|空投教程|撸毛|暴富|百倍|合约带单)"


def _rss(key: str, name: str, url: str, lang: str, kind: str = "rss", **kw) -> dict:
    d = {
        "key": key, "name": name, "url": url, "lang": lang, "kind": kind,
        "assume_utc_for_naive": lang == "en",
    }
    d.update(kw)
    return d


import re

# 大小写敏感的缩写词（带字母数字边界）：避免 `AI` 误中 `Trained`/`domain`/`said` 里的 `ai`
_ASCII_ABBR_CASE = r"(?<![A-Za-z0-9])(AI|AIGC|LLM|LLMs|GPT|MCP|RAG|GPU|GPUs|NLP|API)(?![A-Za-z])"
_AI_BRAND_CI = (
    r"(?<![A-Za-z])(OpenAI|Anthropic|Claude|Gemini|DeepMind|DeepSeek|Qwen|Kimi|Mistral|Llama|Grok|"
    r"xAI|Sora|Veo|Copilot|Cursor|Perplexity|Midjourney|ComfyUI|Stable ?Diffusion|Agentic|Agents?|"
    r"Transformers|HuggingFace|SkildAI|Unitree|Figure AI)(?![A-Za-z])"
)
_AI_ZH = (
    r"(大模型|语言模型|多模态|智能体|具身智能|人形机器人|推理芯片|AI芯片|AI算力|机器学习|深度学习|"
    r"神经网络|生成式|文生图|文生视频|语音模型|开源模型|推理模型|世界模型|模型微调|模型蒸馏|"
    r"智谱|月之暗面|百川智能|零一万物|阶跃星辰|商汤|寒武纪|摩尔线程|地平线机器人|可灵|即梦|豆包|通义千问)"
)

HUSTLE_ASCII = r"(?<![A-Za-z0-9])(AI|LLM|Agent|Agents|MCP|RAG|SaaS|MRR|ARR|BYOK)(?![A-Za-z])"
HUSTLE_WORDS_CI = r"(?<![A-Za-z])(副业|兼职|外包|远程|remote|freelance|indie|maker|launch|startup)(?![A-Za-z])"

_FINANCE_EN = (
    r"(?<![A-Za-z])(Fed|FOMC|Powell|rate cut|rate hike|interest rates?|treasury|yields?|inflation|"
    r"tariffs?|stocks?|Wall Street|S&P 500|Nasdaq|Dow Jones|oil prices?|crude oil|gold prices?|OPEC|"
    r"bonds?|dollar|yen|euro|GDP|CPI|PCE|payrolls|recession|earnings|ETF|billion|trillion)(?![A-Za-z])"
)


def has_ai(text: str) -> bool:
    return bool(
        re.search(_ASCII_ABBR_CASE, text)
        or re.search(_AI_BRAND_CI, text, re.I)
        or re.search(_AI_ZH, text)
    )


def has_finance(text: str) -> bool:
    return bool(re.search(FINANCE_KEYWORDS, text) or re.search(_FINANCE_EN, text))


def has_hustle(text: str) -> bool:
    return bool(
        re.search(HUSTLE_ASCII, text)
        or re.search(HUSTLE_WORDS_CI, text, re.I)
        or re.search(HUSTLE_HIGH_SIGNAL, text)
    )


# 覆盖旧的纯大字符串，供打分参考（新代码过滤一律调用 has_ai / has_finance / has_hustle）
SOURCES: dict[str, list[dict]] = {
    # ---------- AI 新闻早报 · 第一部分：AI 产业与技术要闻 ----------
    "ai_main": [
        _rss("qbitai", "量子位", "https://www.qbitai.com/feed", "zh"),
        _rss("techcrunch-ai", "TechCrunch", "https://techcrunch.com/category/artificial-intelligence/feed/", "en"),
        _rss("deepmind", "Google DeepMind", "https://deepmind.google/blog/rss.xml", "en"),
        _rss("openai", "OpenAI", "https://openai.com/news/rss.xml", "en"),
        _rss("ithome-ai", "IT之家", "https://www.ithome.com/rss/", "zh", filter_ai=True),
        _rss("anthropic", "Anthropic", "https://www.anthropic.com/sitemap.xml", "en", kind="sitemap",
             include_path=r"/(news|research|engineering)/", exclude_path=r"(sitemap|tag|category)"),
        _rss("hf-blog", "Hugging Face", "https://huggingface.co/sitemap-blog.xml", "en", kind="sitemap",
             include_path=r"huggingface\.co/blog/"),
        _rss("wscn-ai", "华尔街见闻", "https://api-one-wscn.awtmt.com/apiv1/content/articles?limit=30",
             "zh", kind="wscn", filter_ai=True, pages=2),
        _rss("hn-ai", "Hacker News", "https://hacker-news.firebaseio.com/v0/topstories.json",
             "en", kind="hn", filter_ai=True, fetch_limit=45),
    ],

    # ---------- AI 新闻早报 · 第二部分：AI 副业与独立开发 ----------
    "ai_hustle": [
        _rss("v2ex-jobs", "V2EX 酷工作", "https://www.v2ex.com/feed/jobs.xml", "zh", kind="atom",
             is_v2ex=True, pool_limit=30),
        _rss("v2ex-create", "V2EX 分享创造", "https://www.v2ex.com/feed/create.xml", "zh", kind="atom",
             is_v2ex=True, pool_limit=40),
        _rss("v2ex-ideas", "V2EX 创意", "https://www.v2ex.com/feed/ideas.xml", "zh", kind="atom",
             is_v2ex=True, pool_limit=15),
        _rss("hn-show", "Show HN", "https://hacker-news.firebaseio.com/v0/showstories.json",
             "en", kind="hn", filter_ai=False, hustle_score=True, fetch_limit=60),
        _rss("producthunt", "Product Hunt", "https://www.producthunt.com/feed", "en", kind="atom",
             hustle_score=True, pool_limit=20),
    ],

    # ---------- 财经新闻早报 · 第一部分：全球宏观与财经要闻 ----------
    "finance_macro": [
        _rss("wscn-macro", "华尔街见闻", "https://api-one-wscn.awtmt.com/apiv1/content/articles?limit=30",
             "zh", kind="wscn", filter_finance=True, pages=4),
        _rss("cnbc-top", "CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", "en"),
        _rss("cnbc-economy", "CNBC Economy", "https://www.cnbc.com/id/20910258/device/rss/rss.html",
             "en", filter_finance=True),
        _rss("cnbc-finance", "CNBC Finance", "https://www.cnbc.com/id/10000664/device/rss/rss.html",
             "en", filter_finance=True),
        _rss("marketwatch", "MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "en"),
    ],

    # ---------- 财经新闻早报 · 第二部分：Web3 与加密货币 ----------
    "web3": [
        _rss("theblock", "The Block", "https://www.theblock.co/rss.xml", "en"),
        _rss("decrypt", "Decrypt", "https://decrypt.co/feed", "en"),
        _rss("thedefiant", "The Defiant", "https://thedefiant.io/feed", "en"),
        _rss("panews", "PANews", "https://www.panewslab.com/sitemap.xml", "zh", kind="sitemap",
             include_path=r"panewslab\.com/(zh/)?articles/", prefer_zh_alt=True),
        _rss("blocktempo", "区块客", "https://www.blocktempo.com/feed", "zh"),
        _rss("cointelegraph", "Cointelegraph", "https://cointelegraph.com/rss", "en",
             note="持续更新型文章高发源，必须严格核 datePublished 与跨天事件去重"),
        _rss("blockworks", "Blockworks", "https://blockworks.co/feed", "en"),
    ],
}

PART_TITLES = {
    "ai_main": "AI 新闻早报 · 第一部分（AI 产业与技术要闻）",
    "ai_hustle": "AI 新闻早报 · 第二部分（AI 副业与独立开发）",
    "finance_macro": "财经新闻早报 · 第一部分（全球宏观与财经要闻）",
    "web3": "财经新闻早报 · 第二部分（Web3 与加密货币）",
}

REPORT_PARTS = {
    "ai": ("ai_main", "ai_hustle"),
    "finance": ("finance_macro", "web3"),
}
