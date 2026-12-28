#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""网易矩阵号 → ima 知识库自动导入（精简版，无邮箱投递）

从 netease-subscribe 仓迁移：保留 抓取(T-id sub 页) / 分类(网易正文 vs 微信原文) /
去重(state.json) / ima import_urls 双写，砍掉 clawemail 邮箱投递链路。

配置:
  accounts.json   网易矩阵号清单（brand + tid）
  state.json      去重状态（URL 集合）
  ima_folders.json brand → ima folder_id 映射（可选）
环境变量:
  IMA_OPENAPI_CLIENTID / IMA_OPENAPI_APIKEY   ima openapi 凭证（workflow secret 注入）
  IMA_KB_ID                                   目标知识库（默认 网络文章收藏）
"""
import os, re, json, sys, time
import urllib.request, urllib.error

WORK = os.path.dirname(os.path.abspath(__file__))
ACCOUNTS = os.path.join(WORK, "accounts.json")
STATE = os.path.join(WORK, "state.json")
FOLDERS_FILE = os.path.join(WORK, "ima_folders.json")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
HOME = "https://www.163.com/dy/"
SUB_TMPL = "https://c.m.163.com/news/sub/%s.html"
MAX_PER_BRAND = 5
MAX_PER_RUN = 60

IMA_KB_ID = os.environ.get("IMA_KB_ID", "az9Le1PXuRLmy29uVVi9TC9-jRv9rGiC3KTGJh2FuY0=")
_BYLINE = re.compile(r'<a[^>]*dy/media/(T\d+)\.html[^>]*>([^<]+)</a>')


def log(msg):
    print(time.strftime("[%H:%M:%S] ") + msg, flush=True)


def fetch(url, ua=UA, timeout=15, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": ua,
                "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
            time.sleep(2 * (i + 1))
    raise last


def norm_url(u):
    u = (u or "").strip()
    u = re.sub(r'^https?://www\.163\.com/dy/article/', 'https://www.163.com/dy/article/', u)
    return u


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def article_links_for(acc):
    """Return the account's article URL list (normalized and deduped, newest first)."""
    if acc.get("tid"):
        try:
            html = fetch(SUB_TMPL % acc["tid"])
        except Exception as e:
            log("  ✗ 拉取 sub 页失败 %s: %s" % (acc["brand"], e))
            return []
        pat = re.compile(r'https?://[a-z.]*163\.com/[a-z]+/article/[A-Za-z0-9]+\.html')
    else:
        try:
            html = fetch(acc.get("page", HOME))
        except Exception as e:
            log("  ✗ 抓取主页失败 %s: %s" % (acc["brand"], e))
            return []
        artpath = acc.get("artpath", "dy/article")
        pat = re.compile(r'https?://www\.163\.com/%s/[A-Za-z0-9]+\.html' % re.escape(artpath))
    seen, out = set(), []
    for u in pat.findall(html):
        nu = norm_url(u)
        if nu not in seen:
            seen.add(nu)
            out.append(nu)
    return out


def is_substantial(text, page_html):
    """正文质量判断：过滤微信原文桩/导航页。"""
    if not text or len(text) < 30:
        return False
    guide = re.search(r'点击继续查看|下载地址|安卓用户|iPhone用户|使用安卓|获得更流畅|客户端', page_html or "")
    if guide and len(text) < 200:
        return False
    return True


def extract_title(html):
    m = re.search(r'<title>([^<]+)</title>', html or "")
    if not m:
        return ""
    t = m.group(1).strip()
    for suf in (' - 网易新闻', '_网易新闻', ' - 网易', '_网易', '_手机网易网',
                ' - 手机网易网', ' | 网易', ' - 网易文创'):
        t = t.replace(suf, "")
    return t.strip()


def extract_body(html):
    """提取正文纯文本（网易正文页或微信原文页）。"""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    node = (soup.find("article") or soup.find("div", class_=re.compile("article|content|post_body"))
            or soup.find("div", id=re.compile("content|article")))
    if node is None:
        node = soup.body or soup
    text = node.get_text("\n", strip=True)
    lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 4]
    return "\n".join(lines[:80])


def ima_folder_for(brand, folders):
    if not brand:
        return None
    b = brand.strip()
    return folders.get(b) or folders.get(b.replace(" ", "")) or None


