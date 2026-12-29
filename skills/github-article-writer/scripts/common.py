#!/usr/bin/env python3
"""github-article-writer 共享基础库（纯 Python 标准库，零 pip 依赖，零 OpenClaw 残留）。

设计原则：
- 仓库根目录通过特征文件或 git 自动定位，绝不写死 `/Users/damon` / `~/.openclaw` 等机器路径。
- 运行态产物全部写入仓库内 `state/github-article-writer/`（`.gitignore` 已忽略 `state/`），
  临时文件也建在该目录下，避开沙箱对系统 `/tmp` 的写入限制。
- 网络请求统一走系统 curl（继承环境代理设置、支持压缩编码与重定向），带超时与指数退避重试。
- GitHub 数据优先走已认证的 `gh` CLI（REST / GraphQL），token 只从系统 keyring 读取，绝不打印。
- 所有时间统一换算为北京时间（UTC+8），`publish_date` 默认取当前时间 -5 分钟，杜绝未来时间排除。
"""
from __future__ import annotations

import ast
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

TZ_CN = timezone(timedelta(hours=8), "CST")
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

CATEGORY = "技术笔记"
TECH_DIR_REL = "content/posts/tech"
CATEGORY_CANONICAL_URL = "https://txtmix.com/categories/tech/"
CATEGORY_LEGACY_URL = "https://txtmix.com/categories/%E6%8A%80%E6%9C%AC%E7%AC%94%E8%AE%B0/"
BASE_URL = "https://txtmix.com"

LOCAL_PATH_FORBIDDEN = (
    "/Volumes/mini_matrix",
    "/Volumes/damon",
    "/Users/damon",
    "/Users/matrix",
    "/.openclaw",
)

RESERVED_OWNERS = {
    "sponsors", "orgs", "users", "settings", "search", "topics", "trending",
    "explore", "notifications", "login", "signup", "features", "marketplace",
    "about", "pricing", "security", "collections", "events", "issues", "pulls",
    "stars", "watching", "new", "organizations", "apps", "codespaces", "discussions",
}

PLACEHOLDER_REPOS = {
    "owner/repo", "user/repo", "username/repo", "account/repo", "org/repo",
    "your-name/your-repo", "namespace/repo", "example/repo", "foo/bar",
}

REPO_NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_-]{0,38})/[A-Za-z0-9._-]{1,100}$")


class PipelineError(RuntimeError):
    """可预期的管线错误（带阶段名，便于结构化报告）。"""

    def __init__(self, message: str, stage: str = "unknown"):
        super().__init__(message)
        self.stage = stage


# ---------------------------------------------------------------------------
# 路径、时间与 JSON I/O
# ---------------------------------------------------------------------------

def repo_root() -> Path:
    """定位 text-matrix 仓库根目录（优先环境变量 TEXT_MATRIX_ROOT，其次特征文件与 git）。"""
    env_root = os.environ.get("TEXT_MATRIX_ROOT")
    if env_root:
        p = Path(env_root).resolve()
        if (p / "hugo.toml").is_file():
            return p
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "hugo.toml").is_file() and (parent / "content" / "posts" / "tech").is_dir():
            return parent
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False,
    )
    if out.returncode == 0:
        p = Path(out.stdout.strip()).resolve()
        if (p / "hugo.toml").is_file():
            return p
    raise PipelineError("无法定位 text-matrix 仓库根目录（找不到 hugo.toml / content/posts/tech）", "init")


def state_dir() -> Path:
    """运行态目录：默认 <repo>/state/github-article-writer（已被 .gitignore 忽略）。"""
    override = os.environ.get("GH_WRITER_STATE_DIR")
    d = Path(override).resolve() if override else repo_root() / "state" / "github-article-writer"
    for sub in ("runs", "evidence", "drafts", "locks", "logs", "tmp"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    return d


def now_cn() -> datetime:
    return datetime.now(tz=TZ_CN)


def iso_cn(dt: datetime | None = None) -> str:
    return (dt or now_cn()).astimezone(TZ_CN).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def publish_date_str(ref: datetime | None = None) -> str:
    """Hugo 发布时间：当前北京时间 -5 分钟，加双引号输出，避开时钟漂移与构建排队误判未来页。"""
    base = ref or now_cn()
    return (base.astimezone(TZ_CN) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def parse_iso_dt(raw: Any) -> datetime | None:
    if not raw:
        return None
    s = str(raw).strip().strip('"').strip("'")
    if not s:
        return None
    s = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s)
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=TZ_CN)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def read_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def write_json(path: Path, data: Any) -> None:
    write_text_atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def write_text_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def yq(value: Any) -> str:
    """YAML 双引号标量（JSON 字符串转义规则与 YAML 双引号兼容，天然避免裸冒号/内嵌引号炸 YAML）。"""
    return json.dumps(str(value), ensure_ascii=False)


