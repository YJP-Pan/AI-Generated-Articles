"""品牌人格 —— Writer 的所有產出都要吃這份設定。

沒有品牌設定的 AI 文章都長一樣：正確、完整、沒有人格，讀者記不住是誰寫的。
這裡定義的是「我們是誰、寫給誰、怎麼講話」，而不是文章內容本身。

**刻意不給預設值。** 語氣、受眾、內容支柱都是品牌自己的判斷；系統先填好
會讓人直接沿用，最後產出的是範本的口吻而不是這個品牌的。
建議範本放在 `suggestions.py`，使用者要主動套用才會寫進資料。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import BrandProfile

def get_brand(db: Session) -> BrandProfile:
    """取得品牌設定。不存在就建立一列全空的 —— 不帶任何預設內容。"""
    brand = db.get(BrandProfile, 1)
    if brand is None:
        brand = BrandProfile(id=1)
        db.add(brand)
        db.commit()
    return brand


def audience_by_key(brand: BrandProfile, key: str | None) -> dict | None:
    if not key:
        return None
    return next((a for a in brand.audiences if a.get("key") == key), None)


def pillar_by_key(brand: BrandProfile, key: str | None) -> dict | None:
    if not key:
        return None
    return next((p for p in brand.pillars if p.get("key") == key), None)


def is_configured(brand: BrandProfile) -> bool:
    """要能產出有品牌感的內容，這四項缺一不可。"""
    return bool(
        brand.name.strip()
        and brand.positioning.strip()
        and brand.audiences
        and brand.pillars
    )


def missing_fields(brand: BrandProfile) -> list[str]:
    """還缺什麼。UI 直接顯示這個清單，比只說「未設定」有用。"""
    missing = []
    if not brand.name.strip():
        missing.append("品牌名稱")
    if not brand.positioning.strip():
        missing.append("品牌定位")
    if not brand.tone.strip():
        missing.append("語氣")
    if not brand.audiences:
        missing.append("目標讀者")
    if not brand.pillars:
        missing.append("內容支柱")
    return missing


def brand_brief(brand: BrandProfile, audience_key: str | None = None) -> str:
    """組出要塞進 Writer system prompt 的品牌說明。"""
    audience = audience_by_key(brand, audience_key)

    lines = ["## 品牌"]
    if brand.name:
        lines.append(f"名稱：{brand.name}")
    if brand.tagline:
        lines.append(f"一句話定位：{brand.tagline}")
    if brand.positioning:
        lines.append(f"定位：{brand.positioning}")
    if brand.expertise:
        lines.append(f"專業背景（憑什麼由我們來講）：{brand.expertise}")

    lines.append("\n## 目標讀者")
    if audience:
        lines.append(f"{audience['label']}：{audience.get('description', '')}")
        lines.append(f"深度要求：{audience.get('depth', '')}")
    else:
        lines.append("一般企業資安相關讀者。")

    if brand.tone:
        lines.append("\n## 語氣")
        lines.append(brand.tone)

    if brand.writing_dos:
        lines.append("\n## 一定要做")
        lines.append(brand.writing_dos)
    if brand.writing_donts:
        lines.append("\n## 絕對不要")
        lines.append(brand.writing_donts)
    if brand.cta:
        lines.append("\n## 文末行動呼籲")
        lines.append(brand.cta)

    return "\n".join(lines)
