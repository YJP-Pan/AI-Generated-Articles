"""§10–§12 Research Agent / Evidence Engine / Claim Validation。

Research Agent 不寫文章，產出只有 Evidence Pack。
關鍵設計：技術事實（CVSS / EPSS / KEV）直接取自資料庫，不交給 AI 猜；
AI 只負責整理敘事、標註 Evidence Type 與可信度。
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import AIProvider, AIResult
from ..models import Evidence, SourceItem, Topic

log = logging.getLogger(__name__)

RESEARCH_SYSTEM = """你是資安研究分析師，負責建立 Evidence Pack。你不寫文章。

規則：
1. 每一筆 evidence 都必須標註 evidence_type，只能是以下之一：
   FACT / OBSERVATION / SURVEY / FORECAST / MARKET_FORECAST /
   PREDICTION_MODEL / THREAT_INTELLIGENCE / VENDOR_CLAIM / EXPERT_OPINION
2. 分類原則：
   - CISA KEV 收錄 → FACT
   - EPSS 分數 → PREDICTION_MODEL
   - Mandiant 事件統計 → OBSERVATION
   - Gartner 問卷 → SURVEY
   - Gartner 未來預測 → FORECAST（絕不可寫成「現在已經…」）
   - 廠商自行宣稱 → VENDOR_CLAIM
3. 沒有來源支撐的內容，一律不要寫進 evidence。
4. 只有媒體轉述 → confidence 降低；一手來源 → confidence 提高。
5. conflicting_claims 要如實列出來源之間互相矛盾的說法。
6. 只輸出 JSON，不要有其他文字。"""

RESEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "timeline": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"date": {"type": "string"}, "event": {"type": "string"}},
                "required": ["date", "event"],
                "additionalProperties": False,
            },
        },
        "conflicting_claims": {"type": "array", "items": {"type": "string"}},
        "evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "evidence_key": {"type": "string"},
                    "publisher": {"type": "string"},
                    "report": {"type": "string"},
                    "metric": {"type": "string"},
                    "statement": {"type": "string"},
                    "evidence_type": {"type": "string"},
                    "confidence": {"type": "integer"},
                    "primary_source": {"type": "boolean"},
                    "source_url": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
                "required": [
                    "evidence_key", "publisher", "metric", "statement",
                    "evidence_type", "confidence", "primary_source", "source_url", "tags",
                ],
                "additionalProperties": False,
            },
        },
        "confidence": {"type": "integer"},
    },
    "required": ["summary", "timeline", "conflicting_claims", "evidence", "confidence"],
    "additionalProperties": False,
}

# §10 的 16 個研究項目，作為 prompt 的檢查清單
RESEARCH_CHECKLIST = """1. 發生了什麼事？
2. 一手來源是什麼？
3. 涉及哪些 CVE？
4. 誰受影響？
5. 是否已確認遭實際利用？
6. 是否已有修補？
7. EPSS 分數？
8. 是否列入 CISA KEV？
9. 相關威脅情報？
10. 有無 Gartner 研究可佐證產業趨勢？
11. 有無 Mandiant M-Trends 資料？
12. 有無 Verizon DBIR 資料？
13. 有無 ENISA 資料？
14. 歷史類似事件比較？
15. 來源之間有無矛盾說法？
16. 時間軸？"""


def build_evidence_pack(
    db: Session, provider: AIProvider, topic: Topic, model: str
) -> tuple[dict, AIResult]:
    """執行 Research Agent，回傳 (evidence_pack, ai_result)。"""
    items = db.scalars(select(SourceItem).where(SourceItem.topic_id == topic.id).limit(25)).all()

    sources_block = "\n".join(
        f"- [{i.source.name if i.source else '未知'}] {i.title}\n  {i.url}\n  {(i.summary or '')[:400]}"
        for i in items
    )

    # 技術事實由資料庫提供，不讓模型自行捏造
    technical_facts = {
        "cves": topic.cves,
        "cvss": topic.cvss,
        "epss": topic.epss,
        "in_cisa_kev": topic.in_kev,
        "exploitation_status": topic.exploitation_status,
        "vendors": topic.vendors,
        "products": topic.products,
    }

    prompt = f"""## 研究主題
{topic.title}

## 已驗證的技術事實（來自 CISA / NVD / EPSS，請直接採用，不要改動）
{technical_facts}

## 原始情報來源
{sources_block or "（本主題目前僅有標題層級的情報）"}

## 研究項目
{RESEARCH_CHECKLIST}