def run(
    cmd: list[str], cwd: Path | None = None, timeout: int = 120,
    check: bool = False, env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess:
    try:
        p = subprocess.run(
            cmd,
            cwd=str(cwd or repo_root()),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
            env=env,
        )
        out_b, err_b, rc = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired as e:
        # 关键安全约束：超时必须收敛为普通非零退出码（124），绝不抛裸 TimeoutExpired 绕过调用方的 except PipelineError 回滚逻辑
        out_b = e.output or b""
        err_b = (e.stderr or b"") + f"\n[run] 命令超时（>{timeout}s），已终止: {' '.join(cmd[:4])}".encode("utf-8")
        rc = 124
    out = out_b.decode("utf-8", "replace") if isinstance(out_b, bytes) else str(out_b or "")
    err = err_b.decode("utf-8", "replace") if isinstance(err_b, bytes) else str(err_b or "")
    cp = subprocess.CompletedProcess(cmd, rc, out, err)
    if check and cp.returncode != 0:
        raise PipelineError(
            f"命令失败 (exit={cp.returncode}): {' '.join(cmd[:6])}\n"
            f"STDOUT:\n{cp.stdout[-1500:]}\nSTDERR:\n{cp.stderr[-1500:]}",
            "subprocess",
        )
    return cp


def git(root: Path, *args: str, check: bool = False, timeout: int = 120) -> subprocess.CompletedProcess:
    return run(["git", *args], cwd=root, check=check, timeout=timeout)


# ---------------------------------------------------------------------------
# 网络与 GitHub CLI
# ---------------------------------------------------------------------------

class HttpFetchError(PipelineError):
    pass


def curl_fetch(
    url: str, *, timeout: int = 30, retries: int = 3,
    headers: dict[str, str] | None = None, ua: str | None = None,
    follow: bool = True, fail_status: Iterable[int] = (),
) -> tuple[int, bytes, dict[str, str]]:
    """通过 curl 抓取 URL，返回 (最终 HTTP 状态码, body bytes, 最后一次响应头 dict)。

    对网络错误与 408/429/5xx 做指数退避重试；其它 4xx 直接返回状态码交由调用方判断。
    """
    hard_fail = {int(x) for x in fail_status}
    last_err = ""
    for attempt in range(max(1, retries)):
        with tempfile.TemporaryDirectory(dir=str(state_dir() / "tmp")) as td:
            body_path = Path(td) / "body.bin"
            hdr_path = Path(td) / "hdr.txt"
            cmd = [
                "curl", "-sS", "--compressed", "--max-time", str(timeout),
                "--connect-timeout", "12",
                "-A", ua or UA,
                "-D", str(hdr_path), "-o", str(body_path),
                "-w", "%{http_code}",
            ]
            if follow:
                cmd.append("-L")
            for k, v in (headers or {}).items():
                cmd.extend(["-H", f"{k}: {v}"])
            cmd.append(url)
            try:
                p = subprocess.run(
                    cmd, cwd=str(repo_root()), stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, timeout=timeout + 10, check=False,
                )
            except subprocess.TimeoutExpired:
                last_err = f"curl 超时 ({timeout}s)"
                p = None
            if p is not None:
                code_str = p.stdout.decode("ascii", "ignore").strip()[-3:]
                code = int(code_str) if code_str.isdigit() else 0
                body = body_path.read_bytes() if body_path.is_file() else b""
                hdrs: dict[str, str] = {}
                if hdr_path.is_file():
                    # 取最后一跳 header 块（-L 时可能有多个 HTTP/x 块）
                    raw_h = hdr_path.read_text(encoding="latin-1", errors="ignore")
                    blocks = re.split(r"\r?\n\r?\n", raw_h.strip())
                    last_block = ""
                    for b in reversed(blocks):
                        if b.strip().lower().startswith("http/"):
                            last_block = b
                            break
                    for ln in last_block.splitlines()[1:]:
                        if ":" in ln:
                            k, v = ln.split(":", 1)
                            hdrs[k.strip().lower()] = v.strip()
                if code == 0 or code in (408, 429) or code >= 500:
                    last_err = f"HTTP {code} stderr={p.stderr.decode('utf-8', 'replace')[-200:]}"
                else:
                    if code in hard_fail:
                        raise HttpFetchError(f"URL 返回不可重试状态 HTTP {code}: {url}", "http")
                    return code, body, hdrs
        if attempt + 1 < max(1, retries):
            time.sleep(min(2 ** attempt, 8) + random.uniform(0.1, 0.5))
    raise HttpFetchError(f"抓取失败（重试 {retries} 次后放弃）: {url} -> {last_err}", "http")


def gh_available() -> bool:
    return shutil.which("gh") is not None


def gh_rest(
    endpoint: str, *, method: str = "GET", raw_accept: bool = False,
    retries: int = 3, timeout: int = 40, fields: dict[str, str] | None = None,
) -> tuple[int, bytes]:
    """调用 `gh api`，返回 (exit_code, stdout_bytes)。对 5xx 与超时重试，鉴权失败快速报错。"""
    if not gh_available():
        raise PipelineError("未找到 gh CLI（GitHub 取证依赖 gh；请先安装并完成 gh auth login）", "github_api")
    last_err = ""
    for attempt in range(max(1, retries)):
        cmd = ["gh", "api", endpoint, "-X", method]
        if raw_accept:
            cmd += ["-H", "Accept: application/vnd.github.raw"]
        for k, v in (fields or {}).items():
            cmd += ["-f", f"{k}={v}"]
        try:
            p = subprocess.run(
                cmd, cwd=str(repo_root()), stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired:
            last_err = f"gh api 超时 ({timeout}s)"
        else:
            if p.returncode == 0:
                return 0, p.stdout
            last_err = p.stderr.decode("utf-8", "replace")[-400:]
            # 404/401 不重试，直接返回让调用方判断
            if "HTTP 404" in last_err or "Not Found" in last_err or "HTTP 401" in last_err or "Bad credentials" in last_err:
                return p.returncode, p.stdout
            if "rate limit" in last_err.lower() and "secondary" not in last_err.lower():
                # 主限流耗尽不重试（重试无意义），抛出明确错误
                raise PipelineError(f"GitHub API 主配额耗尽: {last_err}", "github_rate_limit")
        if attempt + 1 < max(1, retries):
            time.sleep(min(2 ** attempt, 6) + random.uniform(0.1, 0.5))
    return 1, last_err.encode("utf-8", "replace")


def gh_rest_json(endpoint: str, retries: int = 3, timeout: int = 40) -> Any | None:
    code, out = gh_rest(endpoint, retries=retries, timeout=timeout)
    if code != 0:
        return None
    try:
        return json.loads(out.decode("utf-8", "replace"))
    except json.JSONDecodeError:
        return None


def gh_graphql_batch(queries: list[tuple[str, str]], retries: int = 3) -> dict[str, dict | None]:
    """批量执行 GraphQL 仓库查询。

    queries: [(alias, "owner/repo"), ...]，内部自动把 alias 限定为安全标识符 r0/r1...。
    返回 {原始传入的 "owner/repo": node_dict_or_None}；对单个仓库不存在（NOT_FOUND）容错为 None，
    不因个别失效仓库拖垮整批查询。
    """
    if not queries:
        return {}
    out: dict[str, dict | None] = {}
    for chunk_start in range(0, len(queries), 30):
        chunk = queries[chunk_start:chunk_start + 30]
        fields_block = (
            "id nameWithOwner url description homepageUrl stargazerCount forkCount "
            "isArchived isFork pushedAt createdAt hasIssuesEnabled "
            "primaryLanguage { name } licenseInfo { spdxId name } "
            "defaultBranchRef { name target { ... on Commit { committedDate } } } "
            "latestRelease { tagName publishedAt } "
            "repositoryTopics(first: 10) { nodes { topic { name } } } "
            "parent { id nameWithOwner } "
            "issues(states: OPEN) { totalCount } "
            "pullRequests(states: OPEN) { totalCount }"
        )
        parts = []
        for i, (_, full) in enumerate(chunk):
            if "/" not in full:
                out[full] = None
                continue
            owner, repo_name = full.split("/", 1)
            parts.append(
                f"q{i}: repository(owner: {json.dumps(owner)}, name: {json.dumps(repo_name)}) {{ {fields_block} }}"
            )
        query = "query {\n" + "\n".join(parts) + "\n}"
        last_err = ""
        success = False
        for attempt in range(max(1, retries)):
            cp = run(
                ["gh", "api", "graphql", "-f", f"query={query}"],
                timeout=60, check=False,
            )
            if cp.returncode != 0:
                last_err = cp.stderr[-400:]
                if "rate limit" in last_err.lower() and "secondary" not in last_err.lower():
                    raise PipelineError(f"GitHub GraphQL 配额耗尽: {last_err}", "github_rate_limit")
                time.sleep(min(2 ** attempt, 6) + random.uniform(0.1, 0.5))
                continue
            try:
                payload = json.loads(cp.stdout)
            except json.JSONDecodeError:
                last_err = f"GraphQL 返回非 JSON: {cp.stdout[:200]}"
                time.sleep(1)
                continue
            data = payload.get("data") or {}
            errs = payload.get("errors") or []
            # 只有当 data 整体为 null 且全部失败时才视为批次失败
            if not data or all(v is None for v in data.values()):
                non_nf = [e for e in errs if e.get("type") != "NOT_FOUND"]
                last_err = f"GraphQL 数据为空: {json.dumps(non_nf or errs, ensure_ascii=False)[:300]}"
                time.sleep(min(2 ** attempt, 6))
                continue
            for i, (_, full) in enumerate(chunk):
                if "/" not in full:
                    continue
                val = data.get(f"q{i}")
                if val is not None:
                    val = dict(val)
                    val["trending_lookup_full"] = full
                out[full] = val
            success = True
            break
        if not success:
            # 整批失败时尝试逐条降级，尽量救回可用候选
            for _, full in chunk:
                if full in out:
                    continue
                q_single = (
                    f"query {{ repository(owner: {json.dumps(full.split('/')[0])}, "
                    f"name: {json.dumps(full.split('/', 1)[1])}) {{ {fields_block} }} }}"
                )
                cp = run(["gh", "api", "graphql", "-f", f"query={q_single}"], timeout=40, check=False)
                if cp.returncode == 0:
                    try:
                        node = (json.loads(cp.stdout).get("data") or {}).get("repository")
                        if node is not None:
                            node["trending_lookup_full"] = full
                        out[full] = node
                        continue
                    except json.JSONDecodeError:
                        pass
                out[full] = None
            last_err_log(f"GraphQL 批次降级为逐条查询: {chunk_start}..{chunk_start+len(chunk)} last_err={last_err}")
    return out


def last_err_log(msg: str) -> None:
    try:
        p = state_dir() / "logs" / "runtime.log"
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"{iso_cn()} {msg}\n")
    except OSError:
        pass


def log_event(kind: str, **fields: Any) -> None:
    """追加结构化运行事件到 logs/events.jsonl（供状态追踪与复盘）。"""
    rec = {"ts": iso_cn(), "kind": kind, **fields}
    try:
        p = state_dir() / "logs" / "events.jsonl"
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Frontmatter / Markdown 基础解析（纯 stdlib，用于去重索引与快速预检）
# ---------------------------------------------------------------------------

def split_frontmatter(text: str) -> tuple[str, str, str] | None:
    s = text.lstrip("\ufeff")
    lines = s.split("\n")
    if not lines or lines[0].rstrip() not in ("---", "+++"):
        return None
    fence = lines[0].rstrip()
    for i in range(1, min(len(lines), 400)):
        if lines[i].rstrip() == fence:
            return fence, "\n".join(lines[1:i]), "\n".join(lines[i + 1:])
    return None


def _unquote_scalar(raw: str) -> str:
    v = raw.strip()
    if not v:
        return ""
    if v[0] == '"' and v[-1:] == '"':
        try:
            return str(json.loads(v))
        except (json.JSONDecodeError, ValueError):
            return v[1:-1]
    if v[0] == "'" and v[-1:] == "'":
        inner = v[1:-1].replace("''", "'")
        return inner
    # 去掉行尾注释（注意 URL 中的 # 仅在前面有空白时才算注释）
    m = re.search(r"\s+#", v)
    if m:
        v = v[:m.start()].rstrip()
    return v


def parse_inline_list(raw: str) -> list[str]:
    v = raw.strip()
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        if not inner:
            return []
        # 优先 JSON / Python literal 解析，失败则正则抓引号或逗号切分
        try:
            arr = json.loads(v)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
        except (json.JSONDecodeError, ValueError):
            pass
        try:
            arr = ast.literal_eval(v)
            if isinstance(arr, (list, tuple)):
                return [str(x).strip() for x in arr if str(x).strip()]
        except (ValueError, SyntaxError):
            pass
        items = [m.strip() for m in inner.split(",") if m.strip()]
        return [_unquote_scalar(x) for x in items]
    return [_unquote_scalar(v)] if _unquote_scalar(v) else []


def parse_fm_simple(fm_text: str) -> dict[str, Any]:
    """解析常见单行 frontmatter 键值（标量与单行数组），用于高速离线去重索引。"""
    out: dict[str, Any] = {}
    for line in fm_text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z_][\w-]*)\s*[:=]\s*(.*)$", line)
        if not m:
            continue
        key, raw = m.group(1), m.group(2).strip()
        if raw.startswith("["):
            out[key] = parse_inline_list(raw)
        else:
            out[key] = _unquote_scalar(raw)
    return out


