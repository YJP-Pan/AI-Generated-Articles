"""DeepSeek provider（OpenAI 相容介面）。

跟 Anthropic 那顆有三個真實差異，不是換個網址就能用：

1. 不支援 json_schema
   response_format 只吃 {"type": "json_object"}，傳 json_schema 會直接 400
   （實測："This response_format type is unavailable now"）。
   本檔用「把 schema 塞進 system prompt + json_object + 驗證 + 失敗重試一次」補上。

2. reasoning token 算在 max_tokens 裡
   實測 max_tokens=300 時，300 個 token 全被思考吃掉，content 是空字串、
   finish_reason='length'。所以短任務也不能給小額度，見 MIN_MAX_TOKENS。

3. 計價分 cache 命中與否，差 30 倍
   API 直接回報 prompt_cache_hit_tokens / prompt_cache_miss_tokens，
   所以成本要分開算，不能只用單一 input 費率。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

import httpx

from .base import AIProvider, AIResult

log = logging.getLogger(__name__)

API_BASE = "https://api.deepseek.com"

# 每百萬 token 美元價，取自 https://api-docs.deepseek.com/quick_start/pricing
# (input_cache_hit, input_cache_miss, output)
#
# DeepSeek 另有離峰折扣（約半價）。這裡一律用尖峰價估算 —— 成本控制寧可高估，
# 低估會讓 §28 的預算上限形同虛設。實際帳單只會比這裡少。
PRICING = {
    "deepseek-v4-pro": (0.044, 1.32, 3.96),
    "deepseek-v4-flash": (0.014, 0.44, 1.32),
}

# 思考會吃掉 max_tokens，額度太小會拿到空回應。低於這個數字一律拉高。
MIN_MAX_TOKENS = 4000

# DeepSeek 會驗證 reasoning_effort，給了範圍外的值直接 400。
# 各 service 傳的 effort 是照 Anthropic 的語彙寫的，兩邊不保證永遠一致 ——
# 對不上就退回 high，不要讓一篇文章寫到一半掛在參數驗證上。
VALID_EFFORT = {"none", "minimal", "low", "medium", "high", "xhigh", "max"}
DEFAULT_EFFORT = "high"


@dataclass
class DeepSeekProvider(AIProvider):
    name: str = "deepseek"
    api_key: str = ""
    base_url: str = API_BASE
    timeout: float = 600.0
    # 給 base.estimate_cost() 用的 (input, output)，取 cache miss 價。
    # generate() 內部走 _cost()，會再細分 cache 命中。
    pricing: dict = field(default_factory=lambda: {m: (p[1], p[2]) for m, p in PRICING.items()})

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
        max_tokens = max(max_tokens, MIN_MAX_TOKENS)

        if effort not in VALID_EFFORT:
            log.warning("DeepSeek 不認得 effort=%r，改用 %s。", effort, DEFAULT_EFFORT)
            effort = DEFAULT_EFFORT

        if json_schema is not None:
            system = f"{system}\n\n{_schema_instruction(json_schema)}"

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ]
        result = self._call(model, messages, max_tokens, effort, json_mode=json_schema is not None)

        # json_object 不保證符合我們要的 schema，缺鍵就帶著錯誤訊息重試一次。
        if json_schema is not None:
            problem = _schema_problem(result.text, json_schema)
            if problem:
                log.warning("DeepSeek(%s) JSON 不符 schema：%s；重試一次。", task, problem)
                retry = self._call(
                    model,
                    messages
                    + [
                        {"role": "assistant", "content": result.text},
                        {"role": "user", "content": f"上一則回應不符合格式要求：{problem}。"
                                                    f"請只輸出修正後的完整 JSON，不要任何說明文字。"},
                    ],
                    max_tokens,
                    effort,
                    json_mode=True,
                )
                # 重試也是要付錢的，累加上去而不是覆蓋。
                retry.input_tokens += result.input_tokens
                retry.output_tokens += result.output_tokens
                retry.cost = round(retry.cost + result.cost, 6)
                result = retry

        return result

    def _call(
        self,
        model: str,
        messages: list[dict],
        max_tokens: int,
        effort: str,
        *,
        json_mode: bool,
    ) -> AIResult:
        body: dict = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "reasoning_effort": effort,
            # 長文一律 streaming，避免 HTTP timeout。
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        text_parts: list[str] = []
        usage: dict = {}
        finish: str | None = None

        with httpx.Client(timeout=self.timeout) as client:
            with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
            ) as response:
                if response.status_code != 200:
                    response.read()
                    raise RuntimeError(f"DeepSeek API {response.status_code}: {response.text[:400]}")

                for line in response.iter_lines():
                    if not line.startswith("data: "):
                        continue
                    payload = line[6:]
                    if payload.strip() == "[DONE]":
                        break
                    try:
                        chunk = json.loads(payload)
                    except json.JSONDecodeError:
                        continue

                    if chunk.get("usage"):
                        usage = chunk["usage"]
                    for choice in chunk.get("choices") or []:
                        # reasoning_content 是思考過程，絕對不能混進文章內容。
                        piece = (choice.get("delta") or {}).get("content")
                        if piece:
                            text_parts.append(piece)
                        if choice.get("finish_reason"):
                            finish = choice["finish_reason"]

        text = "".join(text_parts)

        hit = usage.get("prompt_cache_hit_tokens", 0)
        miss = usage.get("prompt_cache_miss_tokens", usage.get("prompt_tokens", 0))
        output = usage.get("completion_tokens", 0)

        if finish == "length":
            log.warning(
                "DeepSeek 回應被 max_tokens=%s 截斷（思考用掉 %s）。",
                max_tokens,
                (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", "?"),
            )

        return AIResult(
            text=text,
            input_tokens=hit + miss,
            output_tokens=output,
            cost=self._cost(model, hit, miss, output),
            model=model,
            provider=self.name,
            # DeepSeek 沒有 refusal 這個 stop_reason，拒答會直接寫在內容裡。
            refused=False,
        )

    def _cost(self, model: str, hit: int, miss: int, output: int) -> float:
        hit_rate, miss_rate, out_rate = PRICING.get(model, (0.0, 0.0, 0.0))
        return round(
            hit / 1_000_000 * hit_rate
            + miss / 1_000_000 * miss_rate
            + output / 1_000_000 * out_rate,
            6,
        )


def _schema_instruction(schema: dict) -> str:
    """沒有原生 json_schema，只能把約束寫進 prompt。"""
    return (
        "你必須只輸出一個 JSON 物件，不要 markdown 圍欄、不要任何說明文字。\n"
        "輸出必須符合以下 JSON Schema：\n"
        f"{json.dumps(schema, ensure_ascii=False, indent=2)}"
    )


def _schema_problem(text: str, schema: dict) -> str | None:
    """回傳不符之處的描述；符合就回 None。

    只驗頂層必填欄位 —— 這是 json_object 模式實際會出的錯，
    不為了完整實作 JSON Schema 而多拉一個依賴。
    """
    try:
        data = AIResult(text=text).json()
    except json.JSONDecodeError as exc:
        return f"不是合法 JSON（{exc.msg}）"

    if not isinstance(data, dict):
        return "頂層必須是 JSON 物件"

    missing = [k for k in schema.get("required", []) if k not in data]
    if missing:
        return f"缺少必填欄位 {', '.join(missing)}"
    return None
