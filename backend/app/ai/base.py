"""§29 AI API Architecture — Provider Adapter。

未來換模型不需要重寫整個系統：所有 service 只依賴 AIProvider 介面。
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class AIResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0
    model: str = ""
    provider: str = ""
    refused: bool = False
    refusal_category: str | None = None

    def json(self) -> dict:
        """把回應解析成 dict；模型偶爾會包 ```json 圍欄，這裡一併處理。

        先直接 loads —— 文章本身就可能含 ``` 程式碼區塊，
        無條件套用圍欄正則會抓到 JSON 中間的一段碎片，反而解析失敗。
        """
        text = self.text.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 真的被圍欄包住時，圍欄一定在頭尾，不在中間。
        if text.startswith("```"):
            stripped = re.sub(r"^```(?:json)?\s*", "", text)
            stripped = re.sub(r"\s*```$", "", stripped)
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                pass

        # 最後手段：取最外層的大括號區段，忽略前後的閒聊文字。
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])

        raise json.JSONDecodeError("回應中找不到 JSON 物件", text, 0)


@dataclass
class AIProvider(ABC):
    """所有 provider 的共同介面。"""

    name: str = "base"
    pricing: dict[str, tuple[float, float]] = field(default_factory=dict)

    @abstractmethod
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
        """執行一次生成。json_schema 有值時要求回傳符合 schema 的 JSON。"""

    def estimate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        in_rate, out_rate = self.pricing.get(model, (0.0, 0.0))
        return round(input_tokens / 1_000_000 * in_rate + output_tokens / 1_000_000 * out_rate, 6)