請依照 system prompt 的規則輸出 Evidence Pack JSON。"""

    result = provider.generate(
        task="research",
        model=model,
        system=RESEARCH_SYSTEM,
        prompt=prompt,
        max_tokens=16000,
        json_schema=RESEARCH_SCHEMA,
    )

    if result.refused:
        log.warning("Research 被安全分類器拒絕（%s），topic=%s", result.refusal_category, topic.id)
        return _fallback_pack(topic, technical_facts), result

    try:
        data = result.json()
    except (ValueError, KeyError) as exc:
        log.warning("Research 回應無法解析：%s", exc)
        return _fallback_pack(topic, technical_facts), result

    # 把 AI 整理出的 evidence 落到結構化資料表（§8）
    _persist_evidence(db, topic, data.get("evidence", []))
    # 技術事實也存成 evidence，確保 Claim 一定有一手來源可綁
    _persist_technical_evidence(db, topic)

    return {
        "topic": topic.title,
        "summary": data.get("summary", ""),
        "facts": technical_facts,
        "cves": topic.cves,
        "vendors": topic.vendors,
        "products": topic.products,
        "timeline": data.get("timeline", []),
        "exploitation_status": topic.exploitation_status,
        "patch_available": topic.patch_available,
        "technical_sources": [
            {"name": i.source.name if i.source else "", "url": i.url}
            for i in items
            if i.source and i.source.tier == 1
        ],
        "research_sources": [
            {"name": i.source.name if i.source else "", "url": i.url}
            for i in items
            if i.source and i.source.tier in (2, 3)
        ],
        "statistics": [e for e in data.get("evidence", []) if e.get("evidence_type") != "FACT"],
        "conflicting_claims": data.get("conflicting_claims", []),
        "confidence": data.get("confidence", 60),
    }, result


def _fallback_pack(topic: Topic, facts: dict) -> dict:
    """AI 不可用時，仍以資料庫既有技術事實組出最小可用 Evidence Pack。"""
    return {
        "topic": topic.title,
        "summary": topic.summary or topic.title,
        "facts": facts,
        "cves": topic.cves,
        "vendors": topic.vendors,
        "products": topic.products,
        "timeline": [],
        "exploitation_status": topic.exploitation_status,
        "patch_available": topic.patch_available,
        "technical_sources": [],
        "research_sources": [],
        "statistics": [],
        "conflicting_claims": [],
        "confidence": 40,
    }


def _persist_evidence(db: Session, topic: Topic, rows: list[dict]) -> None:
    existing = {
        e.evidence_key for e in db.scalars(select(Evidence).where(Evidence.topic_id == topic.id))
    }
    for row in rows:
        key = row.get("evidence_key")
        if not key or key in existing:
            continue
        db.add(
            Evidence(
                topic_id=topic.id,
                evidence_key=key[:64],
                publisher=(row.get("publisher") or "unknown")[:120],
                report=row.get("report") or None,
                metric=row.get("metric", ""),
                statement=row.get("statement"),
                evidence_type=row.get("evidence_type", "FACT"),
                confidence=int(row.get("confidence", 60)),
                primary_source=bool(row.get("primary_source")),
                tags=row.get("tags", []),
                source_url=row.get("source_url"),
            )
        )
        existing.add(key)
    db.commit()


def _persist_technical_evidence(db: Session, topic: Topic) -> None:
    """CISA KEV / EPSS 這類機器可讀事實，直接建立為高可信度 Evidence。"""
    rows: list[Evidence] = []
    if topic.in_kev and topic.cves:
        rows.append(
            Evidence(
                topic_id=topic.id,
                evidence_key=f"CISA-KEV-{topic.id}",
                publisher="CISA",
                report="Known Exploited Vulnerabilities Catalog",
                metric=f"{topic.cves[0]} 已列入 CISA KEV",
                statement="CISA 已將此漏洞收錄於 Known Exploited Vulnerabilities Catalog。",
                evidence_type="FACT",
                confidence=100,
                primary_source=True,
                tags=["kev", "exploitation"],
                source_url="https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
            )
        )
    if topic.epss is not None and topic.cves:
        rows.append(
            Evidence(
                topic_id=topic.id,
                evidence_key=f"EPSS-{topic.id}",
                publisher="FIRST",
                report="EPSS",
                metric=f"{topic.cves[0]} EPSS 分數",
                value=topic.epss,
                unit="probability",
                statement=f"EPSS 模型預測未來 30 天內遭利用機率為 {topic.epss:.1%}。",
                evidence_type="PREDICTION_MODEL",
                confidence=85,
                primary_source=True,
                tags=["epss", "prediction"],
                source_url="https://www.first.org/epss/",
            )
        )

    existing = {
        e.evidence_key for e in db.scalars(select(Evidence).where(Evidence.topic_id == topic.id))
    }
    for row in rows:
        if row.evidence_key not in existing:
            db.add(row)
    db.commit()


# --------------------------------------------------------------------------- #
# §12 Claim Validation
# --------------------------------------------------------------------------- #

FACT_CHECK_SYSTEM = """你是事實查核員。從文章中抽出所有「事實性主張」，並綁定 Evidence。

規則：
- 沒有 evidence 支撐的主張，confidence 設為 0，evidence_keys 留空。
- 只有媒體轉述 → confidence 上限 70。
- 一手來源（CISA / NVD / 廠商公告）→ confidence 可到 100。
- 只輸出 JSON。"""

FACT_CHECK_SCHEMA = {
    "type": "object",
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "claim_id": {"type": "string"},
                    "claim": {"type": "string"},
                    "evidence_keys": {"type": "array", "items": {"type": "string"}},
                    "confidence": {"type": "integer"},
                    "primary_source": {"type": "boolean"},
                },
                "required": ["claim_id", "claim", "evidence_keys", "confidence", "primary_source"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["claims"],
    "additionalProperties": False,
}


def validate_claims(
    db: Session, provider: AIProvider, topic: Topic, body_md: str, model: str
) -> tuple[list[dict], AIResult]:
    evidence = db.scalars(select(Evidence).where(Evidence.topic_id == topic.id)).all()
    evidence_block = "\n".join(
        f"- {e.evidence_key} | {e.publisher} | {e.evidence_type} | {e.metric} | 一手來源={e.primary_source}"
        for e in evidence
    )

    result = provider.generate(
        task="fact_check",
        model=model,
        system=FACT_CHECK_SYSTEM,
        prompt=f"## 可用的 Evidence\n{evidence_block or '（無）'}\n\n## 文章內容\n{body_md[:12000]}",
        max_tokens=8000,
        effort="medium",
        json_schema=FACT_CHECK_SCHEMA,
    )

    if result.refused:
        return [], result
    try:
        return result.json().get("claims", []), result
    except (ValueError, KeyError):
        return [], result
