"""§17 GEO Engine（Generative Engine Optimization）+ §19 GEO / Evidence / Freshness Score。

目標是讓 ChatGPT、Gemini、Perplexity、Google AI 能夠：
理解內容 → 抽取答案 → 判斷來源 → 引用文章。
"""

from __future__ import annotations

from datetime import timezone

from ..ai import AIProvider, AIResult
from ..models import Article, Topic, utcnow

GEO_SYSTEM = """你是 GEO（Generative Engine Optimization）專家。
目標是讓生成式搜尋引擎能正確抽取並引用這篇文章。

規則：
1. direct_answers：每則都要「問題 → 直接答案 → 依據 → 來源」四段完整。
   答案必須第一句就給結論（「是。」「否。」「尚未證實。」），不要鋪陳。
2. entities：只列文章中真的出現過的實體，不要臆測。
3. statistics_blocks：每個數字都要附 source 與 evidence_type。
4. faq：產生 3–6 題，問題要用使用者真的會問的講法。
5. 繁體中文、台灣用語。
6. 只輸出 JSON。"""

GEO_SCHEMA = {
    "type": "object",
    "properties": {
        "direct_answers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "answer": {"type": "string"},
                    "evidence": {"type": "string"},
                    "source": {"type": "string"},
                },
                "required": ["question", "answer", "evidence", "source"],
                "additionalProperties": False,
            },
        },
        "entities": {
            "type": "object",
            "properties": {
                "cve": {"type": "array", "items": {"type": "string"}},
                "vendors": {"type": "array", "items": {"type": "string"}},
                "products": {"type": "array", "items": {"type": "string"}},
                "malware": {"type": "array", "items": {"type": "string"}},
                "threat_actors": {"type": "array", "items": {"type": "string"}},
                "attack_techniques": {"type": "array", "items": {"type": "string"}},
                "organizations": {"type": "array", "items": {"type": "string"}},
            },
            "required": [
                "cve", "vendors", "products", "malware",
                "threat_actors", "attack_techniques", "organizations",
            ],
            "additionalProperties": False,
        },
        "statistics_blocks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "value": {"type": "string"},
                    "label": {"type": "string"},
                    "source": {"type": "string"},
                    "evidence_type": {"type": "string"},
                },
                "required": ["value", "label", "source", "evidence_type"],
                "additionalProperties": False,
            },
        },
        "faq": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"question": {"type": "string"}, "answer": {"type": "string"}},
                "required": ["question", "answer"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["direct_answers", "entities", "statistics_blocks", "faq"],
    "additionalProperties": False,
}


def build_geo_pack(
    provider: AIProvider,
    topic: Topic | None,
    title: str,
    body_md: str,
    evidence_pack: dict,
    model: str,
) -> tuple[dict, AIResult]:
    """topic 為 None 代表手動選題，沒有 Evidence Pack 可引用。"""
    evidence_block = (
        f"## Evidence Pack\n{evidence_pack}\n\n"
        if evidence_pack
        else "## 說明\n這篇沒有對應的事件證據。統計數字請只取自內文已寫明的部分。\n\n"
    )
    result = provider.generate(
        task="geo",
        model=model,
        system=GEO_SYSTEM,
        prompt=f"## 標題\n{title}\n\n{evidence_block}## 內文\n{body_md[:10000]}",
        max_tokens=8000,
        effort="medium",
        json_schema=GEO_SCHEMA,
    )

    fallback = {
        "direct_answers": [],
        "entities": {
            "cve": topic.cves if topic else [],
            "vendors": topic.vendors if topic else [],
            "products": topic.products if topic else [],
            "malware": [],
            "threat_actors": [],
            "attack_techniques": [],
            "organizations": [],
        },
        "statistics_blocks": [],
        "faq": [],
    }

    if result.refused:
        return fallback, result
    try:
        return result.json(), result
    except (ValueError, KeyError):
        return fallback, result


def score_geo(geo_pack: dict) -> int:
    """§19 GEO Score — 依 §17 的四個支柱評分。"""
    answers = geo_pack.get("direct_answers", [])
    entities = geo_pack.get("entities", {})
    stats = geo_pack.get("statistics_blocks", [])
    faq = geo_pack.get("faq", [])

    checks = {
        # 17.1 Direct Answer Block：至少 2 則，且四段結構完整
        "has_answers": len(answers) >= 2,
        "answers_complete": all(
            a.get("question") and a.get("answer") and a.get("evidence") and a.get("source")
            for a in answers
        )
        and bool(answers),
        "answer_leads_with_conclusion": any(
            a.get("answer", "").strip()[:4] in ("是。", "否。", "尚未", "是,", "否,")
            for a in answers
        ),
        # 17.2 Entity Layer
        "entities_extracted": sum(len(v) for v in entities.values() if isinstance(v, list)) >= 3,
        # 17.3 Statistics Blocks
        "has_statistics": len(stats) >= 1,
        "statistics_sourced": all(s.get("source") and s.get("evidence_type") for s in stats)
        and bool(stats),
        # 17.4 FAQ：3–6 題
        "faq_count": 3 <= len(faq) <= 6,
        "faq_answered": all(a.get("answer") for a in faq) and bool(faq),
    }
    return round(sum(checks.values()) / len(checks) * 100)


def score_evidence(evidence_pack: dict, claims: list[dict]) -> int:
    """§19 Evidence Score — 主張的佐證品質，低於 85 需人工審核。"""
    if not claims:
        # 沒有 claim 時，退回用 Evidence Pack 自身的 confidence
        return int(evidence_pack.get("confidence", 0))

    total = len(claims)
    avg_confidence = sum(c.get("confidence", 0) for c in claims) / total
    primary_ratio = sum(1 for c in claims if c.get("primary_source")) / total
    backed_ratio = sum(1 for c in claims if c.get("evidence_keys")) / total

    score = avg_confidence * 0.5 + primary_ratio * 100 * 0.25 + backed_ratio * 100 * 0.25

    # 有矛盾說法未處理 → 扣分
    if evidence_pack.get("conflicting_claims"):
        score -= 5
    return max(0, min(100, round(score)))


def score_freshness(article: Article, topic: Topic | None) -> int:
    """§19 Freshness Score — 事件發生到發稿的時間差。"""
    reference = topic.first_seen_at if topic else article.created_at
    if reference is None:
        return 50
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone.utc)

    hours = max(0.0, (utcnow() - reference).total_seconds() / 3600)
    if hours <= 6:
        return 100
    if hours <= 24:
        return 90
    if hours <= 72:
        return 75
    if hours <= 168:
        return 55
    return 30
