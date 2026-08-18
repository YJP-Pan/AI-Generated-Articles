"""Sources / Publishing Channels / AI Settings 的設定 API。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..ai import reset_provider
from ..config import get_settings
from ..db import get_db
from ..models import AppSetting, PublishingChannel, Source, SourceItem
from ..schemas import (
    AISettings,
    PublishingChannelOut,
    PublishingChannelUpdate,
    SourceOut,
    SourceUpdate,
)

router = APIRouter(prefix="/api", tags=["config"])

AI_SETTINGS_KEY = "ai_settings"


# --- Sources ---------------------------------------------------------------- #

def _sources_with_health(db: Session) -> list[SourceOut]:
    from ..services.collector import source_health

    counts = dict(
        db.execute(
            select(SourceItem.source_id, func.count()).group_by(SourceItem.source_id)
        ).all()
    )
    rows = []
    for source in db.scalars(select(Source).order_by(Source.tier, Source.name)):
        count = counts.get(source.id, 0)
        health, message = source_health(source, count)
        out = SourceOut.model_validate(source)
        out.health, out.health_message, out.item_count = health, message, count
        rows.append(out)
    return rows


@router.get("/sources", response_model=list[SourceOut])
def list_sources(db: Session = Depends(get_db)):
    return _sources_with_health(db)


@router.patch("/sources/{source_id}", response_model=SourceOut)
def update_source(source_id: int, payload: SourceUpdate, db: Session = Depends(get_db)):
    source = db.get(Source, source_id)
    if source is None:
        raise HTTPException(404, "找不到此來源")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(source, key, value)
    db.commit()
    return source


# --- Publishing Channels ---------------------------------------------------- #

@router.get("/channels", response_model=list[PublishingChannelOut])
def list_channels(db: Session = Depends(get_db)):
    return db.scalars(select(PublishingChannel).order_by(PublishingChannel.id)).all()


@router.patch("/channels/{channel}", response_model=PublishingChannelOut)
def update_channel(channel: str, payload: PublishingChannelUpdate, db: Session = Depends(get_db)):
    row = db.scalar(select(PublishingChannel).where(PublishingChannel.channel == channel))
    if row is None:
        raise HTTPException(404, "找不到此渠道")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, value)
    db.commit()
    return row


# --- AI Settings ------------------------------------------------------------ #

def _load_ai_settings(db: Session) -> AISettings:
    settings = get_settings()
    row = db.get(AppSetting, AI_SETTINGS_KEY)
    data = dict(row.value) if row else {}

    from ..ai import get_provider
    from ..ai.catalogue import PROVIDER_LABELS, models_for
    from ..services.ai_settings import sanitize_models

    # provider 由 .env 決定（金鑰在那裡），DB 存的模型名要能對得上才顯示。
    active = get_provider().name
    data = sanitize_models(data, active)

    return AISettings(
        provider=active,
        research_model=data["research_model"],
        writer_model=data["writer_model"],
        fact_check_model=data["fact_check_model"],
        web_search=data.get("web_search", True),
        research_depth=data.get("research_depth", "standard"),
        maximum_sources=data.get("maximum_sources", 25),
        minimum_primary_sources=data.get("minimum_primary_sources", 2),
        max_cost_per_job=data.get("max_cost_per_job", 5.0),
        daily_budget=data.get("daily_budget", 20.0),
        monthly_budget=data.get("monthly_budget", 300.0),
        has_api_key=bool(settings.api_key_for_provider),
        active_provider=active,
        active_provider_label=PROVIDER_LABELS.get(active, active),
        available_models=models_for(active),
    )


@router.get("/settings/ai", response_model=AISettings)
def get_ai_settings(db: Session = Depends(get_db)):
    return _load_ai_settings(db)


@router.put("/settings/ai", response_model=AISettings)
def update_ai_settings(payload: AISettings, db: Session = Depends(get_db)):
    row = db.get(AppSetting, AI_SETTINGS_KEY)
    if row is None:
        row = AppSetting(key=AI_SETTINGS_KEY, value={})
        db.add(row)

    # 唯讀的衍生欄位不寫回設定。provider 也是唯讀 —— 它跟著 .env 的金鑰走，
    # 從前端改 provider 只會造出一個沒有金鑰可用的狀態。
    row.value = payload.model_dump(
        exclude={"has_api_key", "active_provider", "active_provider_label",
                 "available_models", "provider"}
    )
    db.commit()
    reset_provider()
    return _load_ai_settings(db)