def ima_api_post(path, payload, cid, key, timeout=30):
    url = "https://ima.qq.com/" + path
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
            "ima-openapi-clientid": cid,
            "ima-openapi-apikey": key,
            "ima-openapi-ctx": "netease_crawl/1.0",
            "Content-Type": "application/json",
        })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def push_to_ima(items):
    """把本轮新文章推送到 ima 知识库（import_urls，IMA 抓取并永久存储正文快照）。"""
    if not items:
        return 0
    cid = os.environ.get("IMA_OPENAPI_CLIENTID", "")
    key = os.environ.get("IMA_OPENAPI_APIKEY", "")
    if not (cid and key):
        log("  ⚠ IMA 凭证缺失（secret 未配置），跳过知识库推送")
        return 0
    folders = load_json(FOLDERS_FILE, {})
    kb = os.environ.get("IMA_KB_ID", IMA_KB_ID)
    n = 0
    for it in items:
        folder = ima_folder_for(it.get("brand"), folders)
        payload = {"knowledge_base_id": kb, "urls": [it["url"]]}
        if folder:
            payload["folder_id"] = folder
        try:
            resp = ima_api_post("openapi/wiki/v1/import_urls", payload, cid, key)
            results = ((resp.get("data") or {}).get("results") or {})
            ok = sum(1 for v in results.values() if (v or {}).get("ret_code") == 0)
            if ok:
                n += 1
                where = ("文件夹[%s]" % it.get("brand")) if folder else "根目录"
                log("  ⇪ IMA 入库 %s: %s" % (where, it["title"][:40]))
            else:
                log("  ✗ IMA 入库失败(跳过): %s" % it["url"])
        except Exception as e:
            log("  ✗ IMA 推送异常(跳过): %s | %s" % (it["url"], str(e)[:100]))
        time.sleep(1)
    log("  ⇪ IMA 知识库本轮共入库 %d/%d 条" % (n, len(items)))
    return n


def run(only_brand=None, limit=None):
    cfg = load_json(ACCOUNTS, {})
    accounts = cfg.get("accounts", [])
    if only_brand:
        accounts = [a for a in accounts if a.get("brand") == only_brand]
    state = load_json(STATE, {})
    sent_urls = set(state.get("sent", []))
    folders = load_json(FOLDERS_FILE, {})
    log("开始: %d 个网易矩阵号" % len(accounts))

    ima_items, total_new = [], 0
    for acc in accounts:
        brand = acc.get("brand", "?")
        links = article_links_for(acc)
        fresh = [u for u in links if norm_url(u) not in sent_urls][:MAX_PER_BRAND]
        if not fresh:
            continue
        log("  · %s: %d 篇新文章" % (brand, len(fresh)))
        for url in fresh:
            if limit and total_new >= limit:
                break
            try:
                page = fetch(url)
            except Exception as e:
                log("    ✗ 抓取失败: %s | %s" % (url, str(e)[:80]))
                continue
            title = extract_title(page)
            body = extract_body(page)
            if not is_substantial(body, page):
                log("    ✗ 正文不足, 跳过: %s" % title[:30])
                sent_urls.add(norm_url(url))  # 低质页标记已处理，避免反复重试
                continue
            ima_items.append({"brand": brand, "title": title, "body": body,
                              "url": url, "date": time.strftime("%Y-%m-%d")})
            sent_urls.add(norm_url(url))
            total_new += 1
            log("    ✓ %s" % title[:40])
        if limit and total_new >= limit:
            break

    # 去重状态先落盘（防中途崩溃重复导入）
    state["sent"] = sorted(sent_urls)
    state["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_json(STATE, state)
    push_to_ima(ima_items)
    log("本轮新增: %d 篇, IMA 入库完成" % total_new)
    return total_new


if __name__ == "__main__":
    ob = None
    lm = None
    if "--brand" in sys.argv:
        ob = sys.argv[sys.argv.index("--brand") + 1]
    if "--limit" in sys.argv:
        lm = int(sys.argv[sys.argv.index("--limit") + 1])
    n = run(only_brand=ob, limit=lm)
    sys.exit(0 if n >= 0 else 1)