def extract_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    sp = split_frontmatter(text)
    if not sp:
        return {}, text
    _, fm, body = sp
    return parse_fm_simple(fm), body


def normalize_repo(value: Any) -> str:
    """把各种写法（URL / owner/repo / .git 后缀 / 空格）归一化为小写 owner/repo；非法返回空串。"""
    if not value:
        return ""
    s = str(value).strip().strip("/")
    s = re.sub(r"^https?://github\.com/", "", s, flags=re.I)
    s = re.sub(r"\.git$", "", s, flags=re.I)
    parts = [p for p in s.split("/") if p]
    if len(parts) < 2:
        return ""
    owner, name = parts[0], parts[1]
    full = f"{owner}/{name}"
    if not REPO_NAME_RE.match(full):
        return ""
    if owner.lower() in RESERVED_OWNERS:
        return ""
    if full.lower() in PLACEHOLDER_REPOS:
        return ""
    return f"{owner.lower()}/{name.lower()}"


def body_repo_links(body: str) -> set[str]:
    """正文里出现的合法 github.com/<owner>/<repo> 归一化小写集合（仅用于兜底与异常提示）。"""
    found: set[str] = set()
    for m in re.finditer(r"github\.com/([A-Za-z0-9][A-Za-z0-9_-]*)/([A-Za-z0-9._-]+)", body or ""):
        cand = normalize_repo(f"{m.group(1)}/{m.group(2)}")
        if cand:
            found.add(cand)
    return found


