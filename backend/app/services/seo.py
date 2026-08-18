"""§16 SEO Engine + §18 Structured Data + §19 SEO Score。"""

from __future__ import annotations

import re
from datetime import timezone

from slugify import slugify

from ..ai import AIProvider, AIResult
from ..models import Article, BrandProfile, Topic
from .brand import brand_brief

SEO_SYSTEM = """你是資安內容的 SEO 專家。

規則：
- primary_keyword 用實際會被搜尋的詞（含 CVE 編號、產品名），不要用空泛詞。
- seo_title 上限 60 字元，meta_description 上限 155 字元。
- slug 用英文小寫加連字號，不要有中文。
- search_intent 只能是 informational / navigational / commercial / transactional 其中之一。
- external_links 只填權威來源（CISA、NVD、廠商公告）。
- 只輸出 JSON。

標題寫法：
- 用陳述句，不要用問句當標題。
- 具體優於空泛：有 CVE 編號、產品名、數字就放進去。
- 可以用冒號分隔主題與說明。
- 用主動語態的動詞。
- 不要用「震驚」「必看」「你不可不知」這類點擊誘餌。"""

SEO_SCHEMA = {
    "type": "object",
    "properties": {
        "primary_keyword": {"type": "string"},
        "secondary_keywords": {"type": "array", "items": {"type": "string"}},
        "seo_title": {"type": "string"},
        "meta_description": {"type": "string"},
        "slug": {"type": "string"},
        "search_intent": {"type": "string"},
        "image_alt": {"type": "string"},
        "internal_links": {"type": "array", "items": {"type": "string"}},
        "external_links": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "primary_keyword", "secondary_keywords", "seo_title", "meta_description",
        "slug", "search_intent", "image_alt", "internal_links", "external_links",
    ],
    "additionalProperties": False,
}


def build_seo_pack(
    provider: AIProvider,
    topic: Topic | None,
    title: str,
    body_md: str,
    model: str,
    keywords: list[str] | None = None,
    brand: BrandProfile | None = None,
) -> tuple[dict, AIResult]:
    """topic 為 None 代表手動選題 —— 沒有對應的情報事件，靠選題關鍵字。

    帶入品牌是為了讓 seo_title 跟內文語氣一致 —— 否則會出現內文很克制、
    標題卻很聳動的錯配。
    """
    if topic is not None:
        context = (
            f"## CVE\n{topic.cves}\n\n"
            f"## 廠商/產品\n{topic.vendors} / {topic.products}"
        )
        fallback_keyword = topic.cves[0] if topic.cves else title[:20]
        fallback_secondary = topic.vendors + topic.products
        fallback_desc = (topic.summary or title)[:155]
    else:
        context = f"## 目標關鍵字\n{', '.join(keywords or []) or '（未指定，請依內文判斷）'}"
        fallback_keyword = (keywords or [title[:20]])[0]
        fallback_secondary = list(keywords or [])[1:]
        fallback_desc = title[:155]

    brand_block = f"{brand_brief(brand)}\n\n" if brand else ""
    result = provider.generate(
        task="seo",
        model=model,
        system=SEO_SYSTEM,
        prompt=f"{brand_block}## 標題\n{title}\n\n{context}\n\n## 內文\n{body_md[:8000]}",
        max_tokens=4000,
        effort="medium",
        json_schema=SEO_SCHEMA,
    )

    fallback = {
        "primary_keyword": fallback_keyword,
        "secondary_keywords": fallback_secondary,
        "seo_title": title[:60],
        "meta_description": fallback_desc,
        "slug": slugify(fallback_keyword or title, max_length=80) or "article",
        "search_intent": "informational",
        "image_alt": title[:100],
        "internal_links": [],
        "external_links": [],
    }

    if result.refused:
        return fallback, result
    try:
        pack = result.json()
    except (ValueError, KeyError):
        return fallback, result

    # slug 一律重新正規化，避免模型回傳中文或空白
    pack["slug"] = slugify(pack.get("slug") or fallback["slug"], max_length=80) or fallback["slug"]
    return pack, result


def build_structured_data(article: Article, seo_pack: dict, site_name: str = "Cyber Intelligence") -> dict:
    """§18 JSON-LD。資安漏洞分析屬於 TechArticle。"""
    return {
        "@context": "https://schema.org",
        "@type": "TechArticle",
        "headline": seo_pack.get("seo_title") or article.title,
        "description": seo_pack.get("meta_description", ""),
        "datePublished": article.published_at.astimezone(timezone.utc).isoformat()
        if article.published_at
        else None,
        "dateModified": article.updated_at.astimezone(timezone.utc).isoformat()
        if article.updated_at
        else None,
        "author": {"@type": "Organization", "name": site_name},
        "publisher": {"@type": "Organization", "name": site_name},
        "about": (article.evidence_pack or {}).get("cves", []),
        "keywords": ", ".join(
            [seo_pack.get("primary_keyword", "")] + seo_pack.get("secondary_keywords", [])
        ),
    }


def score_seo(article: Article, seo_pack: dict) -> int:
    """§19 SEO Score — 對應 §16 的 SEO Checklist，逐項給分。"""
    checks = {
        "primary_keyword": bool(seo_pack.get("primary_keyword")),
        "seo_title": 10 <= len(seo_pack.get("seo_title", "")) <= 60,
        "meta_description": 50 <= len(seo_pack.get("meta_description", "")) <= 155,
        "slug": bool(re.fullmatch(r"[a-z0-9\-]+", seo_pack.get("slug", ""))),
        "h2_structure": article.body_md.count("\n## ") >= 5,
        "h3_structure": article.body_md.count("\n### ") >= 1,
        "internal_links": bool(seo_pack.get("internal_links")),
        "external_links": bool(seo_pack.get("external_links")),
        "image_alt": bool(seo_pack.get("image_alt")),
        "schema": bool(article.structured_data),
        "length": article.word_count >= 1500,
        "keywords": len(seo_pack.get("secondary_keywords", [])) >= 3,
    }
    return round(sum(checks.values()) / len(checks) * 100)
