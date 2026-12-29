"""Pytest fixtures providing isolated SQLite DB and vector store for deterministic testing."""

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config.settings import Settings
from app.database.seed import seed_database_and_rag
from app.database.session import Base
from app.rag.vector_store import PolicyVectorStore


@pytest.fixture(scope="session")
def test_settings(tmp_path_factory) -> Settings:
    root = tmp_path_factory.mktemp("copilot_test")
    return Settings(
        app_env="test",
        database_url=f"sqlite:///{(root / 'test.db').as_posix()}",
        chroma_persist_dir=str(root / "chroma"),
        upload_dir=str(root / "uploads"),
        sample_policies_dir=str(root / "sample_policies"),
        eval_reports_dir=str(root / "eval_reports"),
        vector_store_backend="chroma",
        embedding_provider="local_hybrid",
        llm_provider="demo",
        seed_demo_data=True,
    )


@pytest.fixture(scope="session")
def seeded_env(test_settings):
    test_settings.ensure_directories()
    engine = create_engine(test_settings.database_url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    vstore = PolicyVectorStore(settings=test_settings)

    db = TestingSession()
    seed_database_and_rag(db, settings=test_settings, vector_store=vstore)
    db.close()

    return {"engine": engine, "session_factory": TestingSession, "vector_store": vstore, "settings": test_settings}


@pytest.fixture()
def db_session(seeded_env):
    session = seeded_env["session_factory"]()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def vector_store(seeded_env):
    return seeded_env["vector_store"]
