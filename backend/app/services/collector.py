"""Collector + Normalize — 規格書 §3 的前兩層。

真實呼叫公開端點，全部免金鑰。任何來源失敗都只記錄在 Source.last_error，
不會中斷整批收集。

兩個關鍵設計：
1. RSS 一律用 httpx 抓（走 certifi）再交給 feedparser 解析。
   feedparser 自己抓會用 urllib，在未設定憑證的環境會 SSL 失敗，而且
   失敗時只設 bozo 旗標不丟例外 —— 那會讓來源看起來「正常」但永遠 0 筆。
2. NVD 只收 CVSS >= 9.0。它一天可以吐上百筆漏洞條目，門檻放低會把
   真正有人在討論的新聞事件淹掉。漏洞細節該是文章的佐證，不是選題來源。
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

import feedparser
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Source, SourceItem, utcnow

log = logging.getLogger(__name__)

CVE_RE = re.compile(r"CVE-\d{4}-\d{4,7}", re.IGNORECASE)

# 有些站台擋掉非瀏覽器的 User-Agent
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, */*;q=0.8",
}

# §9.3 台灣企業常見產品；同時作為 vendor 抽取字典
VENDOR_KEYWORDS = {
    "microsoft": "Microsoft", "windows": "Microsoft", "azure": "Microsoft",
    "fortinet": "Fortinet", "fortigate": "Fortinet",
    "palo alto": "Palo Alto Networks", "pan-os": "Palo Alto Networks",
    "cisco": "Cisco", "qnap": "QNAP", "synology": "Synology",
    "vmware": "VMware", "broadcom": "VMware", "citrix": "Citrix",
    "ivanti": "Ivanti", "apache": "Apache", "linux": "Linux",
    "apple": "Apple", "google": "Google", "cloudflare": "Cloudflare",
    "sonicwall": "SonicWall", "zyxel": "Zyxel", "d-link": "D-Link",
    "tp-link": "TP-Link", "oracle": "Oracle", "sap": "SAP",
    "openai": "OpenAI", "anthropic": "Anthropic",
}

PRODUCT_KEYWORDS = [
    "vpn", "nas", "router", "firewall", "ot", "ics", "scada",
    "kubernetes", "docker", "exchange", "sharepoint", "outlook",
    "active directory", "rdp", "ssh", "wordpress", "jenkins", "gitlab",
]

TOPIC_KEYWORDS = [
    "ransomware", "zero-day", "0-day", "rce", "supply chain", "phishing",
    "ai security", "agentic ai", "shadow ai", "llm", "data breach",
    "privilege escalation", "authentication bypass", "botnet", "apt",
    "cloud security", "identity", "zero trust", "sql injection", "xss",
    "espionage", "spyware", "extortion", "infostealer", "backdoor",
]

# 來源目錄。使用者從這裡挑要追蹤誰 —— 系統不會自動幫你加。
SOURCE_CATALOGUE = [
    # ---- Tier 1：技術證據（判定事件技術事實）----
    {"name": "CISA KEV", "kind": "api", "tier": 1,
     "url": "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"},
    {"name": "NVD Critical CVEs", "kind": "api", "tier": 1,
     "url": "https://services.nvd.nist.gov/rest/json/cves/2.0"},

    # ---- Tier 2：資安研究與量化數據 ----
    # 這一層是「有自家觀測數據」的來源：季報、年度報告、遙測統計。
    # 寫品牌文章最需要的就是這種可引用的數字，而不是又一篇新聞轉述。
    {"name": "Check Point Research", "kind": "rss", "tier": 2,
     "url": "https://research.checkpoint.com/feed/"},
    {"name": "Securelist (Kaspersky)", "kind": "rss", "tier": 2,
     "url": "https://securelist.com/feed/"},
    {"name": "Recorded Future", "kind": "rss", "tier": 2,
     "url": "https://www.recordedfuture.com/feed"},
    {"name": "CrowdStrike", "kind": "rss", "tier": 2,
     "url": "https://www.crowdstrike.com/blog/feed/"},
    {"name": "Cloudflare Blog", "kind": "rss", "tier": 2,
     "url": "https://blog.cloudflare.com/rss/"},
    {"name": "JPCERT/CC", "kind": "rss", "tier": 2,
     "url": "https://blogs.jpcert.or.jp/en/atom.xml"},
    {"name": "SANS Internet Storm Center", "kind": "rss", "tier": 2,
     "url": "https://isc.sans.edu/rssfeed_full.xml"},
    {"name": "Schneier on Security", "kind": "rss", "tier": 2,
     "url": "https://www.schneier.com/feed/"},

    # ---- Tier 3：威脅情報與資安新聞（熱門話題的主力）----
    {"name": "The Hacker News", "kind": "rss", "tier": 3,
     "url": "https://feeds.feedburner.com/TheHackersNews"},
    {"name": "Dark Reading", "kind": "rss", "tier": 3,
     "url": "https://www.darkreading.com/rss.xml"},
    {"name": "SecurityWeek", "kind": "rss", "tier": 3,
     "url": "https://www.securityweek.com/feed/"},
    {"name": "The Record", "kind": "rss", "tier": 3,
     "url": "https://therecord.media/feed/"},
    {"name": "Krebs on Security", "kind": "rss", "tier": 3,
     "url": "https://krebsonsecurity.com/feed/"},
    {"name": "Unit 42", "kind": "rss", "tier": 3,
     "url": "https://unit42.paloaltonetworks.com/feed/"},
    {"name": "Cisco Talos", "kind": "rss", "tier": 3,
     "url": "https://blog.talosintelligence.com/rss/"},
    {"name": "Microsoft Security Blog", "kind": "rss", "tier": 3,
     "url": "https://www.microsoft.com/en-us/security/blog/feed/"},
    {"name": "Google Project Zero", "kind": "rss", "tier": 3,
     "url": "https://googleprojectzero.blogspot.com/feeds/posts/default"},
    {"name": "ESET WeLiveSecurity", "kind": "rss", "tier": 3,
     "url": "https://www.welivesecurity.com/en/rss/feed/"},
    {"name": "Rapid7", "kind": "rss", "tier": 3,
     "url": "https://www.rapid7.com/blog/rss/"},
    {"name": "Qualys", "kind": "rss", "tier": 3,
     "url": "https://blog.qualys.com/feed"},

    # ---- Tier 4：社群熱度訊號 ----
    {"name": "Hacker News", "kind": "social", "tier": 4,
     "url": "https://hn.algolia.com/api/v1/search_by_date"},
]

# 已知會擋程式化存取（403）的來源，保留說明避免日後有人再加一次
# 實測過但加不進來的來源。分兩種：
#
#   permanent  結構性問題，不會因為再試一次就通（沒有 feed、需要 OAuth）
#   transient  當下失敗，但可能只是暫時的（逾時、SSL 中斷、暫時性 4xx）
#
# 把一次逾時就永久列黑名單是不對的，所以 transient 的保留 URL，UI 上可重測。
BLOCKED_SOURCES = {
    "CISA Advisories RSS": {
        "reason": "cisa.gov 的 advisories feed 回 403（KEV 的靜態 JSON 可正常存取）",
        "kind": "transient",
        "url": "https://www.cisa.gov/cybersecurity-advisories/all.xml",
    },
    "BleepingComputer": {
        "reason": "回 403，即使帶瀏覽器 User-Agent",
        "kind": "transient",
        "url": "https://www.bleepingcomputer.com/feed/",
    },
    "Reddit r/netsec": {
        "reason": "回 403 Blocked，需要 OAuth 憑證",
        "kind": "permanent",
        "url": "https://www.reddit.com/r/netsec/.rss",
    },
    "Gartner": {
        "reason": "Cloudflare 反機器人保護，六個 feed 端點與首頁全數回 403（帶完整瀏覽器標頭仍然）",
        "kind": "permanent",
        "url": "https://blogs.gartner.com/feed/",
    },
    "Verizon DBIR": {
        "reason": "沒有公開 RSS，報告需從網頁下載",
        "kind": "permanent",
        "url": "",
    },
    "Google TAG": {
        "reason": "blog.google 的 TAG 分類 feed 回 404",
        "kind": "permanent",
        "url": "https://blog.google/threat-analysis-group/rss/",
    },
    "Mandiant / GCP Threat Intel": {
        "reason": "cloud.google.com 的 feed 回 200 但內容不是有效 RSS",
        "kind": "permanent",
        "url": "https://cloud.google.com/blog/topics/threat-intelligence/rss/",
    },
    "ENISA": {
        "reason": "publications 的 @@rss.xml 回 404",
        "kind": "permanent",
        "url": "https://www.enisa.europa.eu/publications/@@rss.xml",
    },
    "Akamai Security Research": {
        "reason": "回 403",
        "kind": "transient",
        "url": "https://www.akamai.com/site/en/documents/research-paper/rss.xml",
    },
    "Trend Micro Research": {
        "reason": "SSL 交握中斷（UNEXPECTED_EOF）",
        "kind": "transient",
        "url": "https://feeds.trendmicro.com/TrendMicroResearch",
    },
    "Sophos News": {
        "reason": "連線逾時",
        "kind": "transient",
        "url": "https://news.sophos.com/en-us/feed/",
    },
}

# 各來源的發文頻率差很多：日報型媒體每天更新，研究型部落格可能一個月一篇。
# 用同一個回看窗會讓研究來源永遠是 0 筆，那些正是最有價值的深度分析。
# 這裡設定每個來源的「最短回看窗」，實際使用 max(使用者設定, 這個值)。
MIN_LOOKBACK_HOURS = {
    "CISA KEV": 168,                 # KEV 收錄是批次進行；再長會讓首次執行灌入整月存量
    "Unit 42": 336,
    "Cisco Talos": 336,
    "Microsoft Security Blog": 336,
    "Google Project Zero": 4320,     # 實測最新一篇是 97 天前；一年只有幾篇，但每篇都重要
    "Schneier on Security": 336,
    "Krebs on Security": 336,
    "The Hacker News": 168,          # feedburner 鏡像有時會落後

    # 研究型來源是週更／月更，用 24 小時的窗口去抓永遠是 0 筆。
    # 下面的數值取自實測的發文間隔（2026-08 量測），不是猜的：
    "Check Point Research": 336,     # 平均間隔約 94h
    "Securelist (Kaspersky)": 336,   # 約 40h
    "Recorded Future": 336,          # 約 48h
    "CrowdStrike": 336,              # feed 無日期欄位
    "Cloudflare Blog": 168,          # 約 18h
    "JPCERT/CC": 2160,               # 約 539h（22 天）—— 一季才幾篇，但都是觀測數據
    "SANS Internet Storm Center": 168,
    "ESET WeLiveSecurity": 336,      # 實測最新一篇 108h 前
    "Qualys": 336,                   # 實測最新一篇 106h 前
    "Rapid7": 336,
    # 強關聯詞過濾很嚴，168h 才有個位數命中；社群訊號本來就是看討論量不是看新鮮度
    "Hacker News": 168,
    "Dark Reading": 168,
    "The Record": 168,
}


def effective_lookback(source: Source, requested_hours: int) -> int:
    return max(requested_hours, MIN_LOOKBACK_HOURS.get(source.name, 0))


# --------------------------------------------------------------------------- #
# Normalize
# --------------------------------------------------------------------------- #

def extract_entities(text: str) -> dict[str, list[str]]:
    """從標題／摘要抽出 CVE、vendor、product、keyword。"""
    lower = text.lower()
    return {
        "cves": sorted({m.upper() for m in CVE_RE.findall(text)}),
        "vendors": sorted({v for k, v in VENDOR_KEYWORDS.items() if k in lower}),
        "products": sorted({p for p in PRODUCT_KEYWORDS if p in lower}),
        "keywords": sorted({k for k in TOPIC_KEYWORDS if k in lower}),
    }


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.replace("Z", "").split("+")[0], fmt).replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            continue
    return None


# --------------------------------------------------------------------------- #
# Fetchers
# --------------------------------------------------------------------------- #

def fetch_cisa_kev(source: Source, lookback_hours: int) -> list[dict]:
    cutoff = (utcnow() - timedelta(hours=lookback_hours)).date()
    with httpx.Client(timeout=30, follow_redirects=True, headers=BROWSER_HEADERS) as client:
        data = client.get(source.url).raise_for_status().json()

    out = []
    for v in data.get("vulnerabilities", []):
        added = _parse_dt(v.get("dateAdded"))
        if added and added.date() < cutoff:
            continue
        title = f"{v.get('vendorProject')} {v.get('product')}：{v.get('vulnerabilityName')}"
        out.append({
            "external_id": v["cveID"],
            "title": title,
            "url": f"https://nvd.nist.gov/vuln/detail/{v['cveID']}",
            "summary": v.get("shortDescription"),
            "published_at": added,
            "engagement": 0,
            **extract_entities(f"{title} {v.get('shortDescription', '')}"),
        })
    return out


def fetch_nvd(source: Source, lookback_hours: int) -> list[dict]:
    """只收 CVSS >= 9.0 的關鍵漏洞。門檻放低會把新聞事件淹掉。"""
    end = utcnow()
    start = end - timedelta(hours=min(lookback_hours, 120))
    params = {
        "lastModStartDate": start.strftime("%Y-%m-%dT%H:%M:%S.000"),
        "lastModEndDate": end.strftime("%Y-%m-%dT%H:%M:%S.000"),
        "resultsPerPage": 200,
    }
    with httpx.Client(timeout=45, follow_redirects=True, headers=BROWSER_HEADERS) as client:
        data = client.get(source.url, params=params).raise_for_status().json()

    out = []
    for entry in data.get("vulnerabilities", []):
        cve = entry.get("cve", {})
        cve_id = cve.get("id")
        if not cve_id:
            continue
        desc = next((d["value"] for d in cve.get("descriptions", []) if d.get("lang") == "en"), "")
        cvss = _best_cvss(cve.get("metrics", {}))
        if cvss is None or cvss < 9.0:
            continue
        out.append({
            "external_id": cve_id,
            "title": f"{cve_id}：{desc[:160]}",
            "url": f"https://nvd.nist.gov/vuln/detail/{cve_id}",
            "summary": desc,
            "published_at": _parse_dt(cve.get("published")),
            "engagement": 0,
            "cvss": cvss,
            **extract_entities(f"{cve_id} {desc}"),
        })
    return out


def _best_cvss(metrics: dict) -> float | None:
    for key in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        for m in metrics.get(key, []):
            score = m.get("cvssData", {}).get("baseScore")
            if score is not None:
                return float(score)
    return None


def fetch_rss(source: Source, lookback_hours: int) -> list[dict]:
    """用 httpx 取得內容再交給 feedparser 解析。

    feedparser 自行抓取會走 urllib（無 certifi）而 SSL 失敗，且失敗時
    只設 bozo 旗標不丟例外 —— 那會讓來源看起來正常但永遠 0 筆。
    """
    with httpx.Client(timeout=30, follow_redirects=True, headers=BROWSER_HEADERS) as client:
        resp = client.get(source.url)
        resp.raise_for_status()

    feed = feedparser.parse(resp.content)
    if not feed.entries:
        reason = getattr(feed, "bozo_exception", None)
        raise ValueError(f"RSS 沒有解析出任何項目{f'：{reason}' if reason else ''}")

    cutoff = utcnow() - timedelta(hours=lookback_hours)
    out = []
    for entry in feed.entries[:80]:
        published = None
        for field in ("published_parsed", "updated_parsed"):
            parsed = getattr(entry, field, None)
            if parsed:
                published = datetime(*parsed[:6], tzinfo=timezone.utc)
                break
        if published and published < cutoff:
            continue

        title = entry.get("title", "")
        if not title:
            continue
        summary = re.sub(r"<[^>]+>", " ", entry.get("summary", ""))
        summary = re.sub(r"\s+", " ", summary).strip()[:1500]

        out.append({
            "external_id": entry.get("id") or entry.get("link") or title,
            "title": title,
            "url": entry.get("link", ""),
            "summary": summary,
            "published_at": published,
            "engagement": 0,
            **extract_entities(f"{title} {summary}"),
        })
    return out


# HN 上與資安真正相關的強關聯詞。刻意不用單獨的 "hack" 或 "attack"：
# 前者會命中 "Hacker News" 自己，後者太泛。
HN_STRONG_TERMS = re.compile(
    r"(vulnerabilit|exploit|cve-\d|zero-day|0-day|ransomware|malware|botnet|backdoor"
    r"|phishing|data breach|data leak|\brce\b|privilege escalation|supply.chain attack"
    r"|threat actor|\bapt\d|infosec|cybersecurity|cyberattack|security (disclosure|flaw|bug|incident)"
    r"|patch tuesday|credential (theft|stuffing)|sql injection|\bxss\b|spyware|keylogger"
    r"|(was|were|been) (hacked|breached|compromised)|nation.state)",
    re.I,
)
HN_NOISE = re.compile(r"^(show|ask|tell) hn[:\s]", re.I)
HN_QUERIES = [
    "security", "vulnerability", "breach", "exploit", "malware",
    "ransomware", "cyberattack", "hacked", "zero-day", "data leak",
]


def fetch_hacker_news(source: Source, lookback_hours: int) -> list[dict]:
    """§4.2 社群訊號：只用來測熱度與發現早期事件，不當成技術事實。

    Algolia 的 query 是 AND 語意，多詞查詢會直接查不到東西，
    所以逐詞查詢再合併去重。之後用強關聯詞過濾標題，避免把
    一般科技新聞混進資安主題。
    """
    since = int((utcnow() - timedelta(hours=lookback_hours)).timestamp())
    hits: dict[str, dict] = {}

    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for query in HN_QUERIES:
            try:
                resp = client.get(
                    source.url,
                    params={
                        "query": query,
                        "tags": "story",
                        "numericFilters": f"created_at_i>{since}",
                        "hitsPerPage": 30,
                    },
                )
                resp.raise_for_status()
                for hit in resp.json().get("hits", []):
                    hits[hit["objectID"]] = hit
            except Exception as exc:  # noqa: BLE001 — 單一查詢失敗不影響其他查詢
                log.debug("HN 查詢 %r 失敗：%s", query, exc)

    out = []
    for hit in hits.values():
        title = hit.get("title") or ""
        engagement = int(hit.get("points") or 0) + int(hit.get("num_comments") or 0)

        # 三道過濾：資安關聯、排除 Show/Ask HN、最低討論量
        if not title or HN_NOISE.match(title):
            continue
        if not HN_STRONG_TERMS.search(title):
            continue
        if engagement < 10:
            continue

        out.append({
            "external_id": f"hn-{hit['objectID']}",
            "title": title,
            "url": hit.get("url") or f"https://news.ycombinator.com/item?id={hit['objectID']}",
            "summary": hit.get("story_text"),
            "published_at": _parse_dt(hit.get("created_at")),
            "engagement": engagement,
            **extract_entities(title),
        })
    return out


FETCHERS = {
    "CISA KEV": fetch_cisa_kev,
    "NVD Critical CVEs": fetch_nvd,
    "Hacker News": fetch_hacker_news,
}


def enrich_epss(cves: list[str]) -> dict[str, float]:
    """§5 EPSS = PREDICTION_MODEL，補上被利用機率。"""
    if not cves:
        return {}
    try:
        with httpx.Client(timeout=30) as client:
            resp = client.get(
                "https://api.first.org/data/v1/epss",
                params={"cve": ",".join(cves[:100])},
            )
            resp.raise_for_status()
            return {d["cve"]: float(d["epss"]) for d in resp.json().get("data", [])}
    except Exception as exc:  # noqa: BLE001 — 補充資料失敗不該擋住整批收集
        log.warning("EPSS 查詢失敗：%s", exc)
        return {}


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #

def add_sources_from_catalogue(db: Session, names: list[str]) -> list[Source]:
    """依名稱從目錄加入來源。使用者主動選擇時才呼叫。"""
    existing = {s.name for s in db.scalars(select(Source)).all()}
    added = []
    for spec in SOURCE_CATALOGUE:
        if spec["name"] in names and spec["name"] not in existing:
            source = Source(**spec)
            db.add(source)
            added.append(source)
    db.commit()
    return added


def collect(db: Session, lookback_hours: int = 24) -> list[SourceItem]:
    """跑一輪收集，回傳這次新增的 SourceItem。

    沒有啟用中的來源就直接回空清單 —— 不會自作主張幫使用者加來源。
    """
    new_items: list[SourceItem] = []

    for source in db.scalars(select(Source).where(Source.enabled.is_(True))).all():
        fetcher = FETCHERS.get(source.name, fetch_rss)
        window = effective_lookback(source, lookback_hours)
        try:
            rows = fetcher(source, window)
            if not rows:
                # 抓得到但沒有新內容是正常的（例如回看時間內沒新文章），
                # 記錄下來讓 UI 分辨得出「沒東西」和「壞掉」。
                source.last_error = None
                log.info("來源 %s 在回看區間內沒有項目。", source.name)
            else:
                source.last_error = None
        except Exception as exc:  # noqa: BLE001 — 單一來源失敗不影響其他來源
            log.warning("來源 %s 收集失敗：%s", source.name, exc)
            source.last_error = f"{type(exc).__name__}: {exc}"[:500]
            source.last_fetched_at = utcnow()
            continue

        seen = set(
            db.scalars(
                select(SourceItem.external_id).where(SourceItem.source_id == source.id)
            ).all()
        )
        for row in rows:
            if row["external_id"] in seen:
                continue
            seen.add(row["external_id"])
            item = SourceItem(
                source_id=source.id,
                external_id=str(row["external_id"])[:255],
                title=row["title"][:2000],
                url=row["url"][:1024],
                summary=row.get("summary"),
                published_at=row.get("published_at"),
                engagement=row.get("engagement", 0),
                cves=row.get("cves", []),
                vendors=row.get("vendors", []),
                products=row.get("products", []),
                keywords=row.get("keywords", []),
            )
            db.add(item)
            new_items.append(item)

        source.last_fetched_at = utcnow()

    db.commit()
    log.info("收集完成，新增 %d 筆情報。", len(new_items))
    return new_items


# --------------------------------------------------------------------------- #
# 來源健康度
# --------------------------------------------------------------------------- #

# 超過這個時間沒成功收集就算異常。監控排程通常是幾小時一次，
# 三天沒動代表排程沒開、或連續失敗到沒留下紀錄。
STALE_HOURS = 72


def source_health(source: Source, item_count: int, *, now: datetime | None = None) -> tuple[str, str]:
    """回傳 (health, message)。

    health: ok | error | never | stale | empty | disabled

    只看 last_error 是不夠的 —— 真正危險的是「連得上但永遠抓不到東西」：
    RSS 換網址、feed 改格式、內容被搬走，這些都不會拋錯，
    來源會一直顯示正常，直到有人發現選題庫幾週沒新東西。
    """
    now = now or utcnow()

    if not source.enabled:
        return "disabled", "已停用，不會收集"

    if source.last_error:
        return "error", f"無法連線：{source.last_error}"

    if source.last_fetched_at is None:
        return "never", "尚未收集過，狀態不明"

    hours = (now - source.last_fetched_at).total_seconds() / 3600
    if hours > STALE_HOURS:
        return "stale", f"已 {int(hours / 24)} 天沒成功收集"

    if item_count == 0:
        return "empty", "連得上，但一筆情報都沒抓到（feed 可能已換網址或改格式）"

    return "ok", ""
