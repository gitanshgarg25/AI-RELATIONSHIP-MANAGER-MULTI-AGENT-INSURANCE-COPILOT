"""Automated evaluation framework endpoints."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import verify_api_access
from app.database.session import get_db
from app.evaluation.runner import run_evaluation_suite
from app.models.entities import EvaluationRun
from app.schemas.api_schemas import EvaluationRunOut

router = APIRouter(prefix="/api/evaluation", tags=["Evaluation Centre"], dependencies=[Depends(verify_api_access)])


@router.post("/run", response_model=EvaluationRunOut)
def trigger_evaluation(db: Session = Depends(get_db)):
    run = run_evaluation_suite(db=db, persist_files=True)
    return run


@router.get("/runs", response_model=List[EvaluationRunOut])
def list_evaluation_runs(db: Session = Depends(get_db)):
    return db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(25).all()


@router.get("/runs/{run_id}", response_model=EvaluationRunOut)
def get_evaluation_run(run_id: str, db: Session = Depends(get_db)):
    run = db.query(EvaluationRun).filter(EvaluationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Evaluation run not found.")
    return run
