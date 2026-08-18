"""建議範本 —— 只在使用者主動要求時套用，不會自動寫進資料。

這些是起手式參考，不是預設值。品牌語氣、受眾、內容支柱都是品牌自己的判斷；
系統預先填好會讓人直接沿用，最後產出的內容其實是範本的口吻，不是這個品牌的。

情報來源與排程同理：先給目錄，讓使用者挑，而不是替他決定要追蹤誰、多久跑一次。
"""

from __future__ import annotations

# --- 受眾範本 --------------------------------------------------------------- #

AUDIENCE_TEMPLATES = [
    {
        "key": "decision-maker",
        "label": "企業資安決策者",
        "description": "CISO、資安主管、IT 主管。已有技術基礎，真正要解的是風險排序、預算說服與合規交代。",
        "depth": "技術細節點到為止，重點放在風險評估、影響範圍、要不要投資、怎麼跟老闆解釋。",
        "channels": ["blog", "linkedin"],
    },
    {
        "key": "executive",
        "label": "企業主與管理層",
        "description": "非技術背景的老闆與部門主管。關心的是這件事會不會讓公司停擺、賠錢、上新聞。",
        "depth": "不用術語，用得到的一定要解釋。把技術問題翻成營運與商業影響，給明確的下一步。",
        "channels": ["facebook", "blog"],
    },
    {
        "key": "practitioner",
        "label": "資安從業人員",
        "description": "工程師、SOC 分析師、滲透測試。要的是可以直接拿去用的東西。",
        "depth": "可以深入攻擊手法、IOC、偵測規則、設定範例。不要花篇幅解釋基本名詞。",
        "channels": ["blog", "linkedin"],
    },
    {
        "key": "sme-owner",
        "label": "中小企業經營者",
        "description": "沒有專職資安人員，預算有限，需要投入產出比明確的建議。",
        "depth": "以「花多少錢、擋掉什麼風險」為主軸。避免需要專職人力才做得到的方案。",
        "channels": ["facebook", "blog"],
    },
    {
        "key": "developer",
        "label": "開發者",
        "description": "後端／全端工程師。資安是他們工作的一部分，但不是本業。",
        "depth": "可以直接給程式碼與設定。連到框架與函式庫的實際用法。",
        "channels": ["blog"],
    },
]

# --- 內容支柱範本 ----------------------------------------------------------- #

PILLAR_TEMPLATES = [
    {"key": "threat-landscape", "label": "威脅態勢解讀", "description": "重大事件與趨勢的解讀，回答「這對我們代表什麼」。"},
    {"key": "practical-defense", "label": "實務防禦作法", "description": "可以照著做的強化步驟、設定、檢查清單。"},
    {"key": "governance", "label": "治理與合規", "description": "資安治理、法規遵循、稽核準備、風險管理框架。"},
    {"key": "ai-security", "label": "AI 安全", "description": "AI 導入帶來的新風險，以及如何用 AI 強化防禦。"},
    {"key": "tooling", "label": "工具與選型", "description": "產品比較、選型準則、導入經驗與踩過的坑。"},
    {"key": "incident-response", "label": "事件應變", "description": "事件處理流程、演練、實際案例復盤。"},
    {"key": "career", "label": "職涯與團隊", "description": "資安人才培育、團隊組建、證照與學習路徑。"},
]

# --- 語氣範本 --------------------------------------------------------------- #

TONE_TEMPLATES = [
    {
        "key": "practitioner-peer",
        "label": "資深同事",
        "tone": "專業但不端架子。像一個有實戰經驗的資深同事在解釋，不是顧問在做簡報。\n講重點，不鋪陳。有把握的事就直說，沒把握的明講不確定。",
        "writing_dos": "先講結論再講理由。\n每個建議都要具體到讀者知道明天要做什麼。\n承認限制與不確定性，那是可信度的來源。",
        "writing_donts": "不要用「駭客猖獗」「資安大浩劫」這種聳動標題。\n不要在沒有證據的情況下推測攻擊者身分或動機。\n不要把文章寫成產品業配。",
    },
    {
        "key": "analyst",
        "label": "研究分析",
        "tone": "冷靜、以證據為主。每個判斷都說明依據與信心水準。\n語氣中性，不帶情緒，讓數據和事實說話。",
        "writing_dos": "區分「已證實」「推測」「尚無資料」三種狀態。\n引用時標明來源與時間點。\n用資料佐證每個判斷。",
        "writing_donts": "不要用形容詞取代數據。\n不要把單一事件推論成普遍趨勢。",
    },
    {
        "key": "educator",
        "label": "教學引導",
        "tone": "耐心、循序漸進。假設讀者聰明但沒有背景知識。\n用具體的比喻解釋抽象概念，但比喻不能扭曲事實。",
        "writing_dos": "第一次出現的術語一定解釋。\n多用實例與情境。\n每個段落結束時讓讀者知道自己學到什麼。",
        "writing_donts": "不要因為要簡化就講錯。\n不要假設讀者知道業界慣用縮寫。",
    },
]

# --- 排程範本 --------------------------------------------------------------- #

JOB_TEMPLATES = [
    {
        "key": "trend-monitor",
        "label": "自動找熱門消息",
        "description": (
            "定期去所有已啟用的來源抓最新消息，做去重、分群與熱度計分，"
            "把值得寫的事件推到選題庫。不呼叫 AI，成本極低。"
        ),
        "config": {
            "name": "自動找熱門消息",
            "job_type": "monitor",
            "schedule_type": "interval",
            "interval_value": 2,
            "interval_unit": "hours",
            "lookback_hours": 12,
        },
        # 使用者可自訂週期，這裡只是預設值
        "customizable": ["interval_value", "interval_unit", "lookback_hours"],
    },
]

# 產文與發布刻意不提供排程範本 —— 目前的做法是「自動找題、人工決定寫哪篇」。
# 要改成自動產文，在自動化頁自己建一個 job_type=article 的任務即可。

# --- 發布渠道範本 ----------------------------------------------------------- #

CHANNEL_TEMPLATES = [
    {"channel": "blog", "display_name": "網站", "default_schedule": "08:30",
     "note": "Canonical Content · SEO 流量來源 · 產出可直接發布的 HTML（含 meta 與 JSON-LD）"},
]
