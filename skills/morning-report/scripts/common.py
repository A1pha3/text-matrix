#!/usr/bin/env python3
"""morning-report 共享基础库（纯 stdlib，零外部 pip 依赖，零 OpenClaw 残留）。

设计原则：
- 仓库根目录与运行缓存目录自动定位，不写死任何本机路径。
- 所有运行态产物只写 `.workbuddy/tmp/morning-report/`（已在 .gitignore 忽略）。
- HTTP 抓取统一走系统 curl（自动适配环境代理与压缩编码），带重试与超时。
- 所有时间统一换算到北京时间（UTC+8）后比较，杜绝时区误判。
"""
from __future__ import annotations

import email.utils
import html
import json
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TZ_CN = timezone(timedelta(hours=8), "CST")
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

TRACKING_PARAMS_PREFIX = ("utm_",)
TRACKING_PARAMS_EXACT = {
    "ref", "spm", "fbclid", "gclid", "mc_cid", "mc_eid", "cmpid",
    "wt_mc_id", "_hsenc", "_hsmi", "mkt_tok", "source", "share_token",
}


def repo_root() -> Path:
    """通过 git 或特征文件定位仓库根目录，绝不硬编码路径。"""
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "hugo.toml").is_file() and (parent / "content" / "posts" / "news").is_dir():
            return parent
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False,
    )
    root = Path(out.stdout.strip())
    if out.returncode == 0 and (root / "content" / "posts" / "news").is_dir():
        return root
    raise RuntimeError("无法定位 text-matrix 仓库根目录（找不到 hugo.toml / content/posts/news）")


def runtime_dir() -> Path:
    d = repo_root() / ".workbuddy" / "tmp" / "morning-report"
    d.mkdir(parents=True, exist_ok=True)
    return d


def now_cn() -> datetime:
    return datetime.now(tz=TZ_CN)


def iso_cn(dt: datetime) -> str:
    return dt.astimezone(TZ_CN).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def fmt_bj_min(ts: float | int | datetime | None) -> str:
    if ts is None:
        return ""
    dt = ts if isinstance(ts, datetime) else datetime.fromtimestamp(float(ts), tz=timezone.utc)
    return dt.astimezone(TZ_CN).strftime("%Y-%m-%d %H:%M")


def parse_datetime(raw: object, assume_tz: timezone | None = None) -> tuple[datetime | None, bool]:
    """解析常见发布时间字符串/时间戳为 aware datetime。

    返回 (dt, assumed_tz)：assumed_tz=True 表示原始字符串没带时区，采用了默认时区推断。
    """
    if raw is None:
        return None, False
    if isinstance(raw, (int, float)):
        v = float(raw)
        if v > 1e12:
            v /= 1000.0
        if 946684800 <= v <= 4102444800:  # 2000-01-01 ~ 2100-01-01
            return datetime.fromtimestamp(v, tz=timezone.utc), False
        return None, False

    s = str(raw).strip()
    if not s:
        return None, False

    # 纯数字 epoch
    if re.fullmatch(r"\d{10}(\.\d+)?|\d{13}", s):
        return parse_datetime(float(s))

    # ISO 8601 / RFC3339（含日期简写）
    iso = s
    if iso.endswith("Z") or iso.endswith("z"):
        iso = iso[:-1] + "+00:00"
    # +0800 -> +08:00
    iso = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", iso)
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            tz = assume_tz or TZ_CN
            return dt.replace(tzinfo=tz), True
        return dt, False
    except ValueError:
        pass

    # RFC 2822 (RSS pubDate: Mon, 28 Dec 2026 07:32:44 +0000)
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt is not None:
            if dt.tzinfo is None:
                return dt.replace(tzinfo=assume_tz or TZ_CN), True
            return dt, False
    except (TypeError, ValueError, OverflowError):
        pass

    # 常见中文日期：2026年12月29日 08:30 / 2026-12-29 08:30:00
    m = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?\s*(\d{1,2})?[:：时]?(\d{2})?", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hh = int(m.group(4) or 0)
        mm = int(m.group(5) or 0)
        try:
            return datetime(y, mo, d, hh, mm, tzinfo=assume_tz or TZ_CN), True
        except ValueError:
            return None, False

    m = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T\s]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?", s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hh = int(m.group(4) or 0)
        mm = int(m.group(5) or 0)
        ss = int(m.group(6) or 0)
        try:
            return datetime(y, mo, d, hh, mm, ss, tzinfo=assume_tz or TZ_CN), True
        except ValueError:
            return None, False

    return None, False


