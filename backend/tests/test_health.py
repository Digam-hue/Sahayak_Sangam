from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_health_endpoint_connects_to_postgres(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert data["app"] == "Sangam Sahayak"
    assert "X-Request-ID" in response.headers


def test_openapi_schema_generated(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "Sangam Sahayak"
    assert "/api/v1/health" in schema["paths"]


def test_production_blocks_demo_otp_and_dev_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            ALLOW_DEMO_OTP=True,
            OTP_PROVIDER="mock_dev",
        )

    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            ALLOW_DEMO_OTP=False,
            OTP_PROVIDER="sms_webhook",
            JWT_SECRET_KEY="dev-only-insecure-secret",
        )
