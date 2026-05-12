import os
import sqlite3
from sqlalchemy import create_engine, Engine
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator


_demo_engine: Engine | None = None
_agent_engine: Engine | None = None


def _make_readonly_connection(db_path: str):
    abs_path = os.path.abspath(db_path)
    return sqlite3.connect(
        f"file:{abs_path}?mode=ro",
        uri=True,
        check_same_thread=False,
    )


def init_databases() -> None:
    global _demo_engine, _agent_engine

    demo_path = os.environ.get("DEMO_DB_PATH", "../data/demo.db")
    agent_path = os.environ.get("AGENT_DB_PATH", "../data/agent.db")

    # Ensure the data directory exists (Railway starts cold — no gitignored dirs)
    for path in (demo_path, agent_path):
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)

    if not os.path.exists(demo_path):
        import subprocess, sys
        print(f"demo.db not found at '{demo_path}' — seeding now...")
        result = subprocess.run(
            [sys.executable, "-m", "db.seed", "--output", demo_path],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(f"Seed failed:\n{result.stderr}")
        print("Seeding complete.")

    _demo_engine = create_engine(
        "sqlite://",
        creator=lambda: _make_readonly_connection(demo_path),
        pool_pre_ping=True,
    )

    _agent_engine = create_engine(
        f"sqlite:///{agent_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )

    from db.agent_schema import AgentBase
    AgentBase.metadata.create_all(_agent_engine)


def get_demo_engine() -> Engine:
    if _demo_engine is None:
        raise RuntimeError("Databases not initialized. Call init_databases() first.")
    return _demo_engine


def get_agent_engine() -> Engine:
    if _agent_engine is None:
        raise RuntimeError("Databases not initialized. Call init_databases() first.")
    return _agent_engine


def get_demo_session() -> Generator[Session, None, None]:
    engine = get_demo_engine()
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_agent_session() -> Generator[Session, None, None]:
    engine = get_agent_engine()
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
