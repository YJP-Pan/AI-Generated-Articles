"""Topic Intelligence — 去重 + 分群 + 實體彙整（規格書 §3 第四層）。

V1 用「CVE 優先 + 標題相似度」分群。規格書提到的 pgvector / embedding
是 V2 的事；在只有數百筆／天的量級下，這個做法夠準且不需要額外基礎設施。

分群這件事寧可保守：合併不足只是讓熱度分數偏低，合併過頭會把不相關的
事件黏成一個主題，接下來就會生出胡說八道的文章。所以：
  - 共用 CVE 才做精確合併（同一個漏洞就是同一件事）
  - 其餘一律要標題夠像才合併，光是共用廠商名（例如都提到 Microsoft）不算
"""

from __future__ import annotations

import re
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import SourceItem, Topic, utcnow

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "in", "to", "for", "on", "with", "is",
    "are", "was", "were", "new", "cve", "vulnerability", "vulnerabilities",
    "security", "flaw", "bug", "issue", "critical", "high", "attack", "attacks",
    "how", "what", "why", "can", "could", "may", "your", "you", "its", "it",
    "from", "into", "via", "after", "before", "more", "than", "that", "this",
}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9\-\.]{2,}")

# 標題相似度門檻。兩個都是刻意訂得嚴格 —— 見檔案開頭的說明。
SIMILARITY_STRICT = 0.45
SIMILARITY_WITH_SHARED_ENTITIES = 0.35


def _tokens(text: str) -> set[str]:
    return {t for t in TOKEN_RE.findall(text.lower()) if t not in STOPWORDS}