def norm_url(url: str) -> str:
    """URL 归一化：去锚点、去追踪参数、统一小写 host/去 www.、去尾斜杠。

    保留影响内容定位的参数（如 HN item?id=123、YouTube v=xxx）。
    """
    u = (url or "").strip()
    if not u:
        return ""
    p = urlsplit(u)
    scheme = (p.scheme or "https").lower()
    host = (p.netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/{2,}", "/", p.path or "")
    if len(path) > 1:
        path = path.rstrip("/")
    kept = []
    for k, v in parse_qsl(p.query, keep_blank_values=True):
        kl = k.lower()
        if kl in TRACKING_PARAMS_EXACT or any(kl.startswith(pre) for pre in TRACKING_PARAMS_PREFIX):
            continue
        kept.append((k, v))
    kept.sort()
    query = urlencode(kept)
    return urlunsplit((scheme, host, path, query, ""))


def domain_of(url: str) -> str:
    host = (urlsplit(url).netloc or "").lower()
    return host[4:] if host.startswith("www.") else host


def clean_url_fragment(url: str) -> str:
    """去掉 V2EX 等 Atom 链接尾部的 #reply5 锚点，返回干净的帖子页 URL。"""
    return url.split("#", 1)[0].split("?utm_", 1)[0].strip()


def slug_key(url: str) -> str:
    """生成站点内唯一标识 key，避免不同站点的数字 ID 或 /news/ 分类互相碰撞。"""
    p = urlsplit(norm_url(url))
    host = domain_of(url)
    parts = [seg for seg in p.path.split("/") if seg]
    if host == "v2ex.com" and parts and parts[0] == "t":
        return f"v2ex-{parts[1] if len(parts) > 1 else ''}"
    if "wallstreetcn.com" in host and parts and parts[-1].isdigit():
        return f"wscn-{parts[-1]}"
    if not parts:
        return host
    tail = re.sub(r"\.(html?|xml|shtml)$", "", parts[-1], flags=re.I)
    return f"{host.split('.')[0]}-{tail}"[:120]


def strip_html(text: str) -> str:
    if not text:
        return ""
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def curl_get(url: str, timeout: int = 15, retries: int = 2, headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    """用系统 curl 抓取，返回 (http_code, body_bytes)。失败 code 为 0 或 HTTP 状态码。"""
    last_code, last_body = 0, b""
    for attempt in range(retries + 1):
        cmd = [
            "curl", "-sSL", "--compressed", "-m", str(timeout),
            "-A", UA, "-w", "\n__HTTP_CODE__:%{http_code}",
        ]
        for k, v in (headers or {}).items():
            cmd.extend(["-H", f"{k}: {v}"])
        cmd.append(url)
        try:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout + 5)
            raw = p.stdout
            marker = b"\n__HTTP_CODE__:"
            idx = raw.rfind(marker)
            if idx >= 0:
                body = raw[:idx]
                code_s = raw[idx + len(marker):].strip().splitlines()[0].decode("ascii", "ignore")
                code = int(code_s or "0")
            else:
                body, code = raw, 0
            last_code, last_body = code, body
            if 200 <= code < 300 and body:
                return code, body
        except Exception:
            last_code = 0
        if attempt < retries:
            time.sleep(0.5 * (attempt + 1))
    return last_code, last_body


def curl_get_text(url: str, timeout: int = 15, retries: int = 2, headers: dict[str, str] | None = None) -> tuple[int, str]:
    code, raw = curl_get(url, timeout=timeout, retries=retries, headers=headers)
    text = raw.decode("utf-8", "replace")
    if "\ufffd" in text[:2000]:
        # 尝试 GBK（部分国内站点）
        try:
            text = raw.decode("gb18030")
        except UnicodeDecodeError:
            pass
    return code, text


# ---------- frontmatter 极简读写（不依赖 PyYAML，仅处理早报固定扁平字段） ----------

FM_FENCE = "---"
ARRAY_FIELDS = ("categories", "tags")
STRING_FIELDS = ("title", "slug", "description", "series", "date")


def split_frontmatter(text: str) -> tuple[str, str]:
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("文件缺少 YAML frontmatter 起始 ---")
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return "\n".join(lines[1:i]), "\n".join(lines[i + 1:])
    raise ValueError("frontmatter 未闭合（缺少结束 ---）")


def unquote_yaml_scalar(v: str) -> str:
    s = v.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        return s[1:-1].replace("''", "'")
    return s


def quote_yaml(s: str) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def parse_simple_yaml_array(v: str) -> list[str]:
    s = v.strip()
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1]
        # 支持双引号/单引号包裹或裸词
        tokens = re.findall(r'"((?:[^"\\]|\\.)*)"|\'([^\']*)\'|([^,\s][^,]*)', inner)
        out = []
        for a, b, c in tokens:
            val = (a or b or c).strip()
            if val:
                out.append(val)
        return out
    single = unquote_yaml_scalar(s)
    return [single] if single else []


