"""設定目錄與建議範本。

系統不會自動建立任何東西 —— 這些端點提供「可以加什麼」的清單，
由使用者主動選擇後才寫入資料庫。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ChannelContent, PublishingChannel, ScheduledJob, Source, SourceItem, utcnow
from ..schemas import PublishingChannelOut, ScheduledJobOut, SourceOut
from ..services import brand as brand_service
from ..services import collector, suggestions

router = APIRouter(prefix="/api/setup", tags=["setup"])


class NamesIn(BaseModel):
    names: list[str]


class SetupStatus(BaseModel):
    brand_configured: bool
    brand_missing: list[str]
    source_count: int
    channel_count: int
    job_count: int
    idea_count: int


@router.get("/status", response_model=SetupStatus)
def setup_status(db: Session = Depends(get_db)):
    """引導用：告訴前端還有哪些東西沒設定。"""
    from ..models import Idea

    brand = brand_service.get_brand(db)
    return SetupStatus(
        brand_configured=brand_service.is_configured(brand),
        brand_missing=brand_service.missing_fields(brand),
        source_count=len(db.scalars(select(Source)).all()),
        channel_count=len(db.scalars(select(PublishingChannel)).all()),
        job_count=len(db.scalars(select(ScheduledJob)).all()),
        idea_count=len(db.scalars(select(Idea)).all()),
    )


# --- 建議範本（唯讀，要主動套用才會寫入）------------------------------------ #

@router.get("/suggestions")
def get_suggestions():
    return {
        "audiences": suggestions.AUDIENCE_TEMPLATES,
        "pillars": suggestions.PILLAR_TEMPLATES,
        "tones": suggestions.TONE_TEMPLATES,
        "jobs": suggestions.JOB_TEMPLATES,
    }


# --- 情報來源目錄 ------------------------------------------------------------ #

@router.get("/sources/catalogue")
def source_catalogue(db: Session = Depends(get_db)):
    """回傳可加入的來源，並標記哪些已經加過。"""
    existing = {s.name for s in db.scalars(select(Source)).all()}
    return {
        "catalogue": [
            {**spec, "added": spec["name"] in existing} for spec in collector.SOURCE_CATALOGUE
        ],
        "blocked": collector.BLOCKED_SOURCES,
    }


@router.post("/sources", response_model=list[SourceOut])
def add_sources(payload: NamesIn, db: Session = Depends(get_db)):
    added = collector.add_sources_from_catalogue(db, payload.names)
    if not added:
        raise HTTPException(400, "沒有新增任何來源（名稱不在目錄中，或已經加過了）")
    return added


# --- 自訂來源 --------------------------------------------------------------- #

class CustomSourceIn(BaseModel):
    name: str
    url: str
    kind: str = "rss"  # rss | api | social
    tier: int = 3
    min_lookback_hours: int | None = None


class SourceTestResult(BaseModel):
    ok: bool
    message: str
    item_count: int = 0
    samples: list[str] = []
    newest_hours_ago: float | None = None


@router.post("/sources/test", response_model=SourceTestResult)
def test_source(payload: CustomSourceIn):
    """先抓一次看看。

    這步刻意不能跳過：RSS 解析失敗時 feedparser 只設 bozo 旗標不丟例外，
    來源會在 UI 上顯示「正常」卻永遠 0 筆。自訂來源沒有經過驗證，更容易踩到。
    """
    from ..models import Source

    probe = Source(name=payload.name, url=payload.url, kind=payload.kind, tier=payload.tier)
    fetcher = collector.FETCHERS.get(payload.name, collector.fetch_rss)

    try:
        rows = fetcher(probe, payload.min_lookback_hours or 720)
    except Exception as exc:  # noqa: BLE001 — 測試就是要把錯誤回報給使用者
        return SourceTestResult(ok=False, message=f"{type(exc).__name__}: {exc}"[:300])

    if not rows:
        return SourceTestResult(
            ok=False,
            message="抓得到但沒有解析出任何項目。確認網址是 feed 本身（不是網頁），或這個來源近期沒有發文。",
        )

    newest = None
    dates = [r["published_at"] for r in rows if r.get("published_at")]
    if dates:
        newest = round((utcnow() - max(dates)).total_seconds() / 3600, 1)

    return SourceTestResult(
        ok=True,
        message=f"解析成功，取得 {len(rows)} 個項目。",
        item_count=len(rows),
        samples=[r["title"][:90] for r in rows[:3]],
        newest_hours_ago=newest,
    )


@router.post("/sources/custom", response_model=SourceOut)
def add_custom_source(payload: CustomSourceIn, db: Session = Depends(get_db)):
    """新增自訂來源。加入前一律先測試 —— 不讓壞掉的來源靜默進到系統裡。"""
    from ..models import Source

    if db.scalar(select(Source).where(Source.name == payload.name)):
        raise HTTPException(400, f"已經有名為「{payload.name}」的來源")

    probe = test_source(payload)
    if not probe.ok:
        raise HTTPException(400, f"來源測試失敗：{probe.message}")

    source = Source(
        name=payload.name,
        url=payload.url,
        kind=payload.kind,
        tier=payload.tier,
        enabled=True,
    )
    db.add(source)
    db.commit()

    if payload.min_lookback_hours:
        collector.MIN_LOOKBACK_HOURS[payload.name] = payload.min_lookback_hours
    return source


# --- 發布渠道目錄 ------------------------------------------------------------ #

@router.get("/channels/catalogue")
def channel_catalogue(db: Session = Depends(get_db)):
    existing = {c.channel for c in db.scalars(select(PublishingChannel)).all()}
    return [
        {**spec, "added": spec["channel"] in existing} for spec in suggestions.CHANNEL_TEMPLATES
    ]


@router.post("/channels", response_model=list[PublishingChannelOut])
def add_channels(payload: NamesIn, db: Session = Depends(get_db)):
    existing = {c.channel for c in db.scalars(select(PublishingChannel)).all()}
    added = []
    for spec in suggestions.CHANNEL_TEMPLATES:
        if spec["channel"] in payload.names and spec["channel"] not in existing:
            row = PublishingChannel(
                channel=spec["channel"],
                display_name=spec["display_name"],
                default_schedule=spec["default_schedule"],
                connected=False,
                require_approval=True,
            )
            db.add(row)
            added.append(row)
    db.commit()
    if not added:
        raise HTTPException(400, "沒有新增任何渠道")
    return added


# --- 排程範本 ---------------------------------------------------------------- #

@router.post("/jobs", response_model=list[ScheduledJobOut])
def add_jobs(payload: NamesIn, db: Session = Depends(get_db)):
    """從範本建立排程。一律建立為停用狀態 —— 什麼時候開始跑由使用者決定。"""
    from ..services import pipeline
    from ..scheduler import scheduler_service

    added = []
    for template in suggestions.JOB_TEMPLATES:
        if template["key"] not in payload.names:
            continue
        job = ScheduledJob(**template["config"], enabled=False)
        db.add(job)
        db.commit()
        job.next_run_at = pipeline.next_run_estimate(job)
        db.commit()
        scheduler_service.sync_job(job)
        added.append(job)

    if not added:
        raise HTTPException(400, "沒有建立任何排程")
    return added


# --- 刪除 -------------------------------------------------------------------- #
#
# 設定精靈的每個動作都要能反悔。加錯來源、加錯渠道、建錯排程，
# 如果只能新增不能移除，使用者只好去改資料庫 —— 那不叫設定精靈。

@router.delete("/sources/{source_id}", status_code=204)
def remove_source(source_id: int, db: Session = Depends(get_db)):
    """刪除情報來源，連同它帶進來的原始情報。

    已經分群出去的 Topic 不會刪 —— 那是多個來源共同構成的，
    刪一個來源不代表那個事件沒發生過。
    """
    source = db.get(Source, source_id)
    if source is None:
        raise HTTPException(404, "找不到此來源")

    db.execute(delete(SourceItem).where(SourceItem.source_id == source_id))
    db.delete(source)
    db.commit()


@router.delete("/channels/{channel}", status_code=204)
def remove_channel(channel: str, db: Session = Depends(get_db)):
    """刪除發布渠道。已發布的內容會擋下來，避免把發出去的紀錄弄丟。"""
    row = db.scalar(select(PublishingChannel).where(PublishingChannel.channel == channel))
    if row is None:
        raise HTTPException(404, "找不到此渠道")

    published = db.scalar(
        select(func.count())
        .select_from(ChannelContent)
        .where(ChannelContent.channel == channel, ChannelContent.status == "PUBLISHED")
    )
    if published:
        raise HTTPException(
            400,
            f"此渠道已有 {published} 則已發布內容，不能刪除。"
            "可以改成停用（把「已連接」關掉），之後就不會再產生新版本。",
        )

    db.execute(delete(ChannelContent).where(ChannelContent.channel == channel))
    db.delete(row)
    db.commit()


@router.delete("/jobs/{job_id}", status_code=204)
def remove_job(job_id: int, db: Session = Depends(get_db)):
    """刪除排程任務。要先從排程器移除，否則已註冊的觸發器還會繼續跑。"""
    from ..scheduler import scheduler_service

    job = db.get(ScheduledJob, job_id)
    if job is None:
        raise HTTPException(404, "找不到此排程")

    scheduler_service.remove_job(job.id)
    db.delete(job)
    db.commit()
