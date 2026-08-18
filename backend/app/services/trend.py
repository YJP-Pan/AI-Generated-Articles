"""§9 Trend Engine — 四個獨立分數，不合併成單一熱度指標。

刻意用純函式加可讀權重實作，不用 AI：分數必須可重現、可解釋、可稽核。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import SourceItem, Topic, utcnow
from .collector import enrich_epss

# §9.3 台灣企業常見產品
TAIWAN_VENDORS = {
    "Microsoft": 18, "Fortinet": 20, "Palo Alto Networks": 16, "Cisco": 16,
    "QNAP": 22, "Synology": 22, "VMware": 18, "Linux": 12, "Zyxel": 14,
    "D-Link": 14, "TP-Link": 12, "SonicWall": 12, "Citrix": 12, "Ivanti": 12,
}
TAIWAN_PRODUCTS = {
    "vpn": 20, "nas": 20, "router": 16, "firewall": 14, "ot": 18, "ics": 18,
    "scada": 16, "exchange": 12, "active directory": 12, "rdp": 10,
}

# §9.4 Strategic Relevance
STRATEGIC_KEYWORDS = {
    "ai security": 25, "agentic ai": 25, "shadow ai": 20, "llm": 18,
    "supply chain": 22, "cloud security": 18, "identity": 16, "zero trust": 16,
    "data breach": 14, "apt": 14,
}

# §9.2 Security Impact
IMPACT_SIGNALS = {
    "rce": 18, "remote code execution": 18, "authentication bypass": 16,
    "privilege escalation": 12, "zero-day": 16, "0-day": 16,
    "exploited": 14, "poc": 8, "wormable": 20, "unauthenticated": 14,
}


def _clamp(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 1)


def hot_score(topic: Topic, items: list[SourceItem]) -> float:
    """§9.1 熱度：Freshness 30 / Source Count 25 / Engagement 20 / Velocity 15 / Growth 10。

    熱度衡量的是「有多少人在討論」，所以除了 Freshness 之外的四項都需要
    佐證才給分：只有一個來源、零互動的漏洞條目最多只能拿到 30 分，
    而被四家媒體報導又在社群發酵的事件可以接近滿分。

    這是刻意的 —— 否則 NVD 每天上百筆單一來源的 CVE 會把真正的熱門話題淹掉。
    """
    now = utcnow()
    if not items:
        return 0.0

    hours_old = max(0.0, (now - (topic.first_seen_at or now)).total_seconds() / 3600)
    freshness = 30 * max(0.0, 1 - hours_old / 72)  # 72 小時內線性衰減

    # 來源數只算「編輯型」來源。NVD 與 CISA KEV 是資料庫，一筆漏洞登錄
    # 不代表有人在討論它 —— 這是「漏洞清單」和「熱門話題」的分界。
    editorial_sources = len({i.source_id for i in items if i.source and i.source.tier >= 2})
    source_component = 25 * min(1.0, editorial_sources / 3)

    engagement = sum(i.engagement for i in items)
    engagement_component = 20 * min(1.0, engagement / 200)

    # Velocity / Growth 對單筆提及沒有意義，需要至少兩筆才計分
    if len(items) >= 2:
        recent = [
            i for i in items if i.published_at and (now - i.published_at).total_seconds() < 43200
        ]
        velocity = 15 * (len(recent) / len(items))
        growth = 10 * min(1.0, (len(items) - 1) / 5)
    else:
        velocity = 0.0
        growth = 0.0

    return _clamp(freshness + source_component + engagement_component + velocity + growth)


def security_impact_score(topic: Topic, items: list[SourceItem]) -> float:
    """§9.2 綜合 CVSS、利用狀態、KEV、漏洞類型、產品普及度。"""
    score = 0.0

    if topic.cvss is not None:
        score += topic.cvss * 4.5  # CVSS 10 → 45
    elif topic.cves:
        score += 20  # 有 CVE 但還沒有分數

    if topic.in_kev:
        score += 22  # 已列入 CISA KEV 是最強訊號
    if topic.exploitation_status == "active":
        score += 12

    if topic.epss is not None:
        score += topic.epss * 15  # EPSS 0..1

    text = " ".join([topic.title, topic.summary or ""] + [i.title for i in items]).lower()
    score += sum(weight for signal, weight in IMPACT_SIGNALS.items() if signal in text)

    # 產品普及度：知名廠商愈多，影響面愈廣
    score += min(10, len(topic.vendors) * 4)

    return _clamp(score)


def taiwan_relevance_score(topic: Topic) -> float:
    """§9.3 針對台灣企業常見資產加權。"""
    score = 15.0  # 基礎分：資安事件對台灣企業多少都有參考價值
    score += sum(w for v, w in TAIWAN_VENDORS.items() if v in topic.vendors)
    score += sum(w for p, w in TAIWAN_PRODUCTS.items() if p in topic.products)
    if topic.in_kev:
        score += 10
    return _clamp(score)


def strategic_relevance_score(topic: Topic) -> float:
    """§9.4 對應 Gartner 等戰略研究議題。"""
    text = f"{topic.title} {topic.summary or ''} {' '.join(topic.keywords)}".lower()
    score = 10.0
    score += sum(w for k, w in STRATEGIC_KEYWORDS.items() if k in text)
    if topic.category in ("ai-security", "threat-intelligence"):
        score += 15
    return _clamp(score)


def score_topics(db: Session, topics: list[Topic]) -> list[Topic]:
    """為指定 Topic 重算四個分數，並補上 EPSS。"""
    if not topics:
        return []

    # 批次查 EPSS，避免每個 topic 打一次 API
    all_cves = [c for t in topics for c in t.cves]
    epss_map = enrich_epss(all_cves)

    for topic in topics:
        items = db.scalars(select(SourceItem).where(SourceItem.topic_id == topic.id)).all()

        # 從情報來源回填技術事實
        kev_names = {"CISA KEV"}
        for item in items:
            if item.source and item.source.name in kev_names:
                topic.in_kev = True
                topic.exploitation_status = "active"

        if topic.cves:
            scores = [epss_map[c] for c in topic.cves if c in epss_map]
            if scores:
                topic.epss = round(max(scores), 4)

        topic.hot_score = hot_score(topic, items)
        topic.security_impact_score = security_impact_score(topic, items)
        topic.taiwan_relevance_score = taiwan_relevance_score(topic)
        topic.strategic_relevance_score = strategic_relevance_score(topic)
        topic.source_count = len({i.source_id for i in items})
        topic.editorial_source_count = len(
            {i.source_id for i in items if i.source and i.source.tier >= 2}
        )

    db.commit()
    return topics


def is_newsworthy(topic: Topic) -> bool:
    """這個主題值不值得寫成文章？

    NVD 每天登錄上百筆漏洞，那是資料庫內容，不是話題。有編輯寫過才算
    有人在討論。符合任一條件即可：
      - 至少一個編輯型來源報導過（新聞、研究部落格、社群）
      - 已列入 CISA KEV：確認遭實際利用，即使還沒有媒體報導也該寫
    """
    return topic.editorial_source_count >= 1 or topic.in_kev


def rank_topics(
    db: Session,
    limit: int = 10,
    minimum_trend_score: float = 0,
    categories: list[str] | None = None,
    newsworthy_only: bool = False,
) -> list[Topic]:
    """依綜合分數排序。排序在 Python 端做，因為 trend_score 是計算屬性。"""
    topics = db.scalars(select(Topic)).all()

    if categories:
        wanted = set(categories)
        topics = [t for t in topics if t.category in wanted]
    if newsworthy_only:
        topics = [t for t in topics if is_newsworthy(t)]

    ranked = sorted(topics, key=lambda t: t.trend_score, reverse=True)
    return [t for t in ranked if t.trend_score >= minimum_trend_score][:limit]