def parse_frontmatter_dict(fm: str) -> dict[str, object]:
    out: dict[str, object] = {}
    for line in fm.splitlines():
        m = re.match(r"^([A-Za-z0-9_]+)\s*:\s*(.*)$", line)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if k in ARRAY_FIELDS or (v.startswith("[") and v.endswith("]")):
            out[k] = parse_simple_yaml_array(v)
        elif k == "draft" or k == "hiddenFromHomePage":
            out[k] = v.lower() == "true"
        else:
            out[k] = unquote_yaml_scalar(v)
    return out


def update_frontmatter_date(text: str, new_date_str: str) -> str:
    """把 frontmatter 中的 date 行替换为带双引号的精确北京时间字符串。"""
    fm, body = split_frontmatter(text)
    lines = fm.split("\n")
    replaced = False
    for i, ln in enumerate(lines):
        if re.match(r"^date\s*:", ln):
            lines[i] = f"date: {quote_yaml(new_date_str)}"
            replaced = True
            break
    if not replaced:
        lines.insert(1, f"date: {quote_yaml(new_date_str)}")
    return "---\n" + "\n".join(lines) + "\n---\n" + body


# ---------- 历史 URL 索引（增量缓存，避免每次全库读取所有 md） ----------

def _history_cache_path() -> Path:
    return runtime_dir() / "history-url-index.json"


def build_history_url_index() -> dict[str, list[str]]:
    """扫描 content/posts/news/*.md 中的外链，建立 归一化URL -> 文件名列表 的倒排索引。

    增量策略：按文件名记录 (mtime_ns, size)，未变化的文件直接复用缓存提取结果，
    只有新增/修改的文件才重新 open/read（既省时间又避免大量文件读取）。
    """
    news_dir = repo_root() / "content" / "posts" / "news"
    cache_file = _history_cache_path()
    cached: dict = {}
    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            cached = {}
    files_cache: dict[str, dict] = cached.get("files", {})
    new_files_cache: dict[str, dict] = {}

    for p in sorted(news_dir.glob("*.md")):
        if p.name.startswith("_"):
            continue
        st = p.stat()
        sig = [st.st_mtime_ns, st.st_size]
        ent = files_cache.get(p.name)
        if ent and ent.get("sig") == sig:
            new_files_cache[p.name] = ent
            continue
        try:
            txt = p.read_text(encoding="utf-8")
        except OSError:
            continue
        urls = sorted({
            norm_url(u)
            for u in re.findall(r"\]\((https?://[^)\s]+)\)", txt)
        })
        new_files_cache[p.name] = {"sig": sig, "urls": urls}

    index: dict[str, list[str]] = {}
    for fname, ent in new_files_cache.items():
        for u in ent["urls"]:
            index.setdefault(u, []).append(fname)

    try:
        cache_file.write_text(
            json.dumps({"files": new_files_cache}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass
    return index


def extract_item_urls(text: str) -> list[str]:
    """只提取条目 `原文: [原文](url)` 的链接（不把正文内嵌链接误算成新闻条数）。"""
    urls = []
    for m in re.finditer(r"^\s*(?:[-*]\s*)?(?:原文|链接)\s*[:：]\s*\[原文\]\((https?://[^)\s]+)\)\s*$", text, re.M):
        urls.append(m.group(1))
    if not urls:
        # 兼容宽松写法：任何 [原文](url)
        urls = re.findall(r"\[原文\]\((https?://[^)\s]+)\)", text)
    return urls
