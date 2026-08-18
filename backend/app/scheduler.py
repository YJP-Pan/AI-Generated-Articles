"""§22–§23 Scheduler。

V1 用 APScheduler（in-process）而非規格書寫的 Celery Beat：
不需要額外架 Redis 就能跑起來，介面行為相同。要水平擴充時，
把 _execute 換成推 Celery task 即可，其餘程式不用動。
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select

from .config import get_settings
from .db import SessionLocal
from .models import ScheduledJob
from .services import pipeline

log = logging.getLogger(__name__)

WEEKDAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _execute(job_id: int) -> None:
    """排程觸發的進入點。自行開 session，並吞掉例外避免排程器停擺。"""
    db = SessionLocal()
    try:
        job = db.get(ScheduledJob, job_id)
        if job is None or not job.enabled:
            return

        if job.job_type == "monitor":
            pipeline.run_monitor(db, job)
        else:
            pipeline.run_article_job(db, job)

        # §25 事件觸發：監控任務跑完後檢查是否有突發事件要立刻發稿
        if job.trigger_enabled:
            hits = pipeline.check_triggers(db, job)
            for topic in hits[:2]:  # 一次最多兩篇，避免突發事件灌爆成本
                log.info("觸發突發新聞生成：topic=%s", topic.id)
                pipeline.generate_for_topic(db, topic, language=job.language)

        # §27 順便把到期的排程發布送出
        pipeline.run_publish_due(db)
    except Exception:  # noqa: BLE001 — 排程器不能因單次失敗而停止
        log.exception("排程任務 %s 執行失敗", job_id)
    finally:
        db.close()


def _publish_sweeper() -> None:
    db = SessionLocal()
    try:
        count = pipeline.run_publish_due(db)
        if count:
            log.info("已發布 %d 則到期內容", count)
    except Exception:  # noqa: BLE001
        log.exception("發布排程掃描失敗")
    finally:
        db.close()


class SchedulerService:
    def __init__(self) -> None:
        self._scheduler: BackgroundScheduler | None = None

    def start(self) -> None:
        settings = get_settings()
        if not settings.scheduler_enabled:
            log.info("SCHEDULER_ENABLED=false，略過排程器啟動。")
            return

        self._scheduler = BackgroundScheduler(timezone=settings.timezone)
        self._scheduler.start()

        # 自動發布預設關閉。開著的話，排程器會在時間到時直接把內容送出去，
        # 而目前的流程是人工決定發什麼 —— 不該有東西在背後自己發出去。
        if not settings.auto_publish_enabled:
            log.info("AUTO_PUBLISH_ENABLED=false，不啟動自動發布掃描（發布一律手動觸發）。")
        else:
            self._scheduler.add_job(
                _publish_sweeper, IntervalTrigger(minutes=5),
                id="publish-sweeper", replace_existing=True,
            )

        db = SessionLocal()
        try:
            for job in db.scalars(select(ScheduledJob)).all():
                self.sync_job(job)
        finally:
            db.close()
        log.info("排程器已啟動。")

    def shutdown(self) -> None:
        if self._scheduler:
            self._scheduler.shutdown(wait=False)
            self._scheduler = None

    def remove_job(self, job_id: int) -> None:
        if self._scheduler and self._scheduler.get_job(f"job-{job_id}"):
            self._scheduler.remove_job(f"job-{job_id}")

    def sync_job(self, job: ScheduledJob) -> None:
        """依 §23 的三種模式（interval / calendar / cron）註冊觸發器。"""
        if self._scheduler is None:
            return

        self.remove_job(job.id)
        if not job.enabled:
            return

        trigger = self._build_trigger(job)
        if trigger is None:
            log.warning("排程 %s 設定不完整，略過註冊。", job.name)
            return

        self._scheduler.add_job(
            _execute,
            trigger,
            args=[job.id],
            id=f"job-{job.id}",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

    @staticmethod
    def _build_trigger(job: ScheduledJob):
        tz = job.timezone or get_settings().timezone

        if job.schedule_type == "interval" and job.interval_value:
            unit = job.interval_unit or "hours"
            return IntervalTrigger(**{unit: job.interval_value}, timezone=tz)

        if job.schedule_type == "daily":
            hour, minute = pipeline.parse_time(job.time_of_day)
            day_of_week = (
                ",".join(WEEKDAY_NAMES[d] for d in job.weekdays if 0 <= d <= 6)
                if job.weekdays
                else "*"
            )
            return CronTrigger(hour=hour, minute=minute, day_of_week=day_of_week, timezone=tz)

        if job.schedule_type == "cron" and job.cron_expression:
            return CronTrigger.from_crontab(job.cron_expression, timezone=tz)

        return None


scheduler_service = SchedulerService()
