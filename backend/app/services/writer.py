"""§13–§15 AI Writer / Master Article。

Research 與 Writer 分離：時事文只能使用 Evidence Pack 裡的內容。
手動選題沒有對應事件，靠品牌自身的專業與通用實務知識。

品牌人格是必要輸入，不是裝飾。沒有品牌設定的 AI 文章都長一樣：
正確、完整、沒有人格，讀者記不住是誰寫的。
"""

from __future__ import annotations

import logging

from ..ai import AIProvider, AIResult
from ..models import BrandProfile, Idea, Topic
from .brand import brand_brief

log = logging.getLogger(__name__)

BASE_RULES = """寫作規則：
1. 只寫你有把握的內容。不確定的地方明講「尚未證實」「來源說法不一」，不要含糊帶過。
2. 長度 1,500–3,000 字（中文字數）。
3. 繁體中文、台灣用語（「軟體」不是「軟件」、「網路」不是「網絡」、「品質」不是「質量」）。
4. H1 由 title 欄位提供，body_md 從 H2 開始。
5. 不要寫成產品業配。品牌的可信度來自有用，不來自自誇。

只輸出 JSON。"""

# 不同文章類型的骨架差很多。用同一個結構寫教學文會很怪。
#
# 時事類的骨架刻意把「該做什麼」放在技術細節之前：多數讀者只需要知道
# 要不要動作，不該逼他們捲過整條攻擊鏈才看到結論。想深入的人再往下讀。
STRUCTURES = {
    "news": """## 重點摘要
第一句就講最重要的事實，不要鋪陳。

## 影響範圍
誰受影響、多少、怎麼判斷自己有沒有中。有數字就給數字。

## 該做什麼
分層給：立即動作 / 部署層面 / 長期改善。

## 技術細節
## 更廣的意義
這件事反映了什麼系統性問題，不只是單一事件。

## 資料來源""",
    "analysis": """## 重點摘要
第一句就講結論。三到五句講完「發生什麼事、影響誰、要不要動作」。

## 為什麼這件事值得注意
把單一事件連到更大的問題，不要只複述新聞。

## 該做什麼
分層給建議：立即動作 / 部署層面 / 偵測與監控。
放在技術細節前面 —— 只想知道要不要動作的讀者不該被迫讀完攻擊鏈。

## 技術細節
逐步說明，讓讀者跟得上推導過程。有程式碼、設定、封包結構就放出來。

## 威脅評估
CVSS / EPSS / CISA KEV / 實際利用狀態。用數字，不要用形容詞。

## 我們觀測到什麼
自有數據能講的部分。沒有就跳過這節，不要硬掰。

## 結論
重申最重要的一兩個行動，不要總結全文。

## 時間軸
事件與揭露的時間序，獨立成節。

## 資料來源""",
    "howto": """## 這篇解決什麼問題
## 開始之前（前提條件與風險）
## 步驟（每步都要具體到可以照做）
## 怎麼確認做對了
## 常見錯誤
## 進階作法
## 常見問題""",
    "opinion": """## 核心主張
## 為什麼現在要談這件事
## 一般的作法為什麼不夠
## 我們的主張與理由
## 可能的反駁與回應
## 實務上怎麼開始""",
    "case-study": """## 情境背景
## 遇到的問題
## 考慮過的選項
## 最後怎麼做
## 結果與數字
## 學到什麼
## 你可以怎麼套用""",
    "comparison": """## 這篇要比什麼、給誰看
## 評比標準（先講清楚才有意義）
## 逐項比較
## 各自適合的情境
## 選型建議
## 常見問題""",
    "checklist": """## 這份清單的用途與範圍
## 檢查項目（分組，每項附「為什麼」與「怎麼確認」）
## 優先順序建議
## 做完之後
## 常見問題""",
}

