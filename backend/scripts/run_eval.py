"""CLI entrypoint to run the 36-case automated evaluation suite and print real results."""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config.logging_config import configure_logging
from app.database.seed import seed_database_and_rag
from app.database.session import SessionLocal, init_db
from app.evaluation.runner import run_evaluation_suite


def main() -> int:
    configure_logging("WARNING")
    init_db()
    db = SessionLocal()
    try:
        seed_database_and_rag(db)
        run = run_evaluation_suite(db, persist_files=True)
        print(
            json.dumps(
                {
                    "run_id": run.id,
                    "evaluation_type": run.evaluation_type,
                    "llm_mode": run.llm_mode,
                    "total_cases": run.total_cases,
                    "passed_cases": run.passed_cases,
                    "failed_cases": run.failed_cases,
                    "metrics": run.metrics,
                    "failure_categories": run.failure_categories,
                    "report_path": run.report_path,
                },
                indent=2,
            )
        )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