def hugo_slug(text: str) -> str:
    """与 Hugo 默认 slug 规则对齐（已用真实构建 HTML 校准）：空白转连字符，删除其余标点/符号。"""
    s = str(text).lower().strip()
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"[^a-z0-9一-鿿\-_]", "", s)
    return s


def find_hugo_bin() -> str:
    if os.environ.get("HUGO_BIN") and Path(os.environ["HUGO_BIN"]).is_file():
        return os.environ["HUGO_BIN"]
    which = shutil.which("hugo")
    if which:
        return which
    for cand in (
        "/opt/homebrew/bin/hugo",
        "/usr/local/bin/hugo",
        str(Path.home() / "bin" / "hugo"),
        # 本机挂载的 hugo 二进制兜底（与 build_hugo.sh 注释说明一致，仅作最后 fallback）
        "/Volumes/mini_matrix/github/a1pha3/web/hugo/hugo",
    ):
        if Path(cand).is_file() and os.access(cand, os.X_OK):
            return cand
    raise PipelineError("找不到 hugo 可执行文件（可设置 HUGO_BIN 环境变量）", "hugo")


def python_with_yaml_cmd(script_args: list[str]) -> list[str]:
    """返回能运行依赖 PyYAML 的仓库脚本的命令前缀（优先 uv 离线环境，回退自带 yaml 的 python）。"""
    uv = shutil.which("uv")
    if uv:
        return [uv, "run", "--offline", "--with", "pyyaml", "python", *script_args]
    for cand in (
        str(Path.home() / ".workbuddy/binaries/python/envs/default/bin/python"),
        "/usr/bin/python3",
        sys_executable(),
    ):
        p = Path(cand)
        if p.is_file():
            check = subprocess.run(
                [str(p), "-c", "import yaml"], stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, check=False,
            )
            if check.returncode == 0:
                return [str(p), *script_args]
    return [sys_executable(), *script_args]


def sys_executable() -> str:
    import sys
    return sys.executable


def prune_old_files(directory: Path, keep_days: int = 14) -> int:
    """清理过期的临时证据/草稿目录，避免长期运行撑爆磁盘。返回删除的目录数。"""
    cutoff = time.time() - keep_days * 86400
    removed = 0
    if not directory.is_dir():
        return 0
    for p in directory.iterdir():
        try:
            if p.is_dir() and p.stat().st_mtime < cutoff:
                shutil.rmtree(p)
                removed += 1
        except OSError:
            continue
    return removed
