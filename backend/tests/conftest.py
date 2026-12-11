from collections.abc import Generator
import os

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

os.environ.setdefault("ENVIRONMENT", "test")
os.environ["OTP_PROVIDER"] = "mock_dev"
os.environ["ALLOW_DEMO_OTP"] = "true"

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
import app.models  # noqa: F401, E402


def _build_test_db_url() -> str:
    base_url = get_settings().DATABASE_URL
    if base_url.endswith("/sangam_sahayak"):
        return base_url + "_test"
    return base_url.rsplit("/", 1)[0] + "/sangam_sahayak_test"


TEST_DATABASE_URL = _build_test_db_url()
ADMIN_DATABASE_URL = get_settings().DATABASE_URL

test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True, future=True)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database() -> Generator[None, None, None]:
    admin_engine = create_engine(ADMIN_DATABASE_URL, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = 'sangam_sahayak_test'")
        ).scalar_one_or_none()
        if not exists:
            conn.execute(text("CREATE DATABASE sangam_sahayak_test"))
    admin_engine.dispose()

    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    try:
        yield
    finally:
        test_engine.dispose()


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
