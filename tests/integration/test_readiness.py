from fastapi.testclient import TestClient

from supportpilot_ai.main import create_app


def test_postgres_readiness() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
