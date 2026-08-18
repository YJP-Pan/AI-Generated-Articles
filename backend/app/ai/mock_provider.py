"""Mock provider — 沒有 API 金鑰時的 fallback。

用途是讓整條 pipeline（Research → Evidence → Writer → SEO → GEO → Channel）
在沒有金鑰的環境也能完整跑通並產出可檢視的資料，而不是中途噴錯。
輸出是樣板文字，不是真實研究結果。
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from .base import AIProvider, AIResult


@dataclass
class MockProvider(AIProvider):
    name: str = "mock"

    def generate(
        self,
        *,
        task: str,
        model: str,
        system: str,
        prompt: str,
        max_tokens: int = 16000,
        effort: str = "high",
        json_schema: dict | None = None,
    ) -> AIResult:
        text = json.dumps(_MOCKS.get(task, {}), ensure_ascii=False) if json_schema else _MOCK_BODY
        return AIResult(
            text=text,
            input_tokens=len(prompt) // 4,
            output_tokens=len(text) // 4,
            cost=0.0,
            model=f"mock:{model}",
            provider=self.name,
        )


_MOCK_BODY = """## TL;DR

這是 Mock Provider 產出的樣板內容。設定 `ANTHROPIC_API_KEY` 後即會改由真實模型生成。

## 發生了什麼事

（待真實模型生成）

## 影響範圍

（待真實模型生成）

## 企業建議

1. 確認資產清單中是否存在受影響版本
2. 依廠商公告套用修補
3. 檢視對外暴露面與存取紀錄
"""

_MOCKS: dict[str, dict] = {
    "idea": {
        "title": "（Mock）選題",
        "angle": "Mock provider 產出的樣板角度。",
        "rationale": "設定 ANTHROPIC_API_KEY 後改由真實模型生成。",
        "content_type": "howto",
        "audience": "decision-maker",
        "pillar": "practical-defense",
        "priority": 50,
        "keywords": ["資安"],
        "ideas": [
            {
                "title": f"（Mock）選題 {i}",
                "angle": "Mock provider 產出的樣板角度。",
                "rationale": "設定 API 金鑰後改由真實模型生成。",
                "content_type": "howto",
                "audience": "decision-maker",
                "pillar": "practical-defense",
                "priority": 50,
                "keywords": ["資安"],
            }
            for i in range(1, 4)
        ],
    },
    "research": {
        "summary": "Mock research summary。",
        "timeline": [],
        "conflicting_claims": [],
        "evidence": [],
        "confidence": 60,
    },
    "fact_check": {"claims": []},
    "writer": {
        "title": "（Mock）資安事件分析",
        "tldr": "這是 Mock Provider 產出的摘要。",
        "body_md": _MOCK_BODY,
    },
    "seo": {
        "primary_keyword": "資安漏洞",
        "secondary_keywords": ["CVE", "修補"],
        "seo_title": "（Mock）資安事件分析",
        "meta_description": "Mock meta description。",
        "slug": "mock-security-analysis",
        "search_intent": "informational",
        "image_alt": "資安事件示意圖",
        "internal_links": [],
        "external_links": [],
    },
    "geo": {
        "direct_answers": [],
        "entities": {"cve": [], "vendors": [], "products": []},
        "statistics_blocks": [],
        "faq": [],
    },
    "channel": {
        "linkedin": "（Mock）LinkedIn 版本內容。",
        "facebook": "（Mock）Facebook 版本內容。",
        "instagram": {"caption": "（Mock）IG caption。", "hashtags": ["#資安"], "slides": []},
    },
}