def _overlap(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _cluster_key(item: SourceItem) -> str:
    """只有 CVE 能作為精確合併的依據。

    早期版本用「廠商＋產品＋關鍵字」組 key，結果所有提到 Microsoft 的
    項目都撞成同一個主題。實體重疊代表題材相近，不代表是同一起事件。
    """
    if item.cves:
        return f"cve:{item.cves[0]}"
    return f"item:{item.source_id}:{item.external_id[:120]}"


def _match_existing(
    item: SourceItem, tokens: set[str], candidates: dict[str, dict]
) -> str | None:
    """在既有主題中找同一起事件，找不到就回 None。"""
    if not tokens:
        return None

    best_key, best_score = None, 0.0
    item_vendors = set(item.vendors)
    item_keywords = set(item.keywords)

    for key, cand in candidates.items():
        score = _overlap(tokens, cand["tokens"])
        if score <= best_score:
            continue

        # 同時共用廠商與關鍵字時，允許標題稍微不那麼像
        shared_entities = bool(item_vendors & cand["vendors"]) and bool(
            item_keywords & cand["keywords"]
        )
        threshold = SIMILARITY_WITH_SHARED_ENTITIES if shared_entities else SIMILARITY_STRICT

        if score >= threshold:
            best_key, best_score = key, score

    return best_key


def cluster_items(db: Session, items: list[SourceItem]) -> list[Topic]:
    """把新情報掛到既有 Topic，或建立新 Topic。回傳受影響的 Topic。"""
    if not items:
        return []

    existing = {t.cluster_key: t for t in db.scalars(select(Topic)).all()}
    # 比對用的快取。刻意只記錄「主題代表標題」的實體，不隨合併累積 ——
    # 累積會讓主題愈併愈鬆，最後把不相關的事件全吸進來。
    candidates = {
        key: {
            "tokens": _tokens(t.title),
            "vendors": set(t.vendors),
            "keywords": set(t.keywords),
        }
        for key, t in existing.items()
    }
    touched: dict[int, Topic] = {}

    for item in items:
        key = _cluster_key(item)
        tokens = _tokens(item.title)
        topic = existing.get(key)

        if topic is None:
            matched_key = _match_existing(item, tokens, candidates)
            if matched_key:
                topic = existing[matched_key]

        if topic is None:
            topic = Topic(
                title=item.title[:500],
                cluster_key=key,
                summary=item.summary,
                category=_category_of(item),
                cves=list(item.cves),
                vendors=list(item.vendors),
                products=list(item.products),
                keywords=list(item.keywords),
                # 記的是「系統首次發現」的時間，不是 CVE 原始發布日。
                # NVD 查的是近期修改，很多 CVE 發布於數年前，用原始日期會
                # 讓 freshness 永遠是 0。
                first_seen_at=utcnow(),
            )
            db.add(topic)
            db.flush()  # 需要 topic.id 才能掛 item
            existing[key] = topic
            candidates[key] = {
                "tokens": tokens,
                "vendors": set(item.vendors),
                "keywords": set(item.keywords),
            }
        else:
            topic.cves = sorted(set(topic.cves) | set(item.cves))
            topic.vendors = sorted(set(topic.vendors) | set(item.vendors))
            topic.products = sorted(set(topic.products) | set(item.products))
            topic.keywords = sorted(set(topic.keywords) | set(item.keywords))
            if not topic.summary and item.summary:
                topic.summary = item.summary

        item.topic_id = topic.id
        topic.last_updated_at = utcnow()
        touched[topic.id] = topic

    db.flush()

    for topic in touched.values():
        topic.source_count = (
            db.scalar(
                select(func.count(func.distinct(SourceItem.source_id))).where(
                    SourceItem.topic_id == topic.id
                )
            )
            or 0
        )

    db.commit()
    return list(touched.values())


# 分類規則，由具體到一般依序比對。新聞標題不會直接寫「vulnerability」，
# 所以要涵蓋實際會出現的講法（"flaw"、"takeover"、"stealer"…）。
CATEGORY_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("ransomware", re.compile(
        r"ransomware|extortion|ransom demand|lockbit|blackcat|alphv|cl0p|clop|akira|"
        r"encrypt(ed|s)? (files|systems)|double extortion", re.I)),
    ("data-breach", re.compile(
        r"data breach|breached|data leak|leaked (data|records|database)|stolen (data|records)|"
        r"exposed (records|database|customer)|data theft|customer data|pii", re.I)),
    ("ai-security", re.compile(
        r"\bai\b|\bllm\b|genai|generative ai|copilot|chatgpt|openai|anthropic|claude|gemini|"
        r"prompt injection|agentic|shadow ai|\bmcp\b|model (poisoning|theft)|deepfake", re.I)),
    ("supply-chain", re.compile(
        r"supply chain|\bnpm\b|pypi|maven|package (registry|manager)|malicious (package|extension|"
        r"dependency)|typosquat|dependency confusion|vs ?code extension", re.I)),
    ("malware", re.compile(
        r"malware|trojan|infostealer|stealer|backdoor|botnet|spyware|keylogger|rootkit|"
        r"loader|dropper|wiper|cryptominer", re.I)),
    ("threat-intelligence", re.compile(
        r"\bapt\d*\b|threat actor|threat group|campaign|espionage|nation.state|state.sponsored|"
        r"lazarus|(china|russia|iran|north korea).(linked|based|backed)|hacking group|"
        r"cybercrime|dark web|initial access broker", re.I)),
    ("vulnerability", re.compile(
        r"cve-\d|vulnerabilit|zero.day|0.day|\brce\b|remote code execution|exploit|"
        r"security (flaw|bug|hole)|\bflaw(s)?\b|patch|authentication bypass|privilege escalation|"
        r"sql injection|\bxss\b|takeover|unauthenticated", re.I)),
]


def _category_of(item: SourceItem) -> str:
    text = f"{item.title} {item.summary or ''}"
    for category, pattern in CATEGORY_PATTERNS:
        if pattern.search(text):
            return category
    if item.cves:
        return "vulnerability"
    return "general"


def top_keywords(items: list[SourceItem], limit: int = 8) -> list[str]:
    counter: Counter[str] = Counter()
    for item in items:
        counter.update(item.keywords)
    return [k for k, _ in counter.most_common(limit)]
