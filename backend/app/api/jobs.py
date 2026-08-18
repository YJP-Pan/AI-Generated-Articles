from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal, get_db
from ..models import JobRun, ScheduledJob
from ..schemas import JobRunOut, ScheduledJobIn, ScheduledJobOut
from ..services import pipeline

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _refresh_schedule(job: ScheduledJob) -> None:
    from ..scheduler import scheduler_service

    scheduler_service.sync_job(job)


@router.get("", response_model=list[ScheduledJobOut])
def list_jobs(db: Session = Depends(get_db)):
    jobs = db.scalars(select(ScheduledJob).order_by(ScheduledJob.id)).all()
    for job in jobs:
        job.next_run_at = pipeline.next_run_estimate(job)
    return jobs


@router.post("", response_model=ScheduledJobOut)
def create_job(payload: ScheduledJobIn, db: Session = Depends(get_db)):
    job = ScheduledJob(**payload.model_dump())
    db.add(job)
    db.commit()
    _refresh_schedule(job)
    job.next_run_at = pipeline.next_run_estimate(job)
    db.commit()
    return job


@router.put("/{job_id}", response_model=ScheduledJobOut)
def update_job(job_id: int, payload: ScheduledJobIn, db: Session = Depends(get_db)):
    job = db.get(ScheduledJob, job_id)
    if job is None:
        raise HTTPException(404, "找不到此排程")
    for key, value in payload.model_dump().items():
        setattr(job, key, value)
    job.next_run_at = pipeline.next_run_estimate(job)
    db.commit()
    _refresh_schedule(job)
    return job


@router.delete("/{job_id}")
def delete_job(job_id: int, db: Session = Depends(get_db)):
    job = db.get(ScheduledJob, job_id)
    if job is None:
        raise HTTPException(404, "找不到此排程")

    from ..scheduler import scheduler_service

    scheduler_service.remove_job(job.id)
    db.delete(job)
    db.commit()
    return {"ok": True}


def _run_in_background(job_id: int | None, job_type: str) -> None:
    """背景執行時要開自己的 session — 請求的 session 早就關掉了。"""
    db = SessionLocal()
    try:
        job = db.get(ScheduledJob, job_id) if job_id else None
        if job_type == "monitor":
            pipeline.run_monitor(db, job)
        else:
            pipeline.run_article_job(db, job)
    finally:
        db.close()


@router.post("/{job_id}/run")
def run_job_now(job_id: int, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    job = db.get(ScheduledJob, job_id)
    if job is None:
        raise HTTPException(404, "找不到此排程")
    tasks.add_task(_run_in_background, job.id, job.job_type)
    return {"ok": True, "message": f"已在背景啟動「{job.name}」"}


@router.post("/run/monitor")
def run_monitor_now(tasks: BackgroundTasks):
    tasks.add_task(_run_in_background, None, "monitor")
    return {"ok": True, "message": "已在背景啟動監控任務"}


@router.post("/run/article")
def run_article_now(tasks: BackgroundTasks):
    tasks.add_task(_run_in_background, None, "article")
    return {"ok": True, "message": "已在背景啟動文章生成任務"}


@router.get("/runs", response_model=list[JobRunOut])
def list_runs(db: Session = Depends(get_db), limit: int = Query(30, le=100)):
    return db.scalars(select(JobRun).order_by(JobRun.started_at.desc()).limit(limit)).all()


@router.get("/runs/{run_id}", response_model=JobRunOut)
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = db.get(JobRun, run_id)
    if run is None:
        raise HTTPException(404, "找不到此執行紀錄")
    return run