EVIDENCE_RULES = """6. 只能使用 Evidence Pack 提供的事實。Evidence Pack 沒有的事實，一律不要寫。
7. 每個重要主張後面用 [EVIDENCE:evidence_key] 標註依據，例如 [EVIDENCE:CISA-KEV-12]。
8. FORECAST 類型的資料必須寫成預測語氣（「Gartner 預測 2028 年將…」），
   絕不可寫成既成事實（「目前已有…」）。"""

# 手動選題沒有對應的情報事件，也就沒有 Evidence Pack 可以綁。
# 這時不能套用「只准寫 Evidence Pack 裡的事實」，否則模型會無事可寫。
NO_EVIDENCE_RULES = """6. 這篇沒有附帶的證據包，所以只講你有把握的通用事實。
7. 需要引用具體數字時，說清楚出處與時間點；沒把握的數字寧可不寫。
8. 不要編造 CVE 編號、廠商公告或觀測數據。"""

WRITER_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "tldr": {"type": "string"},
        "body_md": {"type": "string"},
    },
    "required": ["title", "tldr", "body_md"],
    "additionalProperties": False,
}


def write_master_article(
    provider: AIProvider,
    brand: BrandProfile,
    *,
    idea: Idea | None = None,
    topic: Topic | None = None,
    evidence_pack: dict | None = None,
    model: str,
    language: str = "zh-TW",
    content_type: str = "analysis",
    audience: str | None = None,
) -> tuple[dict, AIResult]:
    """§14 一個題目只寫一次完整文章，之後由 Channel Transformer 改寫。"""
    has_evidence = evidence_pack is not None
    structure = STRUCTURES.get(content_type, STRUCTURES["analysis"])
    rules = BASE_RULES.replace(
        "只輸出 JSON。",
        (EVIDENCE_RULES if has_evidence else NO_EVIDENCE_RULES) + "\n\n只輸出 JSON。",
    )

    system = f"""你是這個品牌的資深主筆，為指定讀者撰寫繁體中文文章。

{brand_brief(brand, audience)}

{rules}

## 這篇文章的結構
{structure}"""

    title = idea.title if idea else (topic.title if topic else "")
    angle = (idea.angle if idea else "") or ""

    sections = [f"## 題目\n{title}"]
    if angle:
        sections.append(f"## 切入角度（這篇跟別人不一樣的地方，務必體現出來）\n{angle}")
    if idea and idea.rationale:
        sections.append(f"## 為什麼寫這題\n{idea.rationale}")
    if idea and idea.keywords:
        sections.append(f"## 目標關鍵字\n{', '.join(idea.keywords)}")
    if evidence_pack:
        sections.append(f"## Evidence Pack（唯一可用的事實來源）\n{evidence_pack}")
        keys = [e.get("evidence_key") for e in evidence_pack.get("statistics", [])]
        sections.append(f"## 可引用的 Evidence Key\n{keys}")
    sections.append(f"## 語言\n{language}")
    sections.append("請依照結構撰寫文章，輸出 JSON。")

    result = provider.generate(
        task="writer",
        model=model,
        system=system,
        prompt="\n\n".join(sections),
        max_tokens=32000,  # 3,000 中文字 + JSON 包裝需要充足空間
        effort="high",
        json_schema=WRITER_SCHEMA,
    )

    if result.refused:
        log.warning("Writer 被安全分類器拒絕（%s）：%s", result.refusal_category, title[:60])
        return {
            "title": title,
            "tldr": "（本題因內容政策限制未能生成，請人工撰寫。）",
            "body_md": "## 說明\n\n此題目的自動生成遭安全分類器拒絕，需要人工處理。",
        }, result

    try:
        return result.json(), result
    except (ValueError, KeyError) as exc:
        log.warning("Writer 回應無法解析：%s", exc)
        return {"title": title, "tldr": "", "body_md": result.text}, result


def count_words(text: str) -> int:
    """中文以字元計、英文以單字計，取兩者相加的近似值。"""
    chinese = sum(1 for ch in text if "一" <= ch <= "鿿")
    english = len([w for w in text.split() if w.isascii() and w.isalpha()])
    return chinese + english
